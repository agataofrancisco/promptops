"""Demo local: prompt de suporte, dataset congelado e producao inicial (arranque auditado).

Idempotente: executar de novo nao duplica prompt, dataset nem alias.
"""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import select

from promptops.api.app import build_env
from promptops.auth import Principal
from promptops.config import Settings
from promptops.db.models import DatasetRow, PromptRow
from promptops.db.session import init_schema, make_engine, make_session_factory
from promptops.experiments.offline import load_dataset
from promptops.prompt_files import parse_prompt_text
from promptops.registry.audit import utcnow
from promptops.registry.service import PROTECTED_ALIAS, RegistryService

DEMO_ACTOR = Principal(user_id="demo-maintainer", tenant_id="demo", role="maintainer")
PROMPT_FILE = Path("prompts") / "support_assistant.yaml"


def seed_demo(settings: Settings) -> str:
    env = build_env(settings)
    if settings.database_url.startswith("sqlite:///"):
        Path(settings.database_url.removeprefix("sqlite:///")).parent.mkdir(
            parents=True, exist_ok=True
        )
    engine = make_engine(settings.database_url)
    init_schema(engine)
    factory = make_session_factory(engine)
    spec = parse_prompt_text((settings.repo_root / PROMPT_FILE).read_text(encoding="utf-8"))
    dataset_text = env.task.dataset_path.read_text(encoding="utf-8")
    loaded = load_dataset(
        dataset_text, name=env.task.dataset_name, version=env.task.dataset_version
    )
    with factory() as session:
        registry = RegistryService(session)
        prompt = session.scalar(
            select(PromptRow).where(
                PromptRow.tenant_id == DEMO_ACTOR.tenant_id, PromptRow.name == spec.name
            )
        )
        if prompt is None:
            prompt = registry.create_prompt(DEMO_ACTOR, spec.name, spec.task)
            registry.create_version(
                DEMO_ACTOR,
                prompt,
                template=spec.template,
                variables=spec.variables,
                model=spec.model,
                settings=spec.settings,
            )
        dataset = session.scalar(
            select(DatasetRow).where(
                DatasetRow.tenant_id == DEMO_ACTOR.tenant_id,
                DatasetRow.name == env.task.dataset_name,
                DatasetRow.version == env.task.dataset_version,
            )
        )
        if dataset is None:
            from promptops.db.models import DatasetRow as Row

            session.add(
                Row(
                    tenant_id=DEMO_ACTOR.tenant_id,
                    name=env.task.dataset_name,
                    version=env.task.dataset_version,
                    task=env.task.name,
                    content_hash=loaded.content_hash,
                    case_count=len(loaded.cases),
                    content=dataset_text,
                    created_by=DEMO_ACTOR.user_id,
                    created_at=utcnow(),
                )
            )
            session.commit()
        if PROTECTED_ALIAS not in registry.aliases(prompt):
            registry.move_alias(
                DEMO_ACTOR,
                prompt,
                name=PROTECTED_ALIAS,
                number=1,
                expected_lock_version=0,
                action="bootstrap_production",
                extra={"reason": "arranque da demo (auditado)"},
            )
        session.refresh(prompt)
        cases = len(loaded.cases)
    engine.dispose()
    return (
        f"demo pronta: prompt {spec.name!r} (id {prompt.id}), "
        f"dataset com {cases} casos, production = v1"
    )
