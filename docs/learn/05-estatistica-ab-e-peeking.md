# 05 · Estatística do A/B, poder e "peeking"

## O problema

Um A/B em produção produz números a toda a hora. A tentação é olhar, ver uma diferença de 4 pontos
ao fim de 200 utilizadores e declarar vencedor. Isso é quase sempre um erro: com pouca amostra a
diferença é ruído, e quem espreita várias vezes e para quando "parece bom" aumenta a probabilidade
de um falso positivo muito acima dos 5 % nominais (o problema do *peeking*).

O requisito da especificação é explícito: mostrar intervalos de confiança e `insufficient_sample_size`
em vez de declarar um vencedor quando a amostra ou o método não o suportam.

## O que entra e o que sai (saídas reais da simulação)

Duas simulações com utilizadores **sintéticos** de 10 000, seed 7, taxa de feedback positivo no
controlo de 60 % (`promptops simulate-ab`). Os números são os devolvidos por
`GET /experiments/{id}/results` (mesma função `ExperimentService.results`).

**A. Divisão 10/90, sem efeito injetado** (`--treatment-percent 10`):

```text
controlo     exposições 8954  feedback 3820  positivos 2281  taxa 0,597  IC95 [0,581; 0,613]
tratamento   exposições 1046  feedback  465  positivos  275  taxa 0,591  IC95 [0,546; 0,635]
diferença    -0,006  IC95 [-0,054; +0,041]   (Newcombe)
decisão      winner_version = null   insufficient_sample_size = true
razão        tratamento com 465 < 1471 observações
```

**B. Divisão 50/50, efeito sintético de +5 pontos injetado** (`--treatment-percent 50 --effect 0.05`):

```text
controlo     exposições 4961  feedback 2123  positivos 1250  taxa 0,589  IC95 [0,568; 0,610]
tratamento   exposições 5039  feedback 2162  positivos 1414  taxa 0,654  IC95 [0,634; 0,674]
diferença    +0,065  IC95 [+0,036; +0,094]   (Newcombe)
decisão      winner_version = 2   insufficient_sample_size = false   (mínimo 1471 por braço)
```

O efeito verdadeiro injetado é +0,05 e a estimativa é +0,065, dentro do intervalo. Isto é ruído
de amostragem, não uma falha. Na simulação A, o tratamento tem 465 observações de feedback (são precisas 1 471) e o sistema
não declara vencedor. O ponto estimado (−0,6 pontos) nem sugere um efeito, e o IC inclui zero.

## Como funciona por dentro

- Taxa binária (feedback positivo): `src/promptops/stats/proportions.py`.
  - `wilson()` (score de Wilson): intervalo para uma proporção. Não usa a aproximação normal de
    Wald, que falha com `n` pequeno ou taxas perto de 0 ou 1 (dá intervalos com cobertura abaixo do
    nominal). Com 0 sucessos devolve exatamente `[0, ...]`.
  - `newcombe_difference()`: diferença de proporções, combinando os dois intervalos de Wilson
    (método 10 de Newcombe, 1998). Não assume normalidade da diferença.
- Métricas contínuas (latência, custo): `src/promptops/stats/continuous.py`, bootstrap percentílico
  com 2 000 reamostragens e seed fixa (reprodutível).
- Poder e tamanho mínimo: `src/promptops/stats/decision.py::required_n_per_arm`. Fórmula para
  duas proporções com α = 0,05 bilateral e potência 0,80:
  `n = ((z_α·√(2·p̄·q̄) + z_β·√(p1·q1 + p2·q2)) / Δ)²`. Para `p1 = 0,60` e `Δ = 0,05` dá **1 471** por
  braço. `mde_for_n` faz a inversa e serve para dizer ao leitor qual o efeito detetável com a amostra
  atual.
- Decisão: `decide()` declara vencedor só se (i) ambos os braços têm `n ≥ min_n` e (ii) o IC de
  Newcombe da diferença **não** contém zero. Se (i) falha, `insufficient_sample_size = true`. Se (i)
  passa mas (ii) falha, não há vencedor e a razão é "o IC inclui zero".
- Só o feedback consentido entra nas taxas (`feedback_status = recorded`). Os utilizadores sem
  consentimento contam como exposições técnicas (latência, custo, erro), não como resultados.

## Porquê esta escolha

- **Intervalos em vez de p-valores soltos**: o intervalo mostra a magnitude e a incerteza. Um
  p = 0,04 com IC [0,001; 0,08] e um p = 0,04 com IC [0,30; 0,50] dizem coisas muito diferentes.
- **Mínimo de amostra calculado a priori**: a regra "espera até `n ≥ 1 471`" é fixada antes de ver
  os dados. Não há liberdade para parar quando o resultado agrada.
- **Recusar em vez de adivinhar**: a especificação pede honestidade. Um sistema que declara vencedor
  com 40 observações é pior do que um que não declara nada.

## Peeking: o que o sistema faz e o que não faz

O sistema **não** impede quem lê a API de espreitar. Mostra um aviso no próprio JSON
(`warning`: "Espreitar os resultados antes do mínimo invalida o IC"). A correção formal para
espreitar repetidamente é a **sequencial** (fronteiras de O'Brien-Fleming, alfa gasto, ou testes
always-valid), que fica fora desta fase. Até lá, a regra prática é: decidir o tamanho com
`required_n_per_arm`, não parar antes, e tratar qualquer resultado antecipado como exploratório.

## Alternativas

- **Teste t / Welch sobre as taxas**: aproximação normal; com taxas e amostras pequenas é pior do
  que Wilson/Newcombe.
- **Teste exato de Fisher**: excelente para tabelas pequenas, mas não dá o intervalo da diferença,
  que é o que se quer mostrar.
- **Bayesiano (Beta-Binomial)**: intervalos de credibilidade e probabilidade de ser melhor. Útil,
  mas introduz um prior que tem de ser justificado e explicado; deixado como evolução.
- **Bandits adaptativos (Thompson, UCB)**: reduzem o custo de experimentar ao alocar mais tráfego
  ao vencedor provisório. Tornam a inferência clássica inválida sem correções próprias. Citado
  como evolução, não implementado.

## Como falha (testes)

- `tests/test_stats.py::test_wilson_matches_known_value_for_50_of_100`: 50/100 → [0,4038; 0,5962].
- `test_wilson_stays_inside_unit_interval_at_the_extremes`: 0/10 e 10/10 não saem de [0, 1].
- `test_required_sample_for_mde_five_points_on_sixty_percent_baseline`: 1 471 e inversa aproximada.
- `test_decision_with_tiny_sample_reports_insufficient_and_no_winner`: 40 observações → sem vencedor.
- `test_decision_without_effect_stays_inconclusive`: IC com zero → sem vencedor.
- `test_known_effect_is_detected_from_synthetic_bernoulli_data`: efeito de 5 pontos com 4 000 por
  braço é detetado.
- `test_small_known_effect_is_not_declared_with_small_sample`: efeito real com 60 por braço não é
  declarado.
- `tests/test_online_api.py::test_feedback_requires_consent_and_results_are_honest`.

## Perguntas de entrevista

1. **O que significa um IC de 95 %?** O procedimento, repetido muitas vezes com amostras novas,
   produz intervalos que contêm o valor verdadeiro em 95 % dos casos. Não significa que há 95 % de
   probabilidade de o valor estar naquele intervalo específico.
2. **Porque é que Wilson é melhor do que Wald?** Wald colapsa para largura zero quando `p = 0` ou
   `p = 1` e tem cobertura real abaixo do nominal com `n` pequeno. Wilson mantém cobertura razoável.
3. **Porque é que Newcombe e não "Wald da diferença"?** Porque combina os dois intervalos de Wilson
   e herda as suas propriedades. A variância da diferença de Wald usa `p` estimado e falha nos
   extremos.
4. **O que é o MDE e porque é que o calculas antes?** É a menor diferença que o teste consegue
   detetar com a potência desejada. Calculá-lo antes fixa o tamanho de amostra e impede a decisão
   baseada em espreitar.
5. **Se o teste dá p < 0,05 ao fim de 300 utilizadores e eu paro, o que está errado?** O nível de
   significância nominal só vale para um único olhar com amostra fixada. Olhar repetidamente e parar
   quando passa infla o erro tipo I. A correção é um desenho sequencial.
6. **Porque é que `insufficient_sample_size` é melhor do que devolver o vencedor com aviso?**
   Porque avisos são ignorados em painéis. O campo estruturado obriga o consumidor a tratar o caso.
7. **Porque é que a taxa só usa feedback consentido?** Porque o consentimento é uma condição legal
   para recolher o feedback. A consequência estatística é um viés de seleção: quem consente pode
   ser diferente. Isto tem de ser declarado no relatório, não escondido.
