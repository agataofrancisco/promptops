# 02 · Imutabilidade e aliases

## O problema

Se uma versão de prompt pode ser editada depois de publicada, a pergunta "o que estava em
produção às 14h de ontem?" não tem resposta. Um incidente torna-se impossível de reproduzir, e um
rollback não sabe o que restaurar. Ao mesmo tempo, as equipas precisam de apontar para "a versão
boa" sem reescrever a string em cada ambiente.

A solução tem duas partes: **versões imutáveis** (o conteúdo nunca muda) e **aliases** (ponteiros
mutáveis como `production` e `staging` que apontam para uma versão).

## O que entra e o que sai (saída real)

```text
POST /prompts/1/versions (mesmo conteúdo outra vez) -> 409 {"code": "version_exists", "message": "ja existe uma versao com este conteudo", "details": {"content_hash": "a0ce3508...07fe2d"}}
PUT  /prompts/1/versions/1                         -> 409 {"code": "version_immutable", "message": "a versao 1 e imutavel; crie uma nova versao com POST /prompts/{id}/versions"}
PUT  /prompts/1/aliases/staging  (lock 0)          -> {"name": "staging", "version_number": 1, "lock_version": 1}
PUT  /prompts/1/aliases/staging  (lock 0, repetido) -> 409 {"code": "alias_conflict", "message": "alias alterado concorrentemente; releia o estado e tente de novo", "details": {"current_lock_version": 1}}
UPDATE direto em prompt_versions (SQLite)          -> IntegrityError (sqlite3.IntegrityError) version_immutable
```

Três camadas de defesa aparecem aqui: a API devolve `409 version_immutable`, a camada de serviço
nunca escreve em versões, e a base de dados recusa um `UPDATE` feito por fora da aplicação.

## Como funciona por dentro

- Modelo: `src/promptops/db/models.py:37` (`PromptVersionRow`) com `UniqueConstraint(prompt_id,
  number)` e `UniqueConstraint(prompt_id, content_hash)`. A segunda garante que o mesmo conteúdo
  não é registado duas vezes com números diferentes.
- Hash canónico do conteúdo: `src/promptops/registry/hashing.py` (JSON ordenado, SHA-256).
- Trigger SQLite: `src/promptops/db/schema.py:35` cria `BEFORE UPDATE` e `BEFORE DELETE` que
  fazem `RAISE(ABORT, 'version_immutable')`. Em PostgreSQL usa-se uma função PL/pgSQL que lança
  `immutable_row: prompt_versions` (`schema.py:44`). A mesma lógica está na migração
  `migrations/versions/776a68abc72c_initial_schema.py`.
- Aliases: `PUT` sem `production`. Um alias é uma linha de `aliases` com `version_id` e
  `lock_version`. A mudança é `UPDATE ... WHERE lock_version = n`; a lógica está em
  `src/promptops/registry/service.py:249` (`move_alias`). `production` tem rota própria
  (`service.py:214`) que devolve `409 gate_required`, porque só muda por promoção com gates.
- A auditoria também é append-only: `audit_events` tem o mesmo trigger.

## Porquê esta escolha

- **Imutabilidade na base de dados, não só no código**: qualquer ferramenta com acesso SQL
  (um script de manutenção, um painel administrativo) continuaria a poder editar uma versão. O
  trigger é a última linha de defesa.
- **Alias separado da versão**: promover é mudar um ponteiro; não há cópia do template. Um
  rollback é outro ponteiro (ver `04`/`06`), sem reescrever nada.
- **Número sequencial por prompt**: as pessoas referem-se a "a versão 4". O hash é a identidade
  técnica e serve para deduplicar e exportar, mas não substitui o número na conversa.

## Alternativas

- **Editar versões e manter histórico de auditoria**: resolve o "quem mudou o quê", mas não
  garante que a versão medida é a versão servida. Rejeitado: a avaliação mediu o conteúdo, não o
  histórico.
- **Tags Git como fonte única**: excelente para código; obriga a um deploy para mudar um alias
  e não funciona para a resolução em tempo real pela API.
- **Imutabilidade só por convenção**: depende de disciplina. Um `UPDATE` esquecido estraga a
  reprodutibilidade sem aviso.

## Como falha (testes)

- `tests/test_registry.py::test_editing_a_version_returns_409_version_immutable`.
- `tests/test_registry.py::test_create_version_then_identical_content_is_rejected` (`version_exists`).
- `tests/test_registry.py::test_production_cannot_be_moved_without_gates` (`gate_required`).
- `tests/test_postgres.py::test_trigger_blocks_update_of_a_published_version` (PostgreSQL real).
- `tests/test_postgres.py::test_trigger_blocks_delete_of_a_published_version`.
- `tests/test_postgres.py::test_trigger_blocks_update_of_audit_events`.
- Migração: `alembic upgrade head` e `alembic downgrade base` correram sobre SQLite com os
  dois triggers presentes (`sqlite_master` lista `prompt_versions_no_update` etc.).

## Perguntas de entrevista

1. **Porque é que uma versão alterada precisa de um número novo e não de uma data?** Porque o
   número é estável e referenciável ("v4"); a data muda com a reexportação e não identifica o
   conteúdo. O hash identifica o conteúdo.
2. **Qual é a diferença entre `version_exists` e `version_immutable`?** O primeiro é uma tentativa
   de criar uma versão que já existe (409 por duplicado de conteúdo); o segundo é uma tentativa de
   alterar uma versão publicada (409 pela regra de imutabilidade).
3. **Se o trigger existe, porque é que o código também não faz UPDATE?** Porque o código não tem
   esse caminho; o trigger apanha o que fica fora do código. Defesa em profundidade.
4. **Porque é que `production` é especial?** Porque mudá-lo sem avaliação é a única forma de
   publicar uma regressão. As rotas de `staging` e de outros aliases são livres; `production` exige
   promoção com gates.
5. **O que acontece a um rollback?** É um `move_alias` para uma versão anterior, sem avaliação,
   com `action=rollback` na auditoria. Não há nada para "desfazer": a versão antiga nunca mudou.
