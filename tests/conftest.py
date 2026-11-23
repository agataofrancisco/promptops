"""Fixtures partilhadas: base SQLite isolada por teste, cliente HTTP e PostgreSQL real (pgserver).

Os tokens de demo sao de teste e vivem so em memoria. Nenhum teste le ficheiros .env.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from promptops.api.app import build_env, create_app
from promptops.auth import Principal
from promptops.config import REPO_ROOT, Settings, get_settings
from promptops.db.session import init_schema, make_engine, make_session_factory
from promptops.experiments.service import EvalEnv
from promptops.prompt_files import parse_prompt_text

VIEWER_TOKEN = "viewer-test-token"
MAINTAINER_TOKEN = "maint-test-token"
MAINT = {"Authorization": f"Bearer {MAINTAINER_TOKEN}"}
VIEW = {"Authorization": f"Bearer {VIEWER_TOKEN}"}
ACTOR = Principal(user_id="demo-maintainer", tenant_id="demo", role="maintainer")
OTHER_TENANT = Principal(user_id="intruso", tenant_id="outro", role="maintainer")
PROMPT_FILE = REPO_ROOT / "prompts" / "support_assistant.yaml"


def make_settings(db_url: str) -> Settings:
    return Settings(
        _env_file=None,
        demo_mode=True,
        demo_viewer_token=VIEWER_TOKEN,
        demo_maintainer_token=MAINTAINER_TOKEN,
        database_url=db_url,
        repo_root=REPO_ROOT,
        gates_path=REPO_ROOT / "config" / "gates.yaml",
        task_module="targets.support_app",
        cors_origins=[],
    )


@pytest.fixture(scope="session")
def env() -> EvalEnv:
    return build_env(make_settings("sqlite:///:memory:"))


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return make_settings(f"sqlite:///{(tmp_path / 'promptops.sqlite3').as_posix()}")


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app) as test_client:
        yield test_client
    app.state.engine.dispose()


@pytest.fixture
def session(settings: Settings):  # type: ignore[no-untyped-def]
    engine = make_engine(settings.database_url)
    init_schema(engine)
    factory = make_session_factory(engine)
    db = factory()
    try:
        yield db
    finally:
        db.close()
        engine.dispose()


def prompt_spec_kwargs() -> dict:
    spec = parse_prompt_text(PROMPT_FILE.read_text(encoding="utf-8"))
    return {
        "template": spec.template,
        "variables": spec.variables,
        "model": spec.model,
        "settings": spec.settings,
    }


@pytest.fixture(scope="session")
def pg_uri(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    """PostgreSQL real via pgserver (sem Docker). Arranque lento: partilhado pela sessao."""
    pgserver = pytest.importorskip("pgserver")
    server = pgserver.get_server(tmp_path_factory.mktemp("pgdata"), cleanup_mode="stop")
    uri = server.get_uri().replace("postgresql://", "postgresql+psycopg://", 1)
    yield uri
    server.cleanup()
