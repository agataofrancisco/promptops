# CI de prompts

Os ficheiros `prompts/*.yaml` podem ser revistos como código. Cada ficheiro declara o nome e a
tarefa, o template, as variáveis tipadas, o modelo e as settings. A mesma tarefa e o mesmo dataset
são usados para avaliar baseline e candidata; diferenças de settings que tornariam a comparação
injusta são recusadas.

## O que acontece num pull request

O workflow `.github/workflows/promptops.yml` corre Ruff, a suite de verificações do projeto e o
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
