# 04 · Atribuição A/B por hash

## O problema

Numa experiência online, cada utilizador tem de ver sempre a mesma variante durante toda a
experiência. Se o utilizador A vê o prompt novo numa visita e o antigo na seguinte, a métrica
mistura as duas coisas e o resultado não significa nada. Ao mesmo tempo, a atribuição tem de ser
barata (milhares de pedidos por minuto) e tem de distribuir o tráfego nas percentagens pedidas.

Há duas exigências que se contradizem: ser **determinística** (o mesmo utilizador dá sempre a
mesma resposta) e poder **mudar a percentagem** a meio da experiência sem reembaralhar quem já
estava dentro.

## O que entra e o que sai (saída real da simulação)

Entrada: 10 000 utilizadores sintéticos, percentagem do tratamento de 10 %, seed 7. Saída da
simulação (`promptops simulate-ab --users 10000 --treatment-percent 10`, dados sintéticos):

```text
variante  papel        exposições
0         controlo      8954
1         tratamento    1046      -> 10,46 % (alvo 10 %)
```

O desvio de 0,46 pontos está dentro da tolerância de 3 erros-padrão
(`sqrt(0,10 x 0,90 / 10000) = 0,003`, logo ±0,9 pontos). A verificação automática está em
`tests/test_assignment.py::test_ten_thousand_users_split_ten_ninety_within_tolerance`.

## Como funciona por dentro

```python
# src/promptops/experiments/assignment.py
def bucket_for(experiment_id: int, user_id: str) -> int:
    digest = hashlib.sha256(f"{experiment_id}:{user_id}".encode()).hexdigest()
    return int(digest[:8], 16) % BUCKETS  # BUCKETS = 10 000


def variant_index(bucket: int, basis_points: list[int]) -> int:
    cumulative = 0
    for index, share in enumerate(basis_points):  # limites cumulativos
        cumulative += share
        if bucket < cumulative:
            return index
```

- O `experiment_id` entra no hash: o mesmo utilizador é baralhado de forma independente em
  experiências diferentes (sem correlação entre experiências).
- As percentagens são pontos base (`basis_points`, soma 10 000), para que 10 % seja exato.
- A primeira atribuição é **persistida** (`src/promptops/experiments/service.py`, método
  `assign`, tabela `assignments` com `UNIQUE(experiment_id, user_id)`). Nas chamadas seguintes o
  registo existente tem prioridade sobre o hash.
- Duas requisições simultâneas do mesmo utilizador: a segunda tenta inserir e recebe
  `IntegrityError`; relê a linha da primeira e devolve a mesma variante.
- Com a experiência parada (`status = stopped`), a atribuição devolve o controlo e **não grava
  nada** (`test_stopped_experiment_serves_only_control_and_persists_nothing`).

## Porquê esta escolha

- **Hash em vez de sorteio aleatório**: o sorteio ao vivo daria variantes diferentes em pedidos
  repetidos, a menos que se guardasse o resultado. O hash dá a decisão de graça e é reproduzível:
  qualquer pessoa com o id e o utilizador recalcula a variante.
- **Persistência para estabilidade**: o hash decide *utilizadores novos*. Se as percentagens mudarem,
  quem já foi exposto mantém a variante. Isto evita contaminar a métrica, porque um utilizador não
  pode ver as duas versões na mesma experiência.
- **SHA-256 e não `hash()` do Python**: o `hash()` da linguagem tem seed aleatória por processo;
  dois servidores atribuiriam o mesmo utilizador a variantes diferentes.

## Trade-off com o rebalanceamento

Persistir a primeira atribuição tem um custo: se a percentagem mudar de 10 % para 50 %, os
utilizadores já atribuídos ao controlo **continuam** no controlo; só os novos seguem a nova
divisão. A distribuição final não é a percentagem pedida. Esta é a escolha certa para A/B (a
consistência vale mais do que a proporção exata), mas tem de ser comunicada a quem lê o
resultado. Em produção, a alternativa seria um rebalanceamento explícito com auditoria; fica como
evolução.

## Alternativas

- **Cookie ou sessão no cliente**: depende do cliente e falha em dispositivos diferentes.
- **Sorteio por pedido sem persistência**: viola o requisito de estabilidade.
- **Feature flags de terceiros (LaunchDarkly, Unleash)**: excelentes, mas o objetivo aqui é
  mostrar o mecanismo; a integração pode ser feita substituindo `assign`.
- **Bandits (Thompson sampling)**: adaptam o tráfego durante a experiência e reduzem o custo de
  experimentar, mas tornam a inferência clássica inválida. Ficam como evolução (ver `05`).

## Como falha (testes)

- `test_bucket_is_stable_and_in_range`, `test_same_user_gets_the_same_variant_every_time`.
- `test_changing_the_split_does_not_move_an_already_assigned_user`: a persistência vence a
  mudança de percentagem.
- `test_stopped_experiment_serves_only_control_and_persists_nothing`.
- `test_split_must_sum_to_ten_thousand_points`: percentagens que não somam 10 000 são recusadas.
- `test_other_tenant_cannot_assign_or_read_results`: 404 para outro tenant.

## Perguntas de entrevista

1. **Porque é que o `experiment_id` entra no hash?** Para que a mesma população não fique sempre
   no mesmo grupo em todas as experiências; sem isso, há correlação entre experiências.
2. **Porque é que não usar `hash()` do Python?** Porque é aleatorizado por processo
   (`PYTHONHASHSEED`). Uma função criptográfica estável (SHA-256) garante a mesma atribuição em
   qualquer processo ou máquina.
3. **Se o hash já é determinístico, para que serve a tabela de atribuições?** Para a estabilidade
   quando as percentagens mudam, e para auditoria: sabe-se exatamente que variante cada utilizador
   recebeu.
4. **Como se garante que a distribuição 10/90 está certa?** Com um teste estatístico: a proporção
   observada tem de cair a menos de 3 erros-padrão do alvo. Não se exige igualdade exata, porque
   a amostra tem variância.
5. **O que é um rebalanceamento e porque o evitamos?** Mover utilizadores já atribuídos entre
   variantes. Contamina a métrica porque o mesmo utilizador passa a ver variantes diferentes.
