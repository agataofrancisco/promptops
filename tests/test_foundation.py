"""Fundacoes: health publico, papeis, configuracao e base de avaliacao (RegressionGuard)."""

import pytest
from pydantic import ValidationError
from tests.conftest import PROMPT_FILE, VIEW

from promptops.config import REPO_ROOT, Settings
from promptops.experiments.offline import VersionSpec, load_dataset, run_version
from promptops.prompt_files import parse_prompt_text


def test_health_is_public_and_non_sensitive(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert set(response.json()) == {"service", "status", "version"}


def test_protected_route_requires_bearer_token(client):
    assert client.get("/prompts").status_code == 401
    assert client.get("/prompts", headers={"Authorization": "Bearer nope"}).status_code == 401


def test_viewer_can_read_but_not_mutate(client):
    assert client.get("/prompts", headers=VIEW).status_code == 200
    response = client.post("/prompts", json={"name": "x", "task": "support_app"}, headers=VIEW)
    assert response.status_code == 403
    assert response.json()["detail"] == "Insufficient role"


def test_request_identity_fields_are_ignored(client):
    response = client.get(
        "/prompts",
        headers={**VIEW, "X-Tenant-Id": "outro", "X-Role": "maintainer"},
    )
    assert response.status_code == 200


def test_identical_demo_tokens_are_rejected():
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            demo_mode=True,
            demo_viewer_token="same",
            demo_maintainer_token="same",
        )


def test_half_configured_demo_tokens_are_rejected():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, demo_mode=True, demo_viewer_token="only-viewer")


def test_demo_mode_off_fails_closed(settings, client):
    settings.demo_mode = False
    response = client.get("/prompts", headers=VIEW)
    assert response.status_code == 503


def test_gates_file_is_loadable_and_pins_critical_gates(env):
    names = {gate.name: gate.severity for gate in env.gates.gates}
    assert names["no_new_schema_violations"] == "critical"
    assert names["no_new_citation_failures"] == "critical"
    assert env.gates.min_cases == 80


def test_support_app_baseline_runs_on_80_synthetic_cases(env):
    dataset = load_dataset(
        env.task.dataset_path.read_text(encoding="utf-8"),
        name=env.task.dataset_name,
        version=env.task.dataset_version,
    )
    assert len(dataset.cases) == 80
    spec = parse_prompt_text(PROMPT_FILE.read_text(encoding="utf-8"))
    version = VersionSpec(
        version_id=1,
        number=1,
        template=spec.template,
        variables=spec.variables,
        model=spec.model,
        settings=spec.settings,
        content_hash="baseline",
    )
    run = run_version(env.task, dataset, version, prompt_id=1, root=REPO_ROOT)
    assert run.status == "complete"
    assert run.summary.total_cases == 80
    assert run.mode == "mock"
    # A versao de referencia tem de passar todos os casos sinteticos; senao o gate nao tem base.
    assert run.summary.pass_rate == 1.0, run.summary.pass_rate_by_category
