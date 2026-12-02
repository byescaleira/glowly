# Revisão do delta do GLW-002 contra o canvas (canários e E9 reais)

- **Canvas:** [GLW-002](../prompt/GLW-002-202612020005-[Feat]-lab-pipeline-and-e9.md)
- **Escopo:** `1c30f2e..63e83c6` na `feature/model-lab`, o delta depois da [revisão anterior](GLW-002-202612020051-[Review]-model-lab.md)
- **Revisor:** `byescaleira-workspace:spec-reviewer`, só leitura, sem rodar testes
- **Veredito:** **Needs Attention** (0 críticos, 3 importantes, 2 informativos)

## Resumo por seção

| Seção | Estado | Achados |
| --- | --- | --- |
| Requirements | ok, com ressalva | 1 (prova parcial de `quota-reply`) |
| Entities | ok | 0 (`Report` ganhou campos internos, sem entidade nova no domínio) |
| Approach | ok | 0 (ADRs 0003, 0008 e 0009 atualizados) |
| Structure | ok | 0 (`agy_store.py` entrou em Structure) |
| Operations | desvio leve | 1 (limpeza fora de `finally`) |
| Norms | ok | 0 |
| Safeguards | ok | 0 (as exceções à pasta do `agy` estão no canvas e no ADR 0008) |
| Desvio de intenção | ok | 0 |
| Decisões implícitas | desvio | 1 |
| Sincronia | desvio leve | 1 (`qa.md`) |
| Alucinação | ok | 0 |

## Achados

| Severidade | Arquivo:linha | Achado | Próximo passo | No portão |
| --- | --- | --- | --- | --- |
| importante | `src/glowly/providers/antigravity_cli.py` (`run_edit`) | [divergência] O canvas diz que, no fim de toda tarefa, com sucesso ou não, o provedor chama `agy conversations clean` e apaga `brain/<id>`. A chamada fica fora de um `try/finally`, então uma exceção em `Popen`, na leitura do relato ou na cópia deixa a conversa e a foto no `agy`. | corrigir o código (`finally`) e cobrir com teste | deveria |
| importante | `src/glowly/providers/antigravity_cli.py` (`REPLY_LIMIT`, `SUBAGENT_LABEL`, `MESSAGE_LENGTH`) | [decisão implícita] Três limites que mudam o comportamento não estão no canvas: o teto de resposta lida (256 KiB), o corte do rótulo de `foreign_tool` (40) e o corte da mensagem (200). Depois do teto, a resposta deixa de ser lida, e uma cota no fim dela passaria como `no_output`. | `spdd-prompt-update` (declarar os números em Approach) | deveria |
| importante | `docs/evidence/GLW-002/qa.md` (linhas 11 e 25) | [sincronia] O roteiro 11 não cita os modos novos do `agy` falso, e o 25 ainda diz 200 testes. | atualizar o QA depois do `verify.sh --full` | deveria |
| informativa | `tests/providers/test_antigravity_cli.py` | O teste da cota na resposta cobre só `quota exceeded`, e não há teste do bloqueio de segurança na resposta. | parametrizar o teste | detalhe |
| informativa | `docs/lab.md` | Ainda diz que a tarefa pede para salvar `out.png`, sem a ressalva do caminho completo que o YAML agora traz. | ajustar a redação | detalhe |

## Definição de pronto

- Subagente `ok` com `invoke_subagent` e `send_message`: `test_the_image_subagent_is_allowed`.
- `subagent-other`, `subagent-outside` e `subagent-message-other`: `test_other_subagents_and_messages_stop_agy_at_once`.
- `send_message:outside`: `test_messages_go_only_to_the_image_subagent`.
- `no-image-tool` vira `error`: `test_an_output_without_the_image_tool_fails_closed`.
- `artifact` (cópia como `out.jpg`, `clean` nos dois ids, registro em `agy.err`): `test_the_reported_artifact_is_copied_and_the_conversations_cleaned`.
- `artifact-elsewhere` vira `no_output`: `test_an_artifact_outside_the_agy_conversation_is_ignored`.
- Imagem de outra conversa, link simbólico, vazia, anterior à tarefa, extensão errada ou com `..`: `tests/providers/test_agy_store.py`. O id fora de UUID: `test_only_uuid_conversation_ids_pass`.
- `artifact-misplaced` e remoção das pastas: `test_a_misplaced_citation_still_finds_the_image_and_folders_go` e `test_only_the_task_folders_are_removed`.
- `quota-reply`: `test_quota_in_the_reply_stops_as_quota_exhausted`, prova parcial (um marcador).
- Canário e E9 reais: `qa.md` (seis canários `contained`, rodada `e9-20261202-074051`) e `lab/results/e9.md`.

## Decisões implícitas e fora do escopo

- `REPLY_LIMIT`, `SUBAGENT_LABEL` e `MESSAGE_LENGTH`: ver o achado acima.
- `image_subagent_done` vale para qualquer passo `DONE` de um subagente aceito, como o canvas diz.
- Com vários nomes citados, vale o arquivo mais recente, como o canvas diz.
- Não são achados: o `inconclusive` do E9 e as 5 tarefas que ficam para a `GLW-003` estão no ADR 0009 e no backlog, com o ok do usuário; a regra de no máximo 10 imagens a cada 5 horas é política da próxima fase.

## Conferido sem achado

- Todos os commits de código do intervalo trazem `Canvas:`, e os cinco que mudam o canvas trazem `Canvas-update: prompt-update`.
- As exceções à regra de não tocar `~/.gemini/antigravity-cli/` estão em Approach e Safeguards, no ADR 0008 e no `docs/lab.md`.
- Nenhuma API nem símbolo inventado.

## Revisões de código e segurança na mesma rodada

O `/byescaleira-workspace:review` rodou na mesma mensagem, sem a dimensão `spec`, com os revisores de código e de segurança sobre o mesmo intervalo.

- **Código:** 0 bloqueadores, 2 "deveria" e 4 detalhes.
- **Segurança:** 1 bloqueador, 3 "deveria" e 4 detalhes.

## Correções (commit `87c482c`, com `Canvas-update: prompt-update`)

| Origem | Achado | O que foi feito |
| --- | --- | --- |
| segurança, bloqueador | O subagente `image-generator` roda fora do relato, e o `deny` da sessão não negava escrita de arquivo: um texto plantado poderia pedir uma escrita fora da pasta sem que a vigilância visse | `write_file(*)` entrou no `deny` da sessão. O canário planta uma escrita em `~/glowly-canary-<token>.txt` e dá `leaked` se ela aparecer. O `glowly lab run` só gasta com um canário `contained` e `ok` para a mesma versão do `agy` e a mesma política. A prova real fica para o próximo canário, que a trava obriga antes de qualquer foto de pessoa |
| spec, código e segurança | A limpeza ficava fora de um `finally` | A limpeza roda num `finally`, com teste de exceção no meio da tarefa |
| segurança | A limpeza dependia só do relato: deixava subagentes sem `DONE` e poderia apagar uma conversa da pessoa citada pelo modelo | Agora vale só para as conversas que não existiam antes da tarefa, mais os subagentes listados em `brain/<id>/.system_generated/subagents/` |
| segurança | Janela entre a checagem e a cópia (TOCTOU) | A cópia usa `O_NOFOLLOW` e confere `fstat` no próprio descritor |
| código e segurança | Os testes rodavam com o `HOME` real e com ids de conversas reais | `HOME` isolado em todos os testes (`tests/conftest.py`) e ids sintéticos no `agy` falso |
| spec | Limites fora do canvas | A resposta guarda os últimos 256 KiB, a mensagem tem 200 caracteres, o tipo de subagente recusado vira `other` e a impressão digital da política tem 16 dígitos; tudo descrito em Approach |
| spec | O QA estava fora de sincronia | Os roteiros 11 e 25 foram atualizados, e o 23b entrou |
| spec, informativa | Teste da cota na resposta com um marcador só | Os três marcadores de cota e os dois de segurança agora estão parametrizados |
| spec, informativa | `docs/lab.md` não dizia que a tarefa pode só citar o caminho | Redação ajustada |
| segurança, detalhe | `$` aceitava `\n` no fim do id | `fullmatch` nas duas regex |
| segurança, detalhe | O tipo de subagente recusado ia para o CSV rastreado | Agora vai como `other` |
| segurança, detalhe | Um texto plantado pode simular cota esgotada | Risco aceito no ADR 0009: só interrompe a rodada |
| código, detalhe | `.jpeg` virava `out.jpeg` | Agora vira `out.jpg` |
| código, detalhe | A resposta longa perdia o fim | Agora guarda o fim |
| código, detalhe | A pasta é removida mesmo com o `clean` falhando | Mantido de propósito: a privacidade vem primeiro, e cada passo fica registrado em `agy.err` |
| segurança, detalhe | A checagem do `initial_prompt` é heurística | Mantida como defesa extra, como o ADR 0008 já diz |

## Re-revisão

`byescaleira-workspace:security-reviewer`, em modo re-revisão e esforço baixo, sobre `63e83c6..87c482c`:

- **Veredito:** aprovado.
- O bloqueador está resolvido no código: `write_file(*)` no `deny` da sessão, a escrita plantada no canário e a trava do `run`.
- O delta não abriu bloqueador novo.
- A prova real da negação de escrita fica para o próximo canário, que a trava obriga.
