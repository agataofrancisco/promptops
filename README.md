# PromptOps

Prompts como artefactos de software: versões imutáveis, aliases (`staging`, `production`),
avaliação offline sobre datasets congelados, gates de não-regressão (biblioteca
[RegressionGuard](https://github.com/agataofrancisco/regressionguard) `v0.1.0`), A/B online com
atribuição estável e kill switch, e verificação de Pull Requests.

> Estado: em construção (ver `openspec/changes/bootstrap-promptops/tasks.md`).
> A demonstração usa dados e modelo **sintéticos**; nenhum número aqui mede um LLM real.

## Instalação

Requer Python 3.12. Não requer Docker nem GPU.

```bash
python -m venv .venv
.venv/Scripts/python.exe -m pip install -e ".[dev]"      # Windows (Git Bash: .venv/Scripts/...)
```

## Configuração (variáveis de ambiente)

Não são lidos ficheiros `.env` no repositório. Todas as variáveis usam o prefixo `PROMPTOPS_`.

| Variável | Omissão | Descrição |
|---|---|---|
| `PROMPTOPS_DEMO_MODE` | `false` | Ativa a autenticação demo. Com `false` a API responde 503 (falha fechada). |
| `PROMPTOPS_DEMO_VIEWER_TOKEN` | — | Token Bearer de leitura (papel `viewer`). Definir com o token maintainer. |
| `PROMPTOPS_DEMO_MAINTAINER_TOKEN` | — | Token Bearer de escrita (papel `maintainer`). Tem de ser diferente do viewer. |
| `PROMPTOPS_DATABASE_URL` | `sqlite:///data/promptops.sqlite3` | SQLAlchemy URL; PostgreSQL com `postgresql+psycopg://...`. |
| `PROMPTOPS_GATES_PATH` | `config/gates.yaml` | Gates de não-regressão. |
| `PROMPTOPS_TASK_MODULE` | `targets.support_app` | Módulo que expõe `TASK` (dataset, provider, variáveis). |
| `PROMPTOPS_CORS_ORIGINS` | `["http://localhost:15273"]` | Origens permitidas (lista JSON). |

Os tokens de demonstração não são segredos de produção: são apenas para a demo local.
Não existe fornecedor de identidade para produção (ver `docs/architecture.md`).

## Saúde

```bash
curl http://127.0.0.1:8000/health
```
