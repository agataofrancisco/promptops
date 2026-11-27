"""Verificacao de PRs: prompt pior bloqueado, prompt melhor aprovado, casos invalidos e PII."""

from pathlib import Path

from tests.conftest import REPO_ROOT

from promptops.ci import check_prompt_changes, render_markdown

PROMPT = REPO_ROOT / "prompts" / "support_assistant.yaml"
CITATION_LINE = (
    "Cita sempre a fonte da FAQ com [FAQ:<fonte>] quando respondes a perguntas gerais.\n"
)


def _tree(root: Path, text: str) -> Path:
    (root / "prompts").mkdir(parents=True, exist_ok=True)
    (root / "prompts" / "support_assistant.yaml").write_text(text, encoding="utf-8")
    return root


def _base_text() -> str:
    return PROMPT.read_text(encoding="utf-8")


def test_pr_that_removes_citations_is_blocked(tmp_path, env):
    base = _tree(tmp_path / "base", _base_text())
    head = _tree(
        tmp_path / "head",
        _base_text().replace(
            "Cita sempre a fonte da FAQ com [FAQ:<fonte>] quando respondes a perguntas gerais.\n",
            "",
        ),
    )
    result = check_prompt_changes(base, head, env)
    assert result.exit_code == 1
    item = result.files[0]
    assert item.status == "blocked"
    failed = [g["name"] for g in item.gates if g["passed"] is False]
    assert "no_new_citation_failures" in failed
    # O output do CI fica no resumo do GitHub: só identificadores de avaliadores, sem case IDs.
    assert item.regressions and item.regressions[0]["failed"]
    assert all(set(r) == {"failed"} for r in item.regressions)
    markdown = render_markdown(result)
    assert "FALHOU" in markdown and "bloqueado" in markdown
    assert "faq-" not in markdown
    assert "no_new_citation_failures" in markdown


def test_pr_with_a_safe_change_is_approved(tmp_path, env):
    base = _tree(tmp_path / "base", _base_text())
    head = _tree(
        tmp_path / "head",
        _base_text().replace("Es o assistente", "Es, de forma breve, o assistente"),
    )
    result = check_prompt_changes(base, head, env)
    assert result.exit_code == 0
    assert result.files[0].status == "ok"
    assert "aprovado" in render_markdown(result)


def test_unchanged_prompts_are_not_evaluated(tmp_path, env):
    base = _tree(tmp_path / "base", _base_text())
    head = _tree(tmp_path / "head", _base_text())
    result = check_prompt_changes(base, head, env)
    assert result.exit_code == 0
    assert [f.status for f in result.files] == ["unchanged"]


def test_invalid_yaml_fails_the_check(tmp_path, env):
    base = _tree(tmp_path / "base", _base_text())
    head = _tree(tmp_path / "head", "name: [isto nao fecha\n")
    result = check_prompt_changes(base, head, env)
    assert result.exit_code == 1
    assert result.files[0].status == "invalid"
    assert "YAML invalido" in result.files[0].problems[0]


def test_pii_in_a_changed_template_blocks_the_pr(tmp_path, env):
    base = _tree(tmp_path / "base", _base_text())
    head = _tree(
        tmp_path / "head",
        _base_text().replace("Es o assistente", "Contacta admin@loja.example.com. Es o assistente"),
    )
    result = check_prompt_changes(base, head, env)
    assert result.exit_code == 1
    assert result.files[0].status == "blocked"
    assert any("pii_detected" in problem for problem in result.files[0].problems)


def test_unknown_task_is_invalid(tmp_path, env):
    base = _tree(tmp_path / "base", _base_text())
    head = _tree(tmp_path / "head", _base_text().replace("task: support_app", "task: outra"))
    result = check_prompt_changes(base, head, env)
    assert result.exit_code == 1
    assert "desconhecida" in result.files[0].problems[0]


def test_new_prompt_is_only_validated(tmp_path, env):
    base = tmp_path / "base"
    (base / "prompts").mkdir(parents=True)
    head = _tree(tmp_path / "head", _base_text())
    result = check_prompt_changes(base, head, env)
    assert result.exit_code == 0
    assert result.files[0].status == "new"
    assert result.files[0].warnings
