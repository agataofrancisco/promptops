# Perguntas de entrevista: PromptOps

As respostas referem-se à implementação deste repositório. A app e os valores da demo são
sintéticos; não representam uma medição de um LLM real.

1. **O que significa tratar prompts como código?**
   Versionar templates, variáveis, modelo e settings, rever mudanças e avaliá-las antes de alterar
   o alias usado em produção.

2. **Porque são as versões imutáveis?**
   Para que uma execução antiga continue ligada ao mesmo conteúdo. Uma alteração cria outra
   versão e outro hash, em vez de reescrever a história.

3. **Qual é o papel de um alias?**
   É um ponteiro mutável, como `staging` ou `production`, para uma versão imutável.

4. **Como funciona o lock otimista dos aliases?**
   O cliente envia `expected_lock_version`; a atualização só avança se o valor ainda for o atual.
   Um pedido concorrente obsoleto recebe conflito, em vez de sobrescrever a mudança recente.

5. **Porque `production` é um alias protegido?**
   O serviço genérico bloqueia a sua alteração. A rota de promoção compara a candidata com a
   versão atual e aplica os gates antes de mover o alias.

6. **O que é um dataset golden?**
   Um conjunto versionado de entradas, rótulos esperados, categorias, severidade e avaliadores que
   serve de referência para comparar versões.

7. **Como a experiência offline evita comparação injusta?**
   Reutiliza o mesmo dataset e recusa diferenças de settings por omissão. A exceção tem de ser
   explícita e fica identificada como tal no pedido da experiência.

8. **O que é uma regressão no gate?**
   Um caso que passava no baseline e falha na candidata num avaliador abrangido por um gate.
   `RegressionGuard.compare` agrega essas diferenças e os gates decidem a promoção.

9. **Qual é a diferença entre gate crítico e aviso?**
   Um gate crítico falhado bloqueia promoção e CI. Um aviso sinaliza uma métrica fora da tolerância,
   mas não equivale por si só a uma aprovação de qualidade.

10. **Como a demo avalia o formato estruturado?**
    O alvo sintético produz dados e texto; avaliadores de domínio comparam os campos esperados e
    validam JSON contra o schema definido no caso.

11. **Como são verificadas as citações?**
    O avaliador da tarefa exige citação quando o caso pede e confirma que cada fonte citada
    pertence ao conjunto de fontes conhecidas.

12. **Quando deve o sistema abster-se?**
    Quando a pergunta está fora do âmbito ou não há evidência suficiente. Os exemplos incluem
    essa expectativa para detetar respostas inventadas.

13. **Como os templates são renderizados com segurança?**
    Jinja2 corre num ambiente sandboxed, com variáveis declaradas e tipadas e validação de
    variáveis em falta. O serviço também procura padrões de PII no template.

14. **Como é tratado um achado de PII?**
    A criação da versão falha por omissão. Um override exige motivo e é registado na auditoria;
    os valores detetados não são devolvidos nos detalhes da resposta.

15. **Como funciona a atribuição A/B?**
    O serviço deriva uma variante de um hash estável do identificador da experiência e do
    utilizador e persiste a primeira atribuição para manter a variante mesmo se o tráfego mudar.

16. **Porque persistir a atribuição se existe um hash estável?**
    Alterações de percentagens podem mudar os limites dos buckets. A atribuição guardada preserva
    a variante para utilizadores existentes e o hash escolhe para utilizadores novos.

17. **O que impede exposições duplicadas?**
    Uma chave de idempotência única na persistência. Repetir o pedido com a mesma chave não deve
    contar outra exposição.

18. **Qual é a função do consentimento no feedback?**
    Só feedback consentido contribui para as métricas de resultado do A/B, separando exposições de
    avaliações positivas ou negativas observadas.

19. **O que é o kill switch de uma experiência?**
    A ação que pára a atribuição de novos utilizadores à experiência ativa sem apagar o histórico
    já recolhido.

20. **Como se evita declarar um vencedor com poucos dados?**
    A decisão calcula o tamanho mínimo por braço para o MDE configurado e verifica os intervalos.
    Se a amostra for insuficiente ou o intervalo incluir zero, não declara vencedor.

21. **Que intervalo é usado para uma taxa binária?**
    O código calcula intervalos de proporções e a diferença entre braços com o método Newcombe,
    construído a partir de intervalos Wilson.

22. **Como são avaliadas métricas contínuas?**
    A implementação reamostra cada braço com reposição e usa o intervalo percentílico da diferença
    entre as médias.

23. **O que é peeking numa experiência?**
    Consultar repetidamente os resultados e parar assim que um parece significativo aumenta o risco
    de falso positivo. A documentação recomenda uma regra de paragem definida antes da leitura.

24. **O que faz o check de prompts no pull request?**
    Valida o YAML, cria um registo SQLite temporário, avalia baseline e candidata em mock e aplica
    os mesmos gates. Uma regressão crítica ou configuração inválida falha o check.

25. **O que significa um prompt novo ser reportado como `new`?**
    A definição foi validada, mas não existe uma versão base para comparação. Não significa que a
    qualidade tenha sido aprovada.

26. **O que o mock não demonstra?**
    Não mede qualidade semântica, custo real nem latência de um modelo remoto. Demonstra apenas que
    o contrato, os avaliadores e as regras de gate respondem de forma determinística.

27. **Porque guardar uma avaliação de promoção bloqueada?**
    Para manter evidência do candidato, baseline, dataset, relatório e `run_id`, mesmo quando o
    alias não muda.

28. **O rollback executa os gates novamente?**
    Não. O rollback auditado move um alias para uma versão anterior já conhecida e usa o lock
    otimista. A promoção de uma nova versão continua a exigir avaliação.

29. **Como a API aplica separação por tenant?**
    O principal autenticado fornece o tenant e os serviços consultam os registos nesse âmbito.
    Tokens demo são mapeados para principals fixos; cabeçalhos arbitrários não escolhem tenant.

30. **A demo já está pronta para autenticação de produção?**
    Não. Se `DEMO_MODE` estiver desligado, a API falha fechado. Falta integrar um fornecedor de
    identidade adequado antes de expor o serviço como produção.

31. **Langfuse está integrado?**
    Não. Está documentado como extensão opcional para traces mínimos. Não substitui datasets
    golden, gates offline nem a revisão de PII.
