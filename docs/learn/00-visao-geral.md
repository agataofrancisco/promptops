# 00 · Visão geral do PromptOps

## O problema

Na maioria das equipas, os prompts vivem em strings espalhadas pelo código. Mudam sem revisão,
ninguém sabe qual a versão que está em produção, e ninguém sabe se a nova versão é melhor ou pior
do que a anterior. Quando um prompt regride, a única forma de o descobrir é um cliente reclamar.

O PromptOps trata o prompt como um artefacto de software:

- **versões imutáveis**: uma versão publicada nunca muda; qualquer alteração cria uma versão nova;
- **aliases**: `staging` e `production` apontam para uma versão concreta;
- **avaliação offline**: todas as versões correm sobre o mesmo dataset congelado, com o mesmo modelo
  e as mesmas settings, e a comparação é emparelhada;
- **gates de política**: uma promoção para `production` é recusada se um gate crítico falhar;
- **A/B online**: atribuição estável por hash, exposições sem duplicados, kill switch;
- **integração com Pull Requests**: um PR que altera um prompt é avaliado e bloqueado ou aprovado.

Tudo isto é demonstrado sobre uma app de apoio ao cliente fictícia (estado de encomendas e FAQ).
Os dados e o modelo são **sintéticos**; não há nenhum LLM real nesta demonstração.

## Pipeline

```mermaid
flowchart LR
    A[prompts/*.yaml<br/>no Git] -->|PR| B[ci-check]
    B --> C[(registo efémero<br/>SQLite)]
    D[(registo PromptOps<br/>SQLite / PostgreSQL)] --> E[render<br/>Jinja2 sandboxed]
    E --> F[provider<br/>sintético]
    G[(dataset congelado<br/>80 casos)] --> H[experiência offline]
    C --> H
    D --> H
    H --> I[RegressionGuard<br/>rg.compare + gates]
    I -->|gate crítico falhou| X[bloqueia promoção / PR]
    I -->|ok| P[alias production<br/>lock otimista]
    P --> D
    Q[A/B online] --> R[atribuição por hash<br/>exposições idempotentes]
    R --> S[resultados<br/>Wilson / Newcombe]
```

## Mapa de módulos

| Etapa | Ficheiro | Papel |
|---|---|---|
| Modelos e triggers | `src/promptops/db/models.py`, `db/schema.py` | tabelas; imutabilidade na base de dados |
| Render | `src/promptops/render/` | variáveis tipadas, Jinja2 sandboxed, PII |
| Registo | `src/promptops/registry/service.py` | versões, aliases com lock, tenants, auditoria |
| Avaliação offline | `src/promptops/experiments/offline.py` | `RunRecord` e `rg.compare` |
| Gates e promoção | `src/promptops/gates/promotion.py` | `production` só com gates; rollback |
| A/B online | `src/promptops/experiments/service.py`, `assignment.py` | atribuição, exposições, kill switch |
| Estatística | `src/promptops/stats/` | Wilson, Newcombe, bootstrap, poder, decisão |
| API | `src/promptops/api/` | FastAPI, papéis, erros de domínio com `code` |
| CI de PRs | `src/promptops/ci.py`, `cli.py` | avaliação de `prompts/*.yaml` alterados |
| Alvo de demonstração | `targets/support_app/` | dataset sintético, avaliadores, modelo simulado |

## Porque é que a biblioteca RegressionGuard é usada

O PromptOps não reimplementa a comparação emparelhada nem os gates. A biblioteca
`regressionguard` (versão `v0.1.0`, fixada ao commit
`eee0b114709fe18c17b3ac85016f04018a0d3655`) fornece `compare`, `load_gates` e o registo de
avaliadores. O PromptOps constrói `RunRecord` a partir das suas execuções e deixa a biblioteca
decidir. Isto torna a decisão reproduzível e separa a política (gates em YAML) do mecanismo.

## Verificação desta etapa

Comandos executados (a partir da raiz do repositório):

```bash
python -m targets.support_app.build_golden        # gera 80 casos sintéticos
python -m pytest tests/test_foundation.py -q      # 9 testes: health, papéis, config, baseline
```

O teste `test_support_app_baseline_runs_on_80_synthetic_cases` corre a versão de referência sobre
os 80 casos e exige taxa de aprovação de 100 %. Sem esta base de referência limpa, nenhum gate
teria significado.

## Perguntas para rever

1. Porque é que a versão de referência tem de passar todos os casos sintéticos?
2. O que muda se o `provider` for um LLM real? (Resposta: só o `provider`; o render e os gates são os mesmos.)
3. Porque é que `production` não pode ser alterado com `PUT /aliases/production`?
