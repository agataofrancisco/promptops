# Revisão de segurança independente

**Estado:** revisão estática concluída; achados e limites documentados.  
**Escopo:** `HEAD` `9803f2d` e árvore de trabalho em 2026-11-24, incluindo o workflow de PR ainda não commitado.  
**Método:** leitura de autenticação, filtros de tenant, aliases, deteção de PII, fluxo de promoção e workflow CI. Não foram executados testes nem workflows.

## Achados

| ID | Severidade | Estado | Evidência e impacto |
|---|---|---|---|
| IR-1 | Alta | Aberto | `.github/workflows/promptops.yml:46` termina o `git archive` da base com `|| true`. Se a exportação falhar, `src/promptops/ci.py` recebe a base vazia; `_check_file` classifica os prompts da branch como novos e só valida o formato, sem comparar os casos/gates de regressão. Remover a supressão e tratar explicitamente apenas a ausência legítima do diretório `prompts` na base. |
| IR-2 | Média | Aberto | `src/promptops/render/pii.py` usa padrões heurísticos para email, telefone e NIF. `RegistryService.create_version` bloqueia padrões detetados salvo override com motivo, mas não deteta todos os dados pessoais. Se um valor não detetado ou autorizado chegar a uma avaliação com output regressivo, `ci.py:135-136,197-198` inclui outputs no relatório/summary. Usar apenas dados sintéticos no CI e evitar publicar conteúdo de outputs em summaries. |
| IR-3 | Média | Documentado | `src/promptops/auth.py:59-61` cria sempre utilizadores demo no tenant `demo`. A autenticação por bearer token separa viewer de maintainer, mas não fornece identidade nem separação entre tenants reais. `DEMO_MODE` e os tokens são configuração explícita; esta implementação deve permanecer em demo até existir autenticação de produção com tenant obtido de identidade confiável. |
| IR-4 | Baixa | Aberto | O workflow usa `actions/checkout@v4` e `actions/setup-python@v5` por tags mutáveis. Não há segredos e `permissions` limita o token a `contents: read`, o que reduz impacto; fixar SHAs verificados melhora a integridade da cadeia de CI. |

## Controlos observados

- As operações de prompt verificam o `tenant_id` do principal; recursos de outro tenant retornam not-found (`RegistryService.get_prompt` e `_own`).
- Os modelos de pedido rejeitam campos extra. Os endpoints de escrita exigem papel maintainer; o papel vem do token configurado, não do corpo do pedido.
- `production` não pode ser movido pelo endpoint comum de alias; a promoção compara gates e regista a avaliação. O rollback é separado, exige alias existente, versão do tenant e lock otimista, e gera auditoria.
- O override de PII é auditado com motivo e tipos detetados. O evento não grava o valor que disparou o detector.
- O workflow declara `contents: read`, não referencia secrets e corre avaliações em mock.

## Parecer

A revisão 4.4 foi concluída e os riscos identificados estão documentados, mas o gate CI não deve ser considerado fiável até IR-1 ser corrigido. A aplicação mantém autenticação de demonstração e a deteção de PII não é uma garantia de anonimização. Esta revisão é estática e não valida comportamento em runtime.
