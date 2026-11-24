# Arquitectura do PromptOps

## Componentes

```mermaid
flowchart LR
    UI[React / Vite] -->|Bearer + JSON| API[FastAPI]
    API --> AUTH[Autenticação demo e papéis]
    API --> DB[(SQLite local / PostgreSQL)]
    API --> REG[Serviços do registo]
    REG --> VER[Versões imutáveis]
    REG --> ALIAS[Aliases com lock_version]
    API --> EXP[Serviço de experiências]
    EXP --> RENDER[Jinja2 sandboxed + validação de variáveis]
    RENDER --> TASK[TaskDefinition]
    TASK --> MOCK[Provider sintético]
    EXP --> RG[RegressionGuard compare + gates]
    API --> STATS[Wilson / Newcombe / bootstrap]
    CI[GitHub Actions prompt check] --> CIE[SQLite efémero + mock]
    CIE --> RG
```

## Caminho de uma avaliação offline

1. A API valida o papel e o tenant antes de carregar prompt, versões e dataset.
2. O serviço valida o JSONL congelado e verifica que há pelo menos 80 casos. Por omissão, todas as
   versões partilham modelo e settings; uma comparação incompatível falha com
   `unfair_comparison`.
3. Cada template é renderizado no `SandboxedEnvironment` com variáveis declaradas e validadas. A
   criação da versão também verifica PII e regista qualquer override com motivo.
4. A tarefa seleccionada (`PROMPTOPS_TASK_MODULE`) envia os valores renderizados ao provider da
   demonstração. O provider atual é determinístico e sintético.
5. Os resultados são convertidos para `RunRecord`; RegressionGuard compara casos emparelhados e
   avalia `config/gates.yaml`.
6. A promoção grava a avaliação. Um gate crítico falhado mantém `production` no baseline e regista
   o bloqueio; caso contrário, o alias muda com `expected_lock_version` e auditoria.

## Dados persistidos

`PromptRow` identifica um prompt por tenant. `PromptVersionRow` guarda template, schema de
variáveis, modelo, settings e hash de conteúdo. `AliasRow` é o ponteiro que pode mudar. Datasets
guardam o conteúdo JSONL e hash. Experiências, atribuições, exposições, consentimentos,
avaliações e eventos de auditoria preservam o estado e os resultados.

O esquema é criado por `db/schema.py`; SQLite é a opção local e PostgreSQL é suportado via
SQLAlchemy. Versões e eventos de auditoria têm protecção contra alteração e eliminação no banco.

## A/B online

O serviço escolhe o braço por bucket derivado de SHA-256 de `experiment_id:user_id`, persiste a
primeira atribuição e torna exposições idempotentes por chave. O feedback só conta com consentimento.
Taxas binárias usam Wilson/Newcombe; métricas contínuas usam bootstrap. O estado da experiência e o
kill switch são persistidos no registo.

## Limites actuais

- Identidade demo contém um principal fixo de viewer e outro de maintainer, no tenant `demo`.
  Não é um fornecedor de identidade multi-tenant para produção.
- A tarefa e o provider são configuráveis no código; o provider incluído não chama um modelo real.
- A API não expõe execução arbitrária de ferramentas ou chamada de LLM remota.
- O frontend encaminha `/api` para a API local por configuração Vite.
- A validação do stack completo continua pendente; ver a lista de tarefas OpenSpec. A app de
  demonstração não deve ser exposta como serviço de produção.
