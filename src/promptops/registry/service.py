"""Servico do registo: prompts, versoes imutaveis, aliases com lock e exportacao.

Regras:
- Todo o acesso e filtrado por tenant; recurso de outro tenant responde 404.
- Versoes nunca sao alteradas; qualquer mudanca cria uma versao nova (409 se identica).
- Aliases mudam com `UPDATE ... WHERE lock_version = n`; 0 linhas afetadas = 409.
- `production` nunca muda por este servico: so por promocao com gates (gates/promotion.py).
"""

from __future__ import annotations

import json
from typing import Any

import yaml
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from promptops.auth import Principal
from promptops.db.models import AliasRow, AuditEventRow, PromptRow, PromptVersionRow
from promptops.errors import DomainError, conflict, not_found
from promptops.registry.audit import record_event, utcnow
from promptops.registry.hashing import content_hash
from promptops.render.pii import detect_pii
from promptops.render.renderer import check_template
from promptops.render.variables import validate_declarations

PROTECTED_ALIAS = "production"


class RegistryService:
    def __init__(self, session: Session) -> None:
        self.session = session

    # ----- leituras com tenant -------------------------------------------------------
    def get_prompt(self, actor: Principal, prompt_id: int) -> PromptRow:
        row = self.session.get(PromptRow, prompt_id)
        if row is None or row.tenant_id != actor.tenant_id:
            raise not_found("prompt")
        return row

    def list_prompts(self, actor: Principal) -> list[PromptRow]:
        stmt = (
            select(PromptRow).where(PromptRow.tenant_id == actor.tenant_id).order_by(PromptRow.id)
        )
        return list(self.session.scalars(stmt))

    def list_versions(self, actor: Principal, prompt: PromptRow) -> list[PromptVersionRow]:
        self._own(actor, prompt)
        stmt = (
            select(PromptVersionRow)
            .where(PromptVersionRow.prompt_id == prompt.id)
            .order_by(PromptVersionRow.number)
        )
        return list(self.session.scalars(stmt))

    def get_version(self, actor: Principal, prompt: PromptRow, number: int) -> PromptVersionRow:
        self._own(actor, prompt)
        row = self.session.scalar(
            select(PromptVersionRow).where(
                PromptVersionRow.prompt_id == prompt.id, PromptVersionRow.number == number
            )
        )
        if row is None:
            raise not_found("versao")
        return row

    def aliases(self, prompt: PromptRow) -> dict[str, tuple[AliasRow, int]]:
        """Alias -> (linha, numero da versao)."""
        result: dict[str, tuple[AliasRow, int]] = {}
        stmt = select(AliasRow).where(AliasRow.prompt_id == prompt.id)
        for alias in self.session.scalars(stmt):
            version = self.session.get(PromptVersionRow, alias.version_id)
            result[alias.name] = (alias, version.number if version else -1)
        return result

    def resolve(self, actor: Principal, prompt: PromptRow, alias: str) -> PromptVersionRow:
        self._own(actor, prompt)
        entry = self.aliases(prompt).get(alias)
        if entry is None:
            raise not_found("alias")
        return self.session.get(PromptVersionRow, entry[0].version_id)  # type: ignore[return-value]

    def audit_events(self, actor: Principal, prompt: PromptRow) -> list[AuditEventRow]:
        self._own(actor, prompt)
        stmt = (
            select(AuditEventRow)
            .where(
                AuditEventRow.tenant_id == actor.tenant_id,
                AuditEventRow.entity_type == "prompt",
                AuditEventRow.entity_id == str(prompt.id),
            )
            .order_by(AuditEventRow.id)
        )
        return list(self.session.scalars(stmt))

    # ----- escritas ------------------------------------------------------------------
    def create_prompt(self, actor: Principal, name: str, task: str) -> PromptRow:
        if not isinstance(name, str) or not name.strip() or len(name) > 120:
            raise DomainError(422, "invalid_name", "nome invalido")
        if not isinstance(task, str) or not task.strip():
            raise DomainError(422, "invalid_task", "task invalida")
        row = PromptRow(
            tenant_id=actor.tenant_id,
            name=name.strip(),
            task=task.strip(),
            created_by=actor.user_id,
            created_at=utcnow(),
        )
        self.session.add(row)
        try:
            self.session.flush()
        except IntegrityError as exc:
            self.session.rollback()
            raise conflict("prompt_exists", "ja existe um prompt com este nome") from exc
        record_event(
            self.session,
            tenant_id=actor.tenant_id,
            actor=actor.user_id,
            action="prompt_created",
            entity_type="prompt",
            entity_id=row.id,
            detail={"name": row.name, "task": row.task},
        )
        self.session.commit()
        return row

    def create_version(
        self,
        actor: Principal,
        prompt: PromptRow,
        *,
        template: str,
        variables: Any,
        model: str,
        settings: Any,
        pii_override_reason: str | None = None,
    ) -> PromptVersionRow:
        self._own(actor, prompt)
        declarations = validate_declarations(variables)
        check_template(template, {decl["name"] for decl in declarations})
        if not isinstance(model, str) or not model.strip():
            raise DomainError(422, "invalid_model", "modelo em falta")
        if not isinstance(settings, dict):
            raise DomainError(422, "invalid_settings", "settings tem de ser um objeto")

        findings = detect_pii(template)
        override = None
        if findings:
            if not isinstance(pii_override_reason, str) or not pii_override_reason.strip():
                raise DomainError(
                    422,
                    "pii_detected",
                    "pii_detected: o template contem dados pessoais",
                    findings=[item.as_dict() for item in findings],
                )
            override = pii_override_reason.strip()

        digest = content_hash(template, declarations, model.strip(), settings)
        number = self._next_number(prompt)
        row = PromptVersionRow(
            prompt_id=prompt.id,
            number=number,
            template=template,
            variables=declarations,
            model=model.strip(),
            settings=settings,
            content_hash=digest,
            pii_override_reason=override,
            created_by=actor.user_id,
            created_at=utcnow(),
        )
        self.session.add(row)
        try:
            self.session.flush()
        except IntegrityError as exc:
            self.session.rollback()
            raise conflict(
                "version_exists", "ja existe uma versao com este conteudo", content_hash=digest
            ) from exc
        if override:
            record_event(
                self.session,
                tenant_id=actor.tenant_id,
                actor=actor.user_id,
                action="pii_override",
                entity_type="prompt",
                entity_id=prompt.id,
                detail={"version": number, "reason": override, "kinds": [f.kind for f in findings]},
            )
        record_event(
            self.session,
            tenant_id=actor.tenant_id,
            actor=actor.user_id,
            action="version_created",
            entity_type="prompt",
            entity_id=prompt.id,
            detail={"version": number, "content_hash": digest},
        )
        self.session.commit()
        return row

    def set_alias(
        self,
        actor: Principal,
        prompt: PromptRow,
        *,
        name: str,
        number: int,
        expected_lock_version: int,
    ) -> AliasRow:
        """Move um alias nao protegido (ex.: staging). `production` exige promocao com gates."""
        if name == PROTECTED_ALIAS:
            raise conflict(
                "gate_required",
                "production so muda por promocao com gates (POST /prompts/{id}/promotions)",
            )
        return self.move_alias(
            actor,
            prompt,
            name=name,
            number=number,
            expected_lock_version=expected_lock_version,
            action="alias_moved",
        )

    def rollback(
        self,
        actor: Principal,
        prompt: PromptRow,
        *,
        name: str,
        number: int,
        expected_lock_version: int,
    ) -> AliasRow:
        """Repoe um alias para uma versao anterior, sem nova avaliacao, com auditoria."""
        if name not in self.aliases(prompt):
            raise not_found("alias")
        return self.move_alias(
            actor,
            prompt,
            name=name,
            number=number,
            expected_lock_version=expected_lock_version,
            action="rollback",
        )

    def move_alias(
        self,
        actor: Principal,
        prompt: PromptRow,
        *,
        name: str,
        number: int,
        expected_lock_version: int,
        action: str,
        extra: dict[str, Any] | None = None,
    ) -> AliasRow:
        """Mudanca de alias serializada por `lock_version`. Conflitos ficam auditados."""
        self._own(actor, prompt)
        if not isinstance(name, str) or not name.strip() or len(name) > 64:
            raise DomainError(422, "invalid_alias", "nome de alias invalido")
        if not isinstance(expected_lock_version, int) or expected_lock_version < 0:
            raise DomainError(422, "invalid_lock_version", "expected_lock_version invalido")
        target = self.get_version(actor, prompt, number)
        name = name.strip()
        current = self.aliases(prompt).get(name)
        detail = {
            "alias": name,
            "to_version": number,
            "from_version": current[1] if current else None,
            **(extra or {}),
        }

        if current is None:
            if expected_lock_version != 0:
                self._record_conflict(actor, prompt, name, expected_lock_version, None)
                raise conflict(
                    "alias_conflict", "alias nao existe; expected_lock_version deve ser 0"
                )
            row = AliasRow(
                prompt_id=prompt.id,
                name=name,
                version_id=target.id,
                lock_version=1,
                updated_by=actor.user_id,
                updated_at=utcnow(),
            )
            self.session.add(row)
            try:
                self.session.flush()
            except IntegrityError as exc:
                self.session.rollback()
                self._record_conflict(actor, prompt, name, expected_lock_version, None)
                raise conflict("alias_conflict", "alias alterado concorrentemente") from exc
            self._audit_move(actor, prompt, action, detail | {"lock_version": 1})
            self.session.commit()
            return row

        alias_row = current[0]
        stmt = (
            update(AliasRow)
            .where(AliasRow.id == alias_row.id, AliasRow.lock_version == expected_lock_version)
            .values(
                version_id=target.id,
                lock_version=AliasRow.lock_version + 1,
                updated_by=actor.user_id,
                updated_at=utcnow(),
            )
            .execution_options(synchronize_session=False)
        )
        result = self.session.execute(stmt)
        if result.rowcount != 1:
            self.session.rollback()
            live = self.session.get(AliasRow, alias_row.id)
            live_lock = live.lock_version if live else None
            self._record_conflict(actor, prompt, name, expected_lock_version, live_lock)
            raise conflict(
                "alias_conflict",
                "alias alterado concorrentemente; releia o estado e tente de novo",
                current_lock_version=live_lock,
            )
        self.session.expire(alias_row)
        self._audit_move(actor, prompt, action, detail | {"lock_version": alias_row.lock_version})
        self.session.commit()
        return alias_row

    def export(self, actor: Principal, prompt: PromptRow, fmt: str) -> str:
        if fmt not in {"yaml", "json"}:
            raise DomainError(422, "invalid_format", "formato deve ser yaml ou json")
        versions = self.list_versions(actor, prompt)
        aliases = self.aliases(prompt)
        document = {
            "name": prompt.name,
            "task": prompt.task,
            "versions": [
                {
                    "number": v.number,
                    "template": v.template,
                    "variables": v.variables,
                    "model": v.model,
                    "settings": v.settings,
                    "content_hash": v.content_hash,
                    "created_by": v.created_by,
                    "created_at": v.created_at.isoformat(),
                }
                for v in versions
            ],
            "aliases": {name: number for name, (_, number) in sorted(aliases.items())},
        }
        if fmt == "json":
            return json.dumps(document, ensure_ascii=False, indent=2)
        return yaml.safe_dump(document, sort_keys=False, allow_unicode=True)

    # ----- internos ------------------------------------------------------------------
    def _own(self, actor: Principal, prompt: PromptRow) -> None:
        if prompt.tenant_id != actor.tenant_id:
            raise not_found("prompt")

    def _next_number(self, prompt: PromptRow) -> int:
        current = self.session.scalar(
            select(PromptVersionRow.number)
            .where(PromptVersionRow.prompt_id == prompt.id)
            .order_by(PromptVersionRow.number.desc())
            .limit(1)
        )
        return (current or 0) + 1

    def _audit_move(
        self, actor: Principal, prompt: PromptRow, action: str, detail: dict[str, Any]
    ) -> None:
        record_event(
            self.session,
            tenant_id=actor.tenant_id,
            actor=actor.user_id,
            action=action,
            entity_type="prompt",
            entity_id=prompt.id,
            detail=detail,
        )

    def _record_conflict(
        self,
        actor: Principal,
        prompt: PromptRow,
        name: str,
        expected: int,
        live_lock: int | None,
    ) -> None:
        """Regista o conflito numa transacao propria para sobreviver ao rollback do pedido."""
        self.session.rollback()
        record_event(
            self.session,
            tenant_id=actor.tenant_id,
            actor=actor.user_id,
            action="alias_conflict",
            entity_type="prompt",
            entity_id=prompt.id,
            detail={"alias": name, "expected_lock_version": expected, "live": live_lock},
        )
        self.session.commit()
