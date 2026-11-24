# Decisões de arquitectura

As decisões resumem o estado actual do código e do OpenSpec. Quando há uma limitação, ela fica
identificada em vez de ser apresentada como capacidade de produção.

## D1 — Versões imutáveis, aliases mutáveis

Uma versão guarda template, variáveis, modelo, settings e hash de conteúdo. Não se altera uma versão
existente; cria-se outra. `staging` pode mover-se directamente, enquanto `production` requer gates.
Aliases usam `lock_version` para recusar actualizações concorrentes obsoletas.

## D2 — Render e validação únicos

Jinja2 corre num ambiente sandboxed e com variáveis declaradas. O mesmo caminho de validação e
render é partilhado entre experiência offline e serviço de exposição. A inspecção de PII ocorre
quando se cria uma versão; override exige motivo auditado.

## D3 — RegressionGuard como biblioteca

PromptOps constrói `RunRecord` com as saídas dos seus providers e delega comparação emparelhada,
gates e avaliadores à versão de RegressionGuard fixada por commit em `pyproject.toml`. As políticas
específicas de suporte ficam em YAML e avaliadores do domínio.

## D4 — Comparação congelada

Uma experiência offline exige um dataset congelado e compara todas as versões sobre os mesmos
casos. Modelo ou settings diferentes são recusados por omissão; permitir a diferença fica explícito
na configuração da experiência. A promoção não permite comparação injusta.

## D5 — Bloqueio crítico e rollback auditado

Gate crítico falhado bloqueia promoção e deixa `production` intacto. Rollback move um alias para uma
versão conhecida, exige lock esperado e regista auditoria; não repete a avaliação no caminho de
recuperação.

## D6 — Atribuição persistida

SHA-256 escolhe o bucket para utilizadores novos. A atribuição da primeira exposição fica guardada
para que alterações futuras à percentagem não mudem o braço de utilizadores já atribuídos.
Exposições têm chave de idempotência e feedback requer consentimento.

## D7 — Estatística conservadora

Wilson/Newcombe cobre taxas binárias e bootstrap cobre médias contínuas. A decisão exige amostra
mínima calculada a priori para o MDE e intervalo de confiança que exclua zero. Não se declara
vencedor com pouca amostra.

## D8 — Dados e provider sintéticos

A tarefa incluída é suporte fictício com dataset sintético e provider determinístico. Custos,
latências e resultados desse provider demonstram o pipeline; não estimam o desempenho de um LLM
real.

## D9 — Autenticação demo falha fechado

`DEMO_MODE` tem de ser activado explicitamente e ambos os tokens Bearer têm de ser configurados e
diferentes. Cada token corresponde a um principal fixo no tenant demo. Com demo desligada, a API
responde 503; antes de produção falta integrar identidade apropriada.

## D10 — Sem Langfuse obrigatório

Não há integração activa com Langfuse. Uma integração futura é observabilidade opcional e deve
evitar valores de variáveis com PII. Traces não substituem datasets golden, gates offline ou revisão
dos dados.
