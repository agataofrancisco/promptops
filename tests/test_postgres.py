"""PostgreSQL real (pgserver, sem Docker): triggers de imutabilidade e lock otimista de aliases."""

import threading

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from tests.conftest import ACTOR, prompt_spec_kwargs

from promptops.db.session import init_schema, make_engine, make_session_factory
from promptops.errors import DomainError
from promptops.registry.service import RegistryService

pytestmark = pytest.mark.postgres


@pytest.fixture(scope="module")
def pg_engine(pg_uri):
    engine = make_engine(pg_uri)
    init_schema(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def seeded(pg_engine):
    factory = make_session_factory(pg_engine)
    with factory() as session:
        registry = RegistryService(session)
        prompt = registry.create_prompt(
            ACTOR, f"pg-{threading.get_ident()}-{id(object())}", "support_app"
        )
        registry.create_version(ACTOR, prompt, **prompt_spec_kwargs())
        registry.create_version(
            ACTOR,
            prompt,
            **(prompt_spec_kwargs() | {"template": prompt_spec_kwargs()["template"] + "\nv2"}),
        )
        registry.move_alias(
            ACTOR, prompt, name="staging", number=1, expected_lock_version=0, action="alias_moved"
        )
        return prompt.id


def test_trigger_blocks_update_of_a_published_version(pg_engine, seeded):
    with pg_engine.connect() as conn:
        with pytest.raises(DBAPIError, match="immutable_row"):
            conn.execute(
                text("UPDATE prompt_versions SET template = 'x' WHERE prompt_id = :p"),
                {"p": seeded},
            )
            conn.commit()


def test_trigger_blocks_delete_of_a_published_version(pg_engine, seeded):
    with pg_engine.connect() as conn:
        with pytest.raises(DBAPIError, match="immutable_row"):
            conn.execute(text("DELETE FROM prompt_versions WHERE prompt_id = :p"), {"p": seeded})
            conn.commit()


def test_trigger_blocks_update_of_audit_events(pg_engine, seeded):
    with pg_engine.connect() as conn:
        with pytest.raises(DBAPIError, match="immutable_row"):
            conn.execute(
                text("UPDATE audit_events SET actor = 'x' WHERE entity_id = :p"), {"p": str(seeded)}
            )
            conn.commit()


def test_concurrent_alias_moves_on_postgres_have_one_winner(pg_uri, pg_engine, seeded):
    factory = make_session_factory(make_engine(pg_uri))
    barrier = threading.Barrier(2)
    outcomes: list[str] = []

    def attempt(number: int) -> None:
        with factory() as session:
            service = RegistryService(session)
            prompt = service.get_prompt(ACTOR, seeded)
            barrier.wait()
            try:
                service.move_alias(
                    ACTOR,
                    prompt,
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
    with pg_engine.connect() as conn:
        lock = conn.execute(
            text("SELECT lock_version FROM aliases WHERE prompt_id = :p AND name = 'staging'"),
            {"p": seeded},
        ).scalar_one()
    assert lock == 2
