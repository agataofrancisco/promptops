"""Triggers que tornam versoes e auditoria imutaveis na propria base de dados.

A camada de repositorio nunca faz UPDATE/DELETE nestas tabelas; os triggers sao a
defesa em profundidade (um cliente SQL direto tambem falha).
"""

from __future__ import annotations

from sqlalchemy import Engine, text

IMMUTABLE_TABLES = {
    "prompt_versions": "version_immutable",
    "audit_events": "audit_immutable",
}


def install_immutability_triggers(engine: Engine) -> None:
    if engine.dialect.name == "sqlite":
        _install_sqlite(engine)
    elif engine.dialect.name == "postgresql":
        _install_postgres(engine)
    else:  # pragma: no cover - dialeto nao suportado
        raise RuntimeError(f"dialeto sem triggers de imutabilidade: {engine.dialect.name}")


def _install_sqlite(engine: Engine) -> None:
    with engine.begin() as conn:
        for table, code in IMMUTABLE_TABLES.items():
            for op in ("UPDATE", "DELETE"):
                name = f"{table}_no_{op.lower()}"
                conn.execute(text(f"DROP TRIGGER IF EXISTS {name}"))
                conn.execute(
                    text(
                        f"CREATE TRIGGER {name} BEFORE {op} ON {table} "
                        f"BEGIN SELECT RAISE(ABORT, '{code}'); END"
                    )
                )


def _install_postgres(engine: Engine) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE OR REPLACE FUNCTION promptops_block_mutation() RETURNS trigger "
                "AS $$ BEGIN RAISE EXCEPTION 'immutable_row: %', TG_TABLE_NAME; END; $$ "
                "LANGUAGE plpgsql"
            )
        )
        for table in IMMUTABLE_TABLES:
            conn.execute(text(f"DROP TRIGGER IF EXISTS {table}_no_mutation ON {table}"))
            conn.execute(
                text(
                    f"CREATE TRIGGER {table}_no_mutation BEFORE UPDATE OR DELETE ON {table} "
                    "FOR EACH ROW EXECUTE FUNCTION promptops_block_mutation()"
                )
            )
