# Gates de promoção e rollback

Uma versão de prompt é imutável. O que muda é o alias que aponta para ela. O alias `production`
é protegido: a API não permite movê-lo pelo endpoint genérico de aliases. A promoção passa por
uma comparação offline com a versão que já está em produção.

## Fluxo de promoção

1. Um maintainer envia `POST /prompts/{id}/promotions` com a versão candidata, o dataset e o
   `expected_lock_version` atual do alias.
2. A API confirma que prompt e dataset pertencem ao tenant e que ambos usam a mesma tarefa.
3. O serviço carrega as duas versões com as mesmas variáveis, modelo e settings, avalia ambas no
   dataset congelado e chama `RegressionGuard.compare` com `config/gates.yaml`.
4. A execução e o resultado ficam registados como uma avaliação de promoção.
5. Se um gate crítico falhar, a versão não é promovida. A resposta é `422 gate_failed`, contém os
   gates e regressões encontrados, e a auditoria regista `promotion_blocked`.
6. Se os gates críticos passarem, o alias é movido com controlo otimista de concorrência. A
   auditoria regista `promotion_accepted`, o `run_id` e o identificador da avaliação.

Uma avaliação sem produção baseline não pode ser chamada de promoção. Inicialize a demo com uma
versão conhecida em `production` antes de promover uma candidata. Se o alias tiver mudado desde a
leitura do operador, `expected_lock_version` evita que a operação sobrescreva a alteração alheia.

## Interpretar gates

Os gates críticos configurados protegem o schema JSON, os campos estruturados, as citações e a
abstenção em perguntas fora do âmbito. O limiar `new_failures: 0` bloqueia regressões em casos que
passavam no baseline. As métricas de queda da taxa de aprovação, latência p95 e custo por caso são
avisos com tolerância; os números de latência e custo da demonstração são sintéticos.

Um aviso não transforma um gate crítico falhado em sucesso. Leia os casos de regressão e corrija a
versão candidata, criando uma nova versão em vez de editar a existente.

## Rollback

`POST /prompts/{id}/rollback` move um alias para uma versão existente e também exige
`expected_lock_version`. O rollback não executa avaliação nova: é um mecanismo de recuperação
operacional para uma versão anteriormente conhecida. Cada movimento é auditado com alias, versão
anterior, versão de destino e versão do lock. Depois de recuperar o serviço, faça a análise da
causa e use a avaliação normal antes de promover uma correção.

O endpoint exige papel `maintainer`; leitura do histórico de auditoria exige `viewer`. A proteção
de tenant é aplicada ao resolver o prompt antes de mover o alias.
