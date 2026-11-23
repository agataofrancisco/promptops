"""Hash canonico do conteudo de uma versao (identidade para deduplicacao e exportacao)."""

from __future__ import annotations

import hashlib
import json
from typing import Any


def content_hash(template: str, variables: list[dict[str, Any]], model: str, settings: dict) -> str:
    payload = {
        "template": template,
        "variables": variables,
        "model": model,
        "settings": settings,
    }
    text = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
