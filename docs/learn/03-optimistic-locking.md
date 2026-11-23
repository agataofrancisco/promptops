# 03 · Optimistic locking em aliases

## O problema

Duas pessoas (ou dois pipelines) mudam `staging` ao mesmo tempo. Se a aplicação lê o alias, decide
e depois escreve, a segunda escrita apaga silenciosamente a primeira, e ninguém sabe que houve uma
corrida. Pior: uma promoção para `production` pode ser sobreposta por um rollback que estava à
espera de uma decisão antiga.

O requisito da especificação é claro: mudanças concorrentes de alias são **serializadas**, sem
estados intermédios, e a outra recebe `409` e a auditoria regista ambas.

## O que entra e o que sai (valores verificados pelo teste)

Dois pedidos com o mesmo `expected_lock_version = 1`, enviados em paralelo (teste com duas threads
em PostgreSQL real): exatamente um responde `ok`; o outro responde `alias_conflict`. Verificação
direta na base de dados depois do conflito:

```text
resultados (assert em tests/test_postgres.py): ["alias_conflict", "ok"]
SELECT lock_version FROM aliases WHERE name='staging'  ->  2 (assert de tests/test_postgres.py)
```

Repare que o valor final é 2 (um só incremento) e não 3. Se as duas escritas tivessem passado,
o alias teria avançado duas vezes sobre uma leitura só.

## Como funciona por dentro

A mudança de alias é uma única instrução condicional:

```python
# src/promptops/registry/service.py (move_alias)
stmt = (
    update(AliasRow)
    .where(AliasRow.id == alias_row.id, AliasRow.lock_version == expected_lock_version)
    .values(version_id=target.id, lock_version=AliasRow.lock_version + 1, ...)
)
result = self.session.execute(stmt)
if result.rowcount != 1:          # 0 linhas: o lock mudou desde a leitura
    ...                           # regista alias_conflict e responde 409
```

- A verificação e a escrita acontecem **na mesma instrução**, por isso não há janela entre o "ler"
  e o "escrever". Em PostgreSQL, a linha fica bloqueada pela primeira transação; a segunda espera e
  depois reavalia o `WHERE` com a linha já alterada, e não encontra correspondência (0 linhas).
- Em SQLite as escritas são serializadas por ficheiro; o `busy timeout` (30 s em
  `src/promptops/db/session.py`) faz a segunda esperar. O resultado é o mesmo.
- O conflito é auditado numa transação própria (`_record_conflict`, `service.py:383`), porque a
  transação do pedido é revertida. Sem isso, a tentativa perdida desapareceria do histórico.
- Criar um alias novo usa `expected_lock_version = 0` e uma inserção; a restrição `UNIQUE(prompt_id,
  name)` decide quem ganha se dois pedidos criarem o mesmo alias.

## Porquê esta escolha

- **Otimista e não pessimista**: um `SELECT ... FOR UPDATE` segura a linha durante toda a decisão
  (que pode incluir uma avaliação de vários segundos, na promoção). O otimista só compara no momento
  da escrita e é barato.
- **Número de versão do lock, não timestamp**: um timestamp depende de relógios e de precisão; um
  inteiro incrementado é exato e legível na API (`expected_lock_version`).
- **Cliente envia o lock que leu**: a API obriga quem muda o alias a declarar o estado em que se
  baseou. Uma escrita sem leitura prévia fica impossível por construção.

## Alternativas

- **Pessimista (`FOR UPDATE`)**: correto, mas segura a linha durante a promoção inteira (que corre
  a avaliação offline). Rejeitado pelo tempo de bloqueio.
- **Último a escrever ganha**: é o comportamento por omissão de muitas aplicações; apaga trabalho
  sem aviso. Rejeitado pelo requisito explícito.
- **Fila de mudanças**: serializa tudo, com mais componentes. Desnecessário para um volume de
  promoções humanas.
- **`ETag`/`If-Match` HTTP**: é a mesma ideia na camada HTTP. Optámos por campo no corpo porque a
  API é usada por pipelines que não gerem cabeçalhos de cache.

## Como falha (testes)

- `tests/test_registry.py::test_alias_move_requires_current_lock_version`: lock obsoleto → 409.
- `tests/test_registry.py::test_concurrent_alias_moves_on_sqlite_serialize_with_one_winner`:
  duas threads com barreira, SQLite.
- `tests/test_postgres.py::test_concurrent_alias_moves_on_postgres_have_one_winner`: duas
  threads, PostgreSQL real (pgserver), verifica também o valor final do lock.

## Perguntas de entrevista

1. **Porque é que `UPDATE ... WHERE lock = n` é seguro sem transação explícita?** Porque a
   verificação e a escrita são uma só instrução; a base de dados garante a atomicidade da linha.
2. **O que acontece se o rowcount for 1 mas a outra transação fizer commit depois?** Não pode
   acontecer para a mesma linha: a segunda espera pelo bloqueio da primeira. Se a primeira fizer
   commit, a segunda já vê o lock novo.
3. **Porque é que o conflito é gravado numa transação separada?** Porque a transação do pedido é
   revertida; sem isto, a tentativa perdida não ficaria na auditoria, e a especificação exige que
   ambas fiquem registadas.
4. **Quando é que o lock otimista é a escolha errada?** Quando há muita contenção na mesma linha
   (muitos retries) ou quando a decisão precisa de exclusão durante muito tempo. Aqui o volume é
   baixo e o conflito é raro.
5. **Como se testa a concorrência de forma fiável?** Com uma barreira (`threading.Barrier`) para
   alinhar as duas tentativas, e com uma base de dados real. Um teste só com SQLite em memória não
   reproduz o bloqueio de linha do PostgreSQL.
