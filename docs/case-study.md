# Estudo de caso: evolução de um prompt de suporte

## Contexto

Uma equipa fictícia mantém um assistente de FAQ e estado de encomendas. A versão de prompt é
tratada como artefacto: template, variáveis, modelo e settings são congelados juntos. Alterações
devem ser revistas antes de trocar o alias de produção.

## Fluxo de demonstração

1. Criar/importar a demo local com `python -m promptops.cli seed-demo`.
2. Abrir o painel e seleccionar o prompt de suporte.
3. Criar uma nova versão, mantendo modelo e settings para preservar uma comparação justa.
4. Executar a comparação offline sobre o dataset sintético de 80 casos. Os avaliadores verificam
   campos estruturados, schema JSON, citações e abstinência.
5. Tentar promover a candidata. A API grava a avaliação e só move `production` quando os gates
   críticos passam. Se necessário, usar rollback auditado para regressar a uma versão conhecida.
6. Para experimentar comportamento A/B, criar uma experiência com braços, percentagens, consentimento
   e MDE. O painel mostra a amostra, diferença e intervalo; amostra insuficiente não produz vencedor.

## O que o caso demonstra

- Versões imutáveis e alias com concorrência optimista.
- Avaliação repetível sobre os mesmos casos e registo de evidência da promoção.
- Bloqueio de regressões críticas e recuperação auditada.
- Atribuição estável e decisão estatística conservadora em experiências A/B.
- Integração de CI para rever alterações nos ficheiros de prompt.

## Resultados e limites

Não há resultados de um modelo LLM real nesta demonstração. O provider e os dados são sintéticos;
as saídas são determinísticas. A taxa base, custos e latências observados no modo mock só validam
os mecanismos de avaliação e de gate.

| Medida | Resultado actual | Evidência necessária para resultado real |
|---|---|---|
| Casos no dataset de referência | 80 sintéticos | manter versão/hash e revisão humana dos rótulos |
| Pass rate do baseline (mock) | 1,000 em 80 casos (`ci-check` local, 2026-11-27) | repetir com provider real |
| Regressões bloqueadas numa versão má | PR sem citações: 1,000 → 0,625, 30 falhas novas de citação, exit 1 (output real em `docs/learn/07`, corrido localmente) | resumo real de GitHub Actions |
| Promoção bloqueada e promoção aceite | verificado no painel em 2026-11-27: v2 bloqueada, v3 promovida, rollback para v1, tudo na timeline de auditoria | — |
| Precisão/custo/latência de modelo real | TODO: medir | provider real, orçamento aprovado e conjunto de avaliação adequado |
| Decisão A/B com tráfego real | TODO: medir | consentimento, volume suficiente e regra de paragem pré-definida |

Não se deve substituir os `TODO: medir` por resultados da simulação. Antes de produção são
necessários fornecedor de identidade, política de retenção, revisão de segurança independente,
deploy reproduzível e validação de gates com dados adequados.
