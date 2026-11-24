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

As definições são lidas do ambiente e do ficheiro `.env` local (não versionado). Todas as variáveis
usam o prefixo `PROMPTOPS_`. Para começar, copia `.env.example` para `.env` e substitui os dois
tokens por valores diferentes adequados à tua máquina.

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

## Arranque local

Ativa a autenticação demo com os dois tokens do `.env` antes de iniciar a API. Sem
`PROMPTOPS_DEMO_MODE=true` a API falha fechado com `503`; os tokens demo servem apenas para
desenvolvimento local.

```powershell
python -m promptops.cli serve --port 8000
```

Em outro terminal, importe a demo inicial (prompt, dataset e alias `production`) e inicie o painel:

```powershell
python -m promptops.cli seed-demo
cd frontend
npm ci
npm run dev
```

O painel abre em `http://localhost:15273` e encaminha `/api` para a API em `127.0.0.1:18080`.
Para usar a porta 8000 do exemplo, inicie o frontend com `PROMPTOPS_API_URL=http://127.0.0.1:8000`
no ambiente antes de `npm run dev`. O backend aceita o token Bearer no campo de token demo. Os
comandos acima documentam o arranque; a verificação do stack completo continua pendente no
OpenSpec.

## Arranque com Docker Compose

O Compose sobe a API com SQLite persistente e o painel Nginx, que encaminha `/api` para a API
na mesma origem. É um demo local: os tokens predefinidos são públicos e não servem para uma
instância exposta. Define `PROMPTOPS_DEMO_VIEWER_TOKEN` e `PROMPTOPS_DEMO_MAINTAINER_TOKEN` no
ambiente para substituir os valores locais.

```powershell
docker compose config
docker compose up --build
docker compose exec api python -m promptops.cli seed-demo
```

Painel: `http://localhost:15273`. API e OpenAPI: `http://localhost:18080/health` e
`http://localhost:18080/docs`. No campo de token, usa `promptops-maintainer-demo-only` para
alterar prompts ou `promptops-viewer-demo-only` para leitura, salvo se definiste outros tokens.
Os dados ficam no volume `promptops-data`. O Compose está declarado como demo e ainda não foi
validado por um arranque completo dos containers neste ambiente.

## Documentação do projeto

- [Arquitetura](docs/architecture.md): módulos, dados e limites de execução.
- [Decisões](docs/decisions.md): escolhas de versionamento, avaliação, estatística e autenticação.
- [Estudo de caso](docs/case-study.md): fluxo demonstrável, evidência sintética e medições ainda
  necessárias.
- [Tarefas OpenSpec](openspec/changes/bootstrap-promptops/tasks.md): estado de implementação e
  validação.
