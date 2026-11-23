"""Registo: versoes imutaveis, aliases com lock, pii, tenants, exportacao e auditoria (SQLite)."""

import threading

import yaml
from tests.conftest import ACTOR, MAINT, OTHER_TENANT, VIEW, prompt_spec_kwargs

from promptops.db.models import AuditEventRow
from promptops.db.session import init_schema, make_engine, make_session_factory
from promptops.errors import DomainError
from promptops.registry.service import RegistryService


def _create_prompt(client, name="support_assistant"):
    response = client.post("/prompts", json={"name": name, "task": "support_app"}, headers=MAINT)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _create_version(client, prompt_id, **overrides):
    body = {**prompt_spec_kwargs(), **overrides}
    return client.post(f"/prompts/{prompt_id}/versions", json=body, headers=MAINT)


def test_create_version_then_identical_content_is_rejected(client):
    prompt_id = _create_prompt(client)
    first = _create_version(client, prompt_id)
    assert first.status_code == 201
    assert first.json()["number"] == 1
    duplicate = _create_version(client, prompt_id)
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "version_exists"


def test_editing_a_version_returns_409_version_immutable(client):
    prompt_id = _create_prompt(client)
    _create_version(client, prompt_id)
    response = client.put(f"/prompts/{prompt_id}/versions/1", headers=MAINT)
    assert response.status_code == 409
    assert response.json()["code"] == "version_immutable"


def test_change_creates_a_new_version_and_diff_shows_it(client):
    prompt_id = _create_prompt(client)
    _create_version(client, prompt_id)
    changed = prompt_spec_kwargs()
    changed["template"] = changed["template"] + "\nSe nao souberes, diz que nao sabes."
    response = _create_version(client, prompt_id, template=changed["template"])
    assert response.status_code == 201
    assert response.json()["number"] == 2
    diff = client.get(f"/prompts/{prompt_id}/versions/2/diff?against=1", headers=VIEW).json()
    assert any(line.startswith("+Se nao souberes") for line in diff["template_diff"])
    assert diff["variables"] == {"added": [], "removed": [], "changed": []}


def test_pii_blocks_version_unless_override_is_given_and_audited(client):
    prompt_id = _create_prompt(client)
    template = "Responde ao cliente cliente@example.com.\nResponde apenas com JSON."
    blocked = _create_version(client, prompt_id, template=template)
    assert blocked.status_code == 422
    assert blocked.json()["code"] == "pii_detected"
    assert blocked.json()["details"]["findings"][0]["kind"] == "email"
    assert "cliente@example.com" not in blocked.text  # o valor nunca e devolvido

    allowed = _create_version(
        client, prompt_id, template=template, pii_override_reason="exemplo de teste aprovado"
    )
    assert allowed.status_code == 201
    assert allowed.json()["pii_override"] is True
    events = client.get(f"/prompts/{prompt_id}/audit", headers=VIEW).json()
    assert any(e["action"] == "pii_override" for e in events)


def test_alias_move_requires_current_lock_version(client):
    prompt_id = _create_prompt(client)
    _create_version(client, prompt_id)
    first = client.put(
        f"/prompts/{prompt_id}/aliases/staging",
        json={"version_number": 1, "expected_lock_version": 0},
        headers=MAINT,
    )
    assert first.status_code == 200
    assert first.json()["lock_version"] == 1
    stale = client.put(
        f"/prompts/{prompt_id}/aliases/staging",
        json={"version_number": 1, "expected_lock_version": 0},
        headers=MAINT,
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == "alias_conflict"
    fresh = client.put(
        f"/prompts/{prompt_id}/aliases/staging",
        json={"version_number": 1, "expected_lock_version": 1},
        headers=MAINT,
    )
    assert fresh.status_code == 200
    assert fresh.json()["lock_version"] == 2


def test_production_cannot_be_moved_without_gates(client):
    prompt_id = _create_prompt(client)
    _create_version(client, prompt_id)
    response = client.put(
        f"/prompts/{prompt_id}/aliases/production",
        json={"version_number": 1, "expected_lock_version": 0},
        headers=MAINT,
    )
    assert response.status_code == 409
    assert response.json()["code"] == "gate_required"


def test_viewer_cannot_move_aliases(client):
    prompt_id = _create_prompt(client)
    _create_version(client, prompt_id)
    response = client.put(
        f"/prompts/{prompt_id}/aliases/staging",
        json={"version_number": 1, "expected_lock_version": 0},
        headers=VIEW,
    )
    assert response.status_code == 403


def test_resolve_and_render_return_the_alias_version(client):
    prompt_id = _create_prompt(client)
    _create_version(client, prompt_id)
    client.put(
        f"/prompts/{prompt_id}/aliases/staging",
        json={"version_number": 1, "expected_lock_version": 0},
        headers=MAINT,
    )
    resolved = client.get(f"/prompts/{prompt_id}/resolve?alias=staging", headers=VIEW)
    assert resolved.status_code == 200
    assert resolved.json()["number"] == 1
    rendered = client.post(
        f"/prompts/{prompt_id}/render",
        json={"alias": "staging", "variables": {"intent": "faq", "customer_message": "Olá"}},
        headers=VIEW,
    )
    assert rendered.status_code == 200
    assert "Olá" in rendered.json()["text"]
    missing = client.post(
        f"/prompts/{prompt_id}/render",
        json={"alias": "staging", "variables": {"intent": "faq"}},
        headers=VIEW,
    )
    assert missing.status_code == 422
    assert missing.json()["code"] == "missing_variable"


def test_cross_tenant_access_is_404(session):
    registry = RegistryService(session)
    prompt = registry.create_prompt(ACTOR, "privado", "support_app")
    try:
        registry.get_prompt(OTHER_TENANT, prompt.id)
        raise AssertionError("tenant alheio devia receber 404")
    except DomainError as exc:
        assert exc.status == 404
        assert exc.code == "not_found"


def test_export_yaml_and_json_contain_versions_aliases_and_hashes(client):
    prompt_id = _create_prompt(client)
    created = _create_version(client, prompt_id).json()
    client.put(
        f"/prompts/{prompt_id}/aliases/staging",
        json={"version_number": 1, "expected_lock_version": 0},
        headers=MAINT,
    )
    as_yaml = client.get(f"/prompts/{prompt_id}/export?format=yaml", headers=VIEW)
    assert as_yaml.status_code == 200
    document = yaml.safe_load(as_yaml.text)
    assert document["versions"][0]["content_hash"] == created["content_hash"]
    assert document["aliases"] == {"staging": 1}
    as_json = client.get(f"/prompts/{prompt_id}/export?format=json", headers=VIEW)
    assert as_json.json()["versions"][0]["number"] == 1


def test_every_mutation_leaves_an_audit_event(client, session):
    prompt_id = _create_prompt(client)
    _create_version(client, prompt_id)
    client.put(
        f"/prompts/{prompt_id}/aliases/staging",
        json={"version_number": 1, "expected_lock_version": 0},
        headers=MAINT,
    )
    actions = [e.action for e in session.query(AuditEventRow).order_by(AuditEventRow.id)]
    assert actions[:3] == ["prompt_created", "version_created", "alias_moved"]


def test_concurrent_alias_moves_on_sqlite_serialize_with_one_winner(settings):
    engine = make_engine(settings.database_url)
    init_schema(engine)
    factory = make_session_factory(engine)
    with factory() as setup:
        registry = RegistryService(setup)
        prompt = registry.create_prompt(ACTOR, "concorrente", "support_app")
        registry.create_version(ACTOR, prompt, **prompt_spec_kwargs())
        registry.create_version(
            ACTOR,
            prompt,
            **prompt_spec_kwargs() | {"template": prompt_spec_kwargs()["template"] + "\nv2"},
        )
        registry.move_alias(
            ACTOR, prompt, name="staging", number=1, expected_lock_version=0, action="alias_moved"
        )
        prompt_id = prompt.id

    barrier = threading.Barrier(2)
    outcomes: list[str] = []

    def attempt(number: int) -> None:
        with factory() as session:
            service = RegistryService(session)
            target = service.get_prompt(ACTOR, prompt_id)
            barrier.wait()
            try:
                service.move_alias(
                    ACTOR,
                    target,
                    name="staging",
                    number=number,
                    expected_lock_version=1,
                    action="alias_moved",
                )
                outcomes.append("ok")
            except DomainError as exc:
                outcomes.append(exc.code)

    threads = [threading.Thread(target=attempt, args=(n,)) for n in (1, 2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(outcomes) == ["alias_conflict", "ok"]
    with factory() as session:
        conflicts = session.query(AuditEventRow).filter_by(action="alias_conflict").count()
    assert conflicts == 1
    engine.dispose()


def test_api_cross_tenant_reads_return_404(client):
    from promptops.auth import get_current_principal

    prompt_id = _create_prompt(client)
    client.app.dependency_overrides[get_current_principal] = lambda: OTHER_TENANT
    try:
        assert client.get(f"/prompts/{prompt_id}", headers=VIEW).status_code == 404
        assert client.get(f"/prompts/{prompt_id}/export", headers=VIEW).status_code == 404
        assert client.get(f"/prompts/{prompt_id}/audit", headers=VIEW).status_code == 404
    finally:
        client.app.dependency_overrides.pop(get_current_principal, None)
