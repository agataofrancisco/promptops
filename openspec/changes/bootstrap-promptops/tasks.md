# Tasks

## 0. Fundações

- [x] 0.1 Criar a estrutura `src/promptops/`, `tests/`, `frontend/`, `docs/learn/`, `targets/support_app/`, `prompts/`; verificar com `git status`
- [x] 0.2 Confirmar e fixar versões em `pyproject.toml` (FastAPI, Pydantic v2, SQLAlchemy, httpx, pytest, Ruff, Jinja2, `regressionguard` por versão Git fixada); `Settings`, `.env.example`, `/health`, autenticação demo com papéis; verificar que `ruff check` e `pytest` passam
- [x] 0.3 Escrever `docs/learn/00-visao-geral.md` com o diagrama do pipeline; verificar que corresponde aos módulos
- [x] 0.4 Criar a app de demonstração `targets/support_app` (extracção de encomendas + FAQ) com mock determinístico e um dataset de ≥80 exemplos; verificar que a avaliação base corre com a biblioteca `regressionguard`


## 1. Registo

- [x] 1.1 Criar modelos e migrações (prompts, versions, aliases, datasets, experiments, assignments, exposures, evaluation_runs, audit_events) com imutabilidade e `lock_version`; verificar com testes de 409 por versão imutável e alias concorrente
- [x] 1.2 Implementar o render Jinja2 sandboxed com variáveis tipadas e a detecção de PII no template; verificar com testes de `missing_variable` e `pii_detected`
- [x] 1.3 Implementar `POST /prompts`, `POST /prompts/{id}/versions`, `PUT .../aliases/{name}` e `GET .../resolve` com tenants e papéis, auditoria e exportação YAML/JSON; verificar com testes de 404 cross-tenant e exportação
- [x] 1.4 Escrever `docs/learn/01` a `03`; verificar os exemplos com testes

## 2. Experiências

- [x] 2.1 Implementar a experiência offline congelada (mesmo dataset/modelo/settings, `unfair_comparison`) via biblioteca `regressionguard`; verificar com teste
- [x] 2.2 Implementar a atribuição por hash com persistência, exposições idempotentes, consentimento e kill switch; verificar com testes de estabilidade, distribuição 10/90 sobre 10 000 sintéticos, duplicado e stop
- [x] 2.3 Implementar os resultados com IC (Wilson/Newcombe, bootstrap), MDE e `insufficient_sample_size`; verificar com testes sobre dados com efeito conhecido e com amostra pequena
- [x] 2.4 Escrever `docs/learn/04` e `05`; verificar com a simulação sintética

## 3. Gates, CI e painel

- [x] 3.1 Implementar a promoção condicionada a gates e o rollback com auditoria; verificar com testes de promoção bloqueada, aceite e rollback (`tests/test_promotion.py` 7 passed; confirmado também no painel em 2026-11-27)
- [x] 3.2 Criar o formato `prompts/*.yaml` e `.github/workflows/promptops.yml` (diff → versões candidatas → compare mock → check); verificar com um PR de exemplo mau bloqueado e um bom aprovado, documentados com output real (output real de `promptops.cli ci-check` em `docs/learn/07-ci-de-prompts.md`: PR mau exit 1, PR bom exit 0; reproduzido por `tests/test_ci_check.py`)
- [x] 3.3 Implementar o painel (editor com variáveis, diff de versões, matriz de resultados, custos/latências, vencedores ou aviso, rollback, timeline de versões); verificar no browser (2026-11-27, provider mock: v2 sem citações bloqueada por `no_new_citation_failures`, v3 promovida, rollback para v1, diff v1→v2, matriz offline v1/v2/v3 com custo/latência e timeline de auditoria)
- [x] 3.4 Escrever `docs/learn/06` e `07` e documentar a integração opcional com Langfuse; verificar a consistência

## 4. Entrega

- [x] 4.1 Dockerfile, `docker-compose.yml` (marcado como não testado localmente) e CI (Ruff, pytest, experiência em mock, build do frontend); verificar a validade do workflow (YAML válido; passos locais: ruff, pytest 96 passed, `ci-check`, `npm run build`; `docker compose config -q` OK. `docker compose up --build --wait` OK em 2026-11-27: api healthy, `/health` 200, painel Nginx na porta 15273 com `/` e `/health` 200)
- [x] 4.2 `README.md`, `docs/architecture.md`, `docs/decisions.md` e `docs/case-study.md`; verificar que os comandos correm (2026-11-27: `serve`, `seed-demo`, `npm run dev`, `ci-check`, pytest e ruff corridos; `docker compose up --build` verificado em 2026-11-27)
- [x] 4.3 `docs/learn/08-perguntas-de-entrevista.md` (≥25); verificar a consistência com o código
- [x] 4.4 Revisão de segurança independente; achados e limites documentados em `docs/security-review-independent.md`

## Workflow follow-up

- Gravar a demo da timeline de versões e da comparação.
- Arquivar após revisão.
