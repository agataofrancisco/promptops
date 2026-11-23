"""Experiencia offline pela API: dataset congelado, comparacao justa e gates via RegressionGuard."""

import json

from targets.support_app.build_golden import build_cases
from tests.conftest import MAINT, REPO_ROOT, VIEW, prompt_spec_kwargs

GOLDEN = REPO_ROOT / "targets" / "support_app" / "golden.jsonl"
CITATION_LINE = "Cita sempre a fonte da FAQ com [FAQ:<fonte>] quando respondes a perguntas gerais."


def _golden_text() -> str:
    return GOLDEN.read_text(encoding="utf-8")


def _prompt_with(client, **changes):
    body = {**prompt_spec_kwargs(), **changes}
    return body


def _setup(client):
    prompt = client.post("/prompts", json={"name": "suporte", "task": "support_app"}, headers=MAINT)
    prompt_id = prompt.json()["id"]
    dataset = client.post(
        "/datasets",
        json={
            "name": "support_app_golden",
            "version": "1.0.0",
            "task": "support_app",
            "content": _golden_text(),
        },
        headers=MAINT,
    )
    assert dataset.status_code == 201, dataset.text
    return prompt_id, dataset.json()["id"]


def test_dataset_is_validated_and_counted(client):
    prompt_id, dataset_id = _setup(client)
    listing = client.get("/datasets", headers=VIEW).json()
    assert listing[0]["case_count"] == 80
    assert len(build_cases()) == 80
    assert dataset_id


def test_dataset_below_minimum_size_is_refused(client):
    lines = GOLDEN.read_text(encoding="utf-8").splitlines()[:11]
    response = client.post(
        "/datasets",
        json={
            "name": "pequeno",
            "version": "1",
            "task": "support_app",
            "content": "\n".join(lines),
        },
        headers=MAINT,
    )
    assert response.status_code == 422
    assert response.json()["code"] == "dataset_too_small"


def test_regressed_version_fails_the_gate_with_regressed_cases(client):
    prompt_id, dataset_id = _setup(client)
    base = prompt_spec_kwargs()
    client.post(f"/prompts/{prompt_id}/versions", json=base, headers=MAINT)
    bad_template = base["template"].replace(CITATION_LINE + "\n", "")
    assert bad_template != base["template"]
    client.post(
        f"/prompts/{prompt_id}/versions", json={**base, "template": bad_template}, headers=MAINT
    )
    experiment = client.post(
        "/experiments",
        json={
            "kind": "offline",
            "prompt_id": prompt_id,
            "dataset_id": dataset_id,
            "version_numbers": [1, 2],
            "name": "sem citacoes",
        },
        headers=MAINT,
    )
    assert experiment.status_code == 201, experiment.text
    run = client.post(f"/experiments/{experiment.json()['id']}/run", headers=MAINT)
    assert run.status_code == 200, run.text
    report = run.json()["comparisons"][0]["report"]
    assert report["critical_failed"] is True
    failed = {gate["name"] for gate in report["gates"] if gate["passed"] is False}
    assert "no_new_citation_failures" in failed
    assert report["exit_code"] == 1
    assert len(report["regressions"]) >= 1


def test_good_version_passes_all_critical_gates(client):
    prompt_id, dataset_id = _setup(client)
    base = prompt_spec_kwargs()
    client.post(f"/prompts/{prompt_id}/versions", json=base, headers=MAINT)
    better = base["template"].replace("Es o assistente", "Es, de forma breve, o assistente")
    client.post(f"/prompts/{prompt_id}/versions", json={**base, "template": better}, headers=MAINT)
    experiment = client.post(
        "/experiments",
        json={
            "kind": "offline",
            "prompt_id": prompt_id,
            "dataset_id": dataset_id,
            "version_numbers": [1, 2],
        },
        headers=MAINT,
    ).json()
    run = client.post(f"/experiments/{experiment['id']}/run", headers=MAINT).json()
    report = run["comparisons"][0]["report"]
    assert report["critical_failed"] is False
    assert report["exit_code"] == 0
    assert report["n_cases"] == 80


def test_settings_difference_is_refused_as_unfair(client):
    prompt_id, dataset_id = _setup(client)
    base = prompt_spec_kwargs()
    client.post(f"/prompts/{prompt_id}/versions", json=base, headers=MAINT)
    hotter = {
        **base,
        "template": base["template"] + "\nx",
        "settings": {"temperature": 0.7, "max_tokens": 300},
    }
    client.post(f"/prompts/{prompt_id}/versions", json=hotter, headers=MAINT)
    response = client.post(
        "/experiments",
        json={
            "kind": "offline",
            "prompt_id": prompt_id,
            "dataset_id": dataset_id,
            "version_numbers": [1, 2],
        },
        headers=MAINT,
    )
    assert response.status_code == 422
    assert response.json()["code"] == "unfair_comparison"
    allowed = client.post(
        "/experiments",
        json={
            "kind": "offline",
            "prompt_id": prompt_id,
            "dataset_id": dataset_id,
            "version_numbers": [1, 2],
            "allow_settings_diff": True,
        },
        headers=MAINT,
    )
    assert allowed.status_code == 201


def test_offline_results_are_json_serialisable(client):
    prompt_id, dataset_id = _setup(client)
    base = prompt_spec_kwargs()
    client.post(f"/prompts/{prompt_id}/versions", json=base, headers=MAINT)
    client.post(
        f"/prompts/{prompt_id}/versions",
        json={**base, "template": base["template"] + "\nFim."},
        headers=MAINT,
    )
    experiment = client.post(
        "/experiments",
        json={
            "kind": "offline",
            "prompt_id": prompt_id,
            "dataset_id": dataset_id,
            "version_numbers": [1, 2],
        },
        headers=MAINT,
    ).json()
    run = client.post(f"/experiments/{experiment['id']}/run", headers=MAINT)
    json.dumps(run.json())  # nao pode lancar
    assert run.json()["runs"][0]["summary"]["total_cases"] == 80
