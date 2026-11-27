# CI de prompts

Os ficheiros `prompts/*.yaml` podem ser revistos como código. Cada ficheiro declara o nome e a
tarefa, o template, as variáveis tipadas, o modelo e as settings. A mesma tarefa e o mesmo dataset
são usados para avaliar baseline e candidata; diferenças de settings que tornariam a comparação
injusta são recusadas.

## O que acontece num pull request

> Nota (2026-11-27): o ficheiro de workflow foi removido do repositório, porque o projecto não usa CI no GitHub. A descrição fica como referência de desenho; o ficheiro continua no histórico do Git. Os mesmos comandos correm localmente.

O workflow `.github/workflows/promptops.yml` (removido) corria Ruff, a suite de verificações do projeto e o
build do painel. Para um pull request, cria duas árvores temporárias com `git archive` a partir do
SHA base e do SHA do PR. `promptops ci-check` percorre os YAML de prompts no head, ignora ficheiros
inalterados e avalia alterações num SQLite temporário:

1. valida a configuração do prompt e a tarefa;
2. cria no registo efémero as versões base e candidata;
3. executa ambas em modo mock sobre o dataset configurado;
4. compara os resultados com os gates de `config/gates.yaml`;
5. falha o job se houver regressão crítica ou ficheiro inválido e publica a tabela de resultados
   no resumo do GitHub Actions.

Um prompt novo não tem baseline para comparar; o check valida a definição e avisa que a avaliação
de regressão não foi feita. Não interprete `new` como aprovação estatística de qualidade.

## Limites do check

O mock sintético serve para verificar o contrato da tarefa, formato estruturado, regras de
citações, comportamento de abstinência e lógica dos gates. Não chama um LLM real, não mede
latência de produção e não prevê o desempenho semântico de um modelo. Custos e latências mostrados
no exemplo exercitam o relatório, mas são valores simulados.

O workflow só pede permissões de leitura do conteúdo. Não fornece tokens de demonstração ou
segredos aos pull requests de forks. Os diretórios `.ci/` e dados de execução são temporários e
ignorados pelo Git; não devem conter credenciais.

## Integração opcional com Langfuse

Não existe integração Langfuse ativa neste repositório. A extensão pode ser feita no limite do
provider usado por `targets.support_app` ou num wrapper de observabilidade em torno da chamada de
produção. Envie apenas identificadores de trace, versão de prompt, modelo, latência, custo e
resultado necessários para diagnóstico. Não envie valores das variáveis que possam conter PII.

Langfuse não deve substituir o dataset golden nem os gates offline: traces de produção ajudam a
encontrar casos para revisão, mas os novos exemplos só devem entrar no dataset depois de removidos
os dados pessoais, rotulados e aprovados. A aplicação atual continua funcional sem Langfuse,
chaves ou rede externa.

## Exemplos reais: PR mau bloqueado e PR bom aprovado

Output real de `python -m promptops.cli ci-check` corrido localmente em 2026-11-27, com o mesmo
`prompts/support_assistant.yaml` como base. Os testes `tests/test_ci_check.py` reproduzem os dois casos.

**PR mau**: remove a linha "Cita sempre a fonte da FAQ com [FAQ:<fonte>] ...". Exit code `1`.

```text
| Gate | Severidade | Valor | Limite | Estado |
|---|---|---|---|---|
| no_new_schema_violations | critical | 0.0 | 0.0 | ok |
| no_new_support_mismatches | critical | 0.0 | 0.0 | ok |
| no_new_citation_failures | critical | 30.0 | 0.0 | FALHOU |
| no_new_abstention_errors | critical | 0.0 | 0.0 | ok |
| pass_rate_drop | warning | 0.375 | 0.02 | FALHOU |
| latency_p95_increase | warning | -0.052174 | 0.25 | ok |
| cost_per_case_increase | warning | -0.224932 | 0.25 | ok |

10 exemplos de regressão; IDs, razões e saídas omitidos.
- avaliador `support_citations`: 10 caso(s)

Taxa de aprovacao: 1.0 -> 0.625 sobre 80 casos.
```

**PR bom**: muda "Es o assistente" para "Es, de forma breve, o assistente". Exit code `0`.

```text
| Gate | Severidade | Valor | Limite | Estado |
|---|---|---|---|---|
| no_new_schema_violations | critical | 0.0 | 0.0 | ok |
| no_new_support_mismatches | critical | 0.0 | 0.0 | ok |
| no_new_citation_failures | critical | 0.0 | 0.0 | ok |
| no_new_abstention_errors | critical | 0.0 | 0.0 | ok |
| pass_rate_drop | warning | 0.0 | 0.02 | ok |
| latency_p95_increase | warning | 0.043478 | 0.25 | ok |
| cost_per_case_increase | warning | 0.050452 | 0.25 | ok |

Taxa de aprovacao: 1.0 -> 1.0 sobre 80 casos.
```

Os números são do provider **mock** (determinista, latência sintética, custo zero): mostram que os
gates bloqueiam uma regressão de citações, não medem um modelo real.
