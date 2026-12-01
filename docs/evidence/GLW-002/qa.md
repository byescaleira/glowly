# QA do GLW-002 (laboratório do modelo)

Roteiro da definição de pronto do [canvas](../../../spdd/prompt/GLW-002-202612020005-[Feat]-lab-pipeline-and-e9.md), executado em 2026-12-02 num Mac com Apple Silicon, Python 3.12.13 e uv 0.12.3, na branch `feature/model-lab`. Os casos com o `agy` usaram o `agy` falso dos testes (`tests/fixtures/fake_agy.py`) e um conjunto de avaliação sintético, sem pessoa; os caminhos temporários aparecem como `<tmp>`. Nenhuma foto de pessoa foi usada.

| # | Roteiro | Resultado | Evidência |
| --- | --- | --- | --- |
| 1 | `glowly --version` e `glowly data validate` | passou | `glowly 0.2.0`; `32 looks valid, data 0.2.0`, código 0 |
| 2 | Prompts validados, campo desconhecido, nome da lista | passou | `tests/prompts/test_compose.py`: `unknown field 'extra'`, `preservation.yaml is missing`, `possible artist name in keep.0` sem o nome |
| 3 | `glowly data schema --check` com os quatro esquemas | passou | `data/schema is up to date`, código 0; com `agy-task.schema.json` alterado, `data/schema/agy-task.schema.json out of date`, código 1 (`tests/test_cli.py`) |
| 4 | Ordem das camadas, posições, JSON, vocabulário numérico | passou | `tests/prompts/test_compose.py`; o `task.txt` de uma tarefa real do dry run traz L1, L3, L4 com o `prompt_style` do `umbrella` e L6, entre `<instructions>` e `</instructions>`, com o pedido de proporção e de `out.png` |
| 5 | Frase proibida no texto do look | passou | `forbidden phrase 'change the hair'` (`test_forbidden_phrase_in_the_look_text_is_refused`) |
| 6 | Conjunto de avaliação: válido, pasta fora do padrão, consentimento, foto duplicada | passou | `tests/lab/test_evalset.py`; na CLI, um `labels.yaml` com `consent: not_applicable` e `people: 1` dá `people > 0 needs consent: written`, código 1 |
| 7 | Cópia de envio girada, reduzida e sem metadados | passou em JPEG | JPEG 400 × 300 com orientação 6, perfil sRGB e EXIF sai como `photo.jpg` de 150 × 200, sem ICC e sem EXIF (`tests/vision/test_image.py`) |
| 7a | Cópia de envio de HEIC com perfil Display P3 | não executável aqui | não há HEIC sem pessoa nesta máquina; a leitura pelo `pi-heif` e a conversão de perfil rodam na rodada do E9, com as suas fotos |
| 8 | Imagem acima de 100 megapixels | passou | `image is larger than 100 megapixels` (teste com o limite reduzido) |
| 9 | Preflight sem `agy`, sem conjunto e sem modelo (estado real desta máquina) | passou | três linhas com problema: `agy not found; install the Antigravity CLI from https://antigravity.google/docs/getting-started and sign in by running agy`, `0 valid photos` com `evaluation folder is missing`, `face model missing; run glowly lab setup`; cota `0 of 20`; código 1; nenhuma chamada a `agy -p` |
| 10 | Preflight com o `agy` deslogado | passou | `agy is not signed in; run agy and sign in with your account`, código 1 (`tests/test_lab_cli.py`) |
| 11 | Provedor: argumentos, pasta isolada, estados | passou | `tests/providers/test_antigravity_cli.py`: `-p`, `--output-format stream-json`, `--mode accept-edits`, `--sandbox`, `--print-timeout`; nunca `--dangerously-skip-permissions`, `--add-dir` nem `--model`; pasta começa só com `photo.jpg` e some no fim; `quota_exhausted`, `safety_blocked`, `no_output`, `timeout` com o processo encerrado, `run_command` em `foreign_tools`, `notes.txt` em `unexpected_files`, relato cortado em 4 MiB |
| 12 | Alinhamento com deslocamento, escala, rotação e outra grade | passou | 8 px, 1,01 e 0,5° recuperados dentro de 0,2 px, 0,002 e 0,05°; imagens sem relação reprovam o enquadramento (`tests/vision/test_align.py`) |
| 13 | CIEDE2000 nos pares de referência | passou | 2,0425, 2,8615, 3,4412, 2,3669 e 27,1492 com erro de até 0,0001 |
| 14 | SSIM de gradiente | passou | outra grade ≥ 0,95; sem relação < 0,5 |
| 15 | Rostos: iguais, 1% de deslocamento, nenhum rosto | passou | `tests/vision/test_faces.py` |
| 15a | Detecção de rosto real com o MediaPipe | não executável aqui | precisa do modelo (`glowly lab setup`, com o seu ok) e de fotos com pessoa; roda na rodada do E9 |
| 16 | `glowly lab setup` | passou | mostra a URL e `3.8 MB`, pergunta `Download it? [y/N]` e, com `n`, diz `cancelled` sem baixar; hash errado dá `face model checksum mismatch` e apaga o arquivo (`tests/lab/test_setup.py`) |
| 17 | Livro de cota e teto | passou | `this run needs 6 agy tasks; 1 left today (limit 20)`, código 1, sem chamada (`tests/test_lab_cli.py`); virada do dia zera (`tests/lab/test_quota.py`) |
| 18 | `glowly lab list` | passou | `e9 ready`; `e2`, `e3`, `e5` e `e8` com `after e9`; `e4` com `requires style plates (F3)`; `e7` com `requires the transfer (F3)` |
| 19 | `glowly lab run e9 --dry-run` | passou | 6 tarefas (3 fotos sintéticas × `umbrella` e `neon`); cada pasta tem `send.jpg`, `task.txt` e `metrics.json`; `planned 6 tasks in <tmp>/runs/e9-…; nothing was sent`, código 0, cota intocada |
| 20 | Rodada com o `agy` falso: `serves`, `fails` com deslocamento, `inconclusive` com cota | passou | `tests/lab/test_runner.py` e `tests/test_lab_cli.py`: `e9: serves`, tabela de critérios com `editable … 0% (0/6) fail` no deslocamento, `Stopped: quota exhausted` |
| 21 | Pergunta antes de gastar | passou | `Run 6 agy tasks on your plan quota? [y/N]` com `n` dá `cancelled`, código 0, sem chamada |
| 22 | Portão do E9 e uso errado | passou | `e2 runs after e9 serves; run glowly lab run e9 first` (1); `e4 requires style plates (F3); it cannot run yet` (1); `unknown experiment 'e42'` (2); `unknown photo '99-closeup-beach'` (2); `agy not found …` antes de gastar (1) |
| 23 | Resultados sem caminho nem imagem | passou | `e9.md` e `e9.csv` sem caminho do computador (`test_a_good_route_serves`); `scripts/verify.sh --quick` com um `.png` rastreado em `lab/` falha com `images are not allowed under lab/` |
| 24 | `glowly lab compare` | passou | duas imagens sintéticas: `frame ok`, `translation 0.49%`, `color 6.84`, `structure 0.908`, `faces not measured` (sem modelo), código 0; caminho inexistente: `… does not exist`, código 2 |
| 25 | `scripts/verify.sh --quick` e `--full` | passou | os dois passam; ruff e pyright estrito sem avisos; 174 testes, com sockets recusados |
| 26 | Rodada real do E9 e ADR 0009 | não executável aqui | espera o `agy` instalado e logado e pelo menos 6 fotos em `~/Pictures/Glowly Eval/` |

## Safeguards medidos

| Safeguard | Resultado |
| --- | --- |
| Trabalho local por tarefa abaixo de 5 s com 2048 px | 2,12 s para alinhar e medir 2048 × 1536 (sem rostos) |
| `glowly data validate` abaixo de 2 s | 1,16 s |
| Preflight até 45 s | 1 s sem `agy`; cada chamada ao `agy` tem 20 s no máximo |
| Rede só no `glowly lab setup` | testes com sockets recusados passam; o único `urlopen` está em `lab/setup.py` |
| Nenhuma imagem em `lab/` | o passo `lab` do `verify.sh` recusa |
