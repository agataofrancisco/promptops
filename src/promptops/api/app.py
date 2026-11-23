"""Fabrica da aplicacao FastAPI: estado (sessoes, ambiente de avaliacao) e erros de dominio."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import regressionguard as rg
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

import promptops
from promptops.config import Settings, get_settings
from promptops.db.session import init_schema, make_engine, make_session_factory
from promptops.errors import DomainError
from promptops.experiments.service import EvalEnv
from promptops.experiments.task import load_task


def build_env(settings: Settings) -> EvalEnv:
    """Carrega tarefa, gates e raiz do repositorio. Falha cedo se a configuracao for invalida."""
    task = load_task(settings.task_module)
    gates = rg.load_gates(Path(settings.gates_path))
    return EvalEnv(task=task, gates=gates, root=Path(settings.repo_root))


def create_app(settings: Settings | None = None, *, init_db: bool = True) -> FastAPI:
    from promptops.api.routes_datasets import router as datasets_router
    from promptops.api.routes_experiments import router as experiments_router
    from promptops.api.routes_prompts import router as prompts_router

    settings = settings or get_settings()
    app = FastAPI(title="PromptOps", version=promptops.__version__)
    engine = make_engine(settings.database_url)
    if init_db:
        if settings.database_url.startswith("sqlite:///"):
            db_path = Path(settings.database_url.removeprefix("sqlite:///"))
            db_path.parent.mkdir(parents=True, exist_ok=True)
        init_schema(engine)
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = make_session_factory(engine)
    app.state.env = build_env(settings)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.exception_handler(DomainError)
    async def _domain_error(_request: Request, exc: DomainError) -> JSONResponse:
        body: dict[str, Any] = {"code": exc.code, "message": exc.message}
        if exc.details:
            body["details"] = exc.details
        return JSONResponse(status_code=exc.status, content=body)

    @app.get("/health")
    def health() -> dict[str, str]:
        """Metadados de servico nao sensiveis."""
        return {"service": "promptops", "status": "ok", "version": promptops.__version__}

    app.include_router(prompts_router)
    app.include_router(datasets_router)
    app.include_router(experiments_router)
    return app


def get_session(request: Request) -> Iterator[Session]:
    session: Session = request.app.state.session_factory()
    try:
        yield session
    finally:
        session.close()


def get_env(request: Request) -> EvalEnv:
    env: EvalEnv = request.app.state.env
    return env
