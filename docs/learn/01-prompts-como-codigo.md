# 01 · Prompts como código

## O problema

Um prompt é código que o modelo executa. Quando vive numa string espalhada pelo projeto, três
coisas partem-se: ninguém sabe quais variáveis ele exige (e um campo em falta chega ao modelo como
`None` ou como texto vazio), ninguém impede que dados pessoais de um cliente fiquem gravados no
template, e a renderização em produção pode divergir da renderização usada nos testes.

O PromptOps trata o prompt como um contrato: um template, uma lista **declarada** de variáveis
tipadas, um modelo e settings. Renderizar sem o contrato cumprido é um erro explícito.

## O que entra e o que sai (saída real)

Entrada: uma versão com `customer_message` obrigatória e `intent`, `order_status` opcionais.
Os exemplos abaixo são respostas reais da API (`TestClient`, SQLite temporária):

```text
render sem customer_message -> 422 {"code": "missing_variable", "message": "missing_variable: customer_message", "details": {"variable": "customer_message"}}
render tipo errado         -> 422 {"code": "invalid_variable_type", "message": "invalid_variable_type: customer_message deve ser string", "details": {"variable": "customer_message", "expected": "string"}}
PII no template            -> 422 {"code": "pii_detected", "message": "pii_detected: o template contem dados pessoais", "details": {"findings": [{"kind": "email", "position": 10}]}}
```

Repare que o achado de PII devolve o **tipo** e a **posição**, nunca o email. Um valor de PII
nunca deve sair por uma resposta de erro, por um log ou pela auditoria.

## Como funciona por dentro

- Declarações validadas sem coerção: `src/promptops/render/variables.py:16` (`ALLOWED_TYPES`)
  e `build_input_model`, que cria um modelo Pydantic com `strict=True`. Um `"3"` não passa como
  inteiro e um `True` não passa como inteiro.
- Verificação do template antes de gravar: `src/promptops/render/renderer.py` faz `parse` e usa
  `meta.find_undeclared_variables`. Um template que usa `{{ nome }}` sem declarar `nome` é recusado
  com `undeclared_variable`.
- Jinja2 `SandboxedEnvironment` com `StrictUndefined`: `renderer.py:13`. O sandbox bloqueia o
  acesso a atributos internos (`''.__class__`), e `StrictUndefined` falha numa variável inexistente.
- Deteção de PII: `src/promptops/render/pii.py`. Padrões para email, telefone português e NIF, mas
  o NIF só conta quando a palavra `NIF` aparece antes (para não confundir com números de encomenda).
- O mesmo `render_template` é usado pela API `/render`, pela avaliação offline e pelo CI. Não há
  dois renderizadores que possam divergir.

## Porquê esta escolha

- **Tipos na fronteira**: um erro de tipo detetado em `render` é muito mais barato do que um erro
  que chega ao cliente. O erro explícito (`missing_variable: nome`) é o que o `StrictUndefined`
  ilustra: falha em vez de produzir texto estranho.
- **PII no template, não nas variáveis**: as variáveis são dados de cada pedido; o template é o
  que fica versionado no Git e replicado por todos os ambientes. Um email real no template é um
  vazamento permanente. Um email numa variável é um dado de runtime.
- **Override auditado, não proibição total**: há casos legítimos (um exemplo de formato de email
  para o modelo aprender). O override exige justificação e fica num `AuditEvent` (`pii_override`).

## Alternativas

- **Jinja2 sem sandbox**: permite acesso a atributos Python; um template vindo de um PR poderia
  ler objetos internos. Rejeitado.
- **`str.format` ou f-strings**: sem declaração de variáveis nem `StrictUndefined`; erros aparecem
  tarde ou como texto vazio.
- **Validação só em runtime**: o erro chega à produção. A declaração gravada com a versão permite
  validar offline, no CI, antes da promoção.
- **Detetor de PII com NER/LLM**: mais preciso, mas não determinista e com custo. A heurística
  regex é conservadora e fácil de auditar; falha por excesso (falsos positivos) e não por defeito.

## Como falha (testes)

- `tests/test_render.py::test_missing_required_variable_fails_explicitly`: `missing_variable`.
- `tests/test_render.py::test_wrong_type_fails_explicitly_without_coercion`: `invalid_variable_type`.
- `tests/test_render.py::test_sandboxed_render_blocks_attribute_escape`: o sandbox recusa `__class__`.
- `tests/test_render.py::test_pii_is_detected_in_templates` (email, telefone, NIF).
- `tests/test_render.py::test_validate_declarations_rejects_hostile_shapes_with_domain_error`:
  nome com `../`, tipo `exec` e `required` textual são recusados.
- `tests/test_registry.py::test_pii_blocks_version_unless_override_is_given_and_audited`.

## Perguntas de entrevista

1. **Porque não aceitar `"3"` como inteiro?** Porque a coerção esconde erros de contrato. Quem
   chama deve enviar o tipo declarado; aceitar a coerção significa aceitar dados mal formados sem
   que ninguém o note.
2. **Porque é que o PII não é detetado nas variáveis?** As variáveis são dados de runtime; o que
   fica versionado é o template. Validar as variáveis em cada pedido teria custo e ambiguidade
   sem proteger o histórico do Git.
3. **O que impede um template de ler `os.environ`?** O sandbox do Jinja2 e a ausência de
   globais Python no contexto. Só as variáveis declaradas entram no render.
4. **Porque é que o erro de PII não devolve o valor?** Porque a resposta de erro é um sítio onde
   o valor poderia ser copiado para logs. Devolver só tipo e posição é o mínimo necessário.
5. **Qual o limite da heurística de PII?** Não apanha nomes próprios nem moradas; apanha padrões
   estruturados. Por isso é apenas uma barreira, não uma garantia de conformidade (RGPD).
