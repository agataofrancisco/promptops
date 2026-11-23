"""Ponto de entrada da API: `uvicorn promptops.main:app` (ver README)."""

from promptops.api.app import create_app

app = create_app()
