"""Formato `prompts/<nome>.yaml` (fonte versionada no Git) e parsing defensivo.

Campos obrigatorios: name, task, model, settings (objeto), variables (lista), template (texto).
Qualquer dado mal formado devolve ValueError com a causa; nunca lanca outra excecao.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import yaml

REQUIRED = ("name", "task", "model", "settings", "variables", "template")


@dataclass(frozen=True)
class PromptFile:
    name: str
    task: str
    model: str
    settings: dict[str, Any]
    variables: list[dict[str, Any]]
    template: str


def parse_prompt_text(text: str) -> PromptFile:
    try:
        raw = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ValueError(f"YAML invalido: {exc}") from exc
    if not isinstance(raw, dict):
        raise ValueError("o ficheiro tem de ser um objeto YAML")
    missing = [key for key in REQUIRED if key not in raw]
    if missing:
        raise ValueError(f"campos em falta: {', '.join(missing)}")
    name, task, model = raw["name"], raw["task"], raw["model"]
    if not isinstance(name, str) or not name.strip():
        raise ValueError("name tem de ser texto")
    if not isinstance(task, str) or not task.strip():
        raise ValueError("task tem de ser texto")
    if not isinstance(model, str) or not model.strip():
        raise ValueError("model tem de ser texto")
    if not isinstance(raw["settings"], dict):
        raise ValueError("settings tem de ser um objeto")
    if not isinstance(raw["variables"], list):
        raise ValueError("variables tem de ser uma lista")
    if not isinstance(raw["template"], str) or not raw["template"].strip():
        raise ValueError("template tem de ser texto nao vazio")
    return PromptFile(
        name=name.strip(),
        task=task.strip(),
        model=model.strip(),
        settings=dict(raw["settings"]),
        variables=list(raw["variables"]),
        template=raw["template"],
    )
