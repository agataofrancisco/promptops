# PromptOps

Prompts versionados e imutáveis, aliases (staging/production), avaliação offline, gates de não-regressão e A/B online.

## Stack
Python >=3.12 · código em `src/` · CLI `promptops` (`promptops.cli:main`) · Alembic · Frontend Vite (preview 15273). Sem compose/Dockerfile.

## Directórios
`src/` · `config/` · `data/` · `migrations/` · `prompts/` · `targets/` · `tests/` · `frontend/` · `alembic.ini` · `openspec/{changes,specs,config.yaml}`

## Comandos
- Testes: `pytest`
- Lint: `ruff check .` (line-length 100)
- Frontend (em `frontend/`): `npm run dev`, `npm run build` e `npm run preview`.

## Regras
- Versões de prompt são imutáveis; só os aliases se movem.
- Promoção para production exige gate de não-regressão verde.
- Specs em `openspec/`; sem segredos no repo.
- Trabalhar neste repositório. Consultar apenas a spec relevante em `openspec/specs/` ou na mudança activa em `openspec/changes/`. Abrir `docs/briefing.md` quando for necessário recuperar os objectivos originais.
