# PROMPT 09 — PromptOps: versionamento, experimentação e A/B testing

## Missão
Desenvolve uma pequena plataforma para tratar prompts como artefactos de software: criar versão imutável, testar em datasets, promover para production, fazer rollout controlado e comparar comportamento. Pode ser standalone ou módulo do EvalSentinel. Reconhece que Langfuse já oferece prompt version control e experimentos, logo o diferencial será uma camada de **policy gates + integração GitHub Actions + analytics reproduzíveis**.

## Stack
Python FastAPI, Postgres, Redis opcional para cache, Next.js/React dashboard. Integração opcional Langfuse; se self-hosting exigente, um storage versionado próprio mínimo é aceitável desde que não reivindique substituir o ecossistema Langfuse. LLM via provider adapter configurável e mock.

## Domínio e UX
Entidades Prompt, ImmutableVersion, Alias (`staging`, `production`), Dataset, Experiment, Assignment, EvaluationRun, AuditEvent. A UI mostra editor com syntax highlight + variáveis tipadas, diff de versões, conjunto de perguntas, matriz de resultados, custos, latências, winners e rollback. Prompts e datasets com dono/tenant, controlo de acesso, história de alterações e export YAML/JSON.

## Experimentos
- Offline: executar todas as versões sobre o mesmo golden dataset de >=80 exemplos, medir métricas determinísticas e juiz opcional calibrado. Congelar versões de dataset, modelos, temperaturas e settings para comparação justa.
- A/B online: atribuição estável por hash(`experiment_id`, `user_id`) a A ou B, percentual configurável (ex 10/90), registar exposures e resultados sem duplicar, mecanismo de kill switch e consentimento para recolha de feedback. Atribuição nunca muda no meio da experiência.
- Não afirmar que um vencedor é significativo estatisticamente sem amostra adequada e método correcto; apresentar intervalos e aviso `insufficient_sample_size`.

## APIs
`POST /prompts`, `POST /prompts/{id}/versions`, `PUT /prompts/{id}/aliases/{name}`, `GET /prompts/{id}/resolve?alias=production`, `POST /experiments`, `POST /experiments/{id}/run`, `POST /experiments/{id}/exposure`, `GET /experiments/{id}/results`, `POST /experiments/{id}/stop`.

## Testes e segurança
Gates de não-regressão, imutabilidade, rollback, concorrência de aliases, fuga entre tenants, inputs maliciosos, randomized assignment invariants, duplicação de exposures, prompts com PII. Demonstra PR com mudança ruim bloqueada e promoção de variante que passa os gates. Inclui vídeo/demo de timeline de versões e comparação de outputs com métricas reais.

## Regras de execução (obrigatórias)
És um agente sénior de software engineering e AI engineering. A tua missão é IMPLEMENTAR código funcional neste repositório, não apenas escrever um plano ou pseudocódigo. Primeiro inspecciona o repositório; depois propõe em `IMPLEMENTATION_PLAN.md` um plano curto e segue-o por fases até teres uma versão executável. Não pares após criar ficheiros vazios. Usa documentação oficial actual das bibliotecas e fixa versões compatíveis; não inventes APIs nem dependências. Caso não tenhas acesso a rede/credenciais, implementa adaptadores, mocks determinísticos e testes locais, mas distingue explicitamente o que foi testado de verdade do que foi apenas preparado.

Normas comuns: Python 3.11+ (salvo indicação explícita), tipagem, Pydantic v2, configuração por `.env.example`, FastAPI com OpenAPI, Ruff, pytest, logging estruturado sem secrets/PII, Dockerfile, `docker-compose.yml` quando fizer sentido, healthcheck e README claro (arranque, decisões de arquitectura, ameaças, limitações, custos, credenciais e deploy). Não coloques chaves no cliente ou no Git; valida entradas, implementa timeouts/retries limitados e autenticacao para operações administrativas. Inclui modo DEMO com dados sintéticos e sem pagamento; implementa testes unitários e testes de integração determinísticos em CI, mais uma suite de integração real opcional. Escreve `docs/architecture.md`, `docs/decisions.md`, `docs/case-study.md` com métricas REAIS ou campos `TODO: medir` (nunca inventes resultados). Entrega exactamente os comandos de execução e testes e lista limitações.

Para deployment, prepara backend persistente numa VM/serviço de containers e frontend estático quando possível; não assumes que Vercel Functions suporta Redis, workers long-running, volumes persistentes ou treino GPU. Se houver persistência, usa serviço gerido/volume externo e documenta credenciais, migrações e backups. Antes de concluir, executa testes, corrige falhas, regista o output e documenta o que não foi possível executar.
