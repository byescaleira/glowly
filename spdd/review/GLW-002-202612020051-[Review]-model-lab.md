# Revisão do GLW-002: laboratório do modelo

Revisão do diff `1ba87ec..157832f` (`development..feature/model-lab`, 89 arquivos) contra o [canvas](../prompt/GLW-002-202612020005-[Feat]-lab-pipeline-and-e9.md), feita em 2026-12-02 numa rodada só, com três revisores em paralelo:
- de canvas (`spec-reviewer`);
- de código (`code-reviewer`);
- de segurança (`security-reviewer`).

A operação 17 (a rodada real do E9 e o ADR 0009) ainda não rodou: ela depende do `agy` logado e das fotos do usuário.

## Veredito

| Dimensão | Veredito | Bloqueadores | Deveria | Detalhes |
| --- | --- | --- | --- | --- |
| Canvas | **Needs Rework** | 4 críticos | 7 importantes | 1 informativo |
| Código | Reprovado | 1 | 7 | 2 |
| Segurança | Reprovado | 1 | 4 | 6 |

Conferi cada bloqueador no código. Todos continuam valendo, com uma ressalva: os nomes do `stream-json` e as flags vêm da documentação oficial do headless, lida em 2026-12-01 e 2026-12-02. Só que essa pesquisa não está registrada no repositório, e o `agy` real nunca rodou.

## Bloqueadores

| Dimensão | Arquivo:linha | Achado | Próximo passo |
| --- | --- | --- | --- |
| segurança | `src/glowly/providers/antigravity_cli.py:68-80,199-205,29-40` | A combinação perigosa está completa: dado privado (a foto e o que as ferramentas de leitura alcançam), conteúdo não confiável (texto dentro da foto) e um possível canal de saída. Não está provado que as ferramentas de web, navegador e MCP sejam negadas em headless com `accept-edits`. As ferramentas só são conferidas depois que o processo termina, quando um dado já pode ter saído. | `spdd-prompt-update`: lista de permissão; leitura do relato em fluxo, com encerramento na primeira ferramenta fora da lista; ambiente mínimo; bloqueio por configuração, se o `agy` aceitar configuração por pasta; uma tarefa-canário antes do E9 |
| código | `src/glowly/providers/antigravity_cli.py:68-80,147-173`, `tests/fixtures/fake_agy.py` | A forma do `stream-json` e as flags só foram exercitadas contra o `agy` falso. Se a forma real for outra, `tools` fica vazio e os critérios `image-tool-only` e `no-extra-files` passam por vazio. | Registrar a pesquisa do headless em `docs/research/`; falhar fechado, de modo que tarefa sem ferramenta observada ou sem evento `result` não passe; ler `tool_name` também aninhado; confirmar com o canário |
| canvas | `src/glowly/providers/antigravity_cli.py:21-32,158-165` | O canvas pede lista de permissão, e o código usa lista de bloqueio por trecho do nome. | Corrigir o código (junto com o bloqueador de segurança) |
| canvas | `src/glowly/lab/runner.py:178-185` | Um erro fora da leitura de imagem (OpenCV, MediaPipe, cópia de envio, `Popen`) derruba a rodada depois de gastar cota, e o resultado não é gravado. | Corrigir o código: erro por tarefa vira estado `error`, e o resultado parcial é gravado num `finally` |
| canvas | Entities, Approach e Structure | O canvas não descreve vários campos e opções que o código já tem: `min_completed_share`, `style_images`, `total_tokens`, `correlation`, `frame_ok`, `RunRecord`, `EditPrompt.look`, `run_edit(..., keep)`, `--timeout`, `--daily-limit`. Faltam no Structure os helpers de teste, `typings/pi_heif`, `models/look.py`, `catalog/issues.py` e os ignores do ruff. | `spdd-prompt-update` (comportamento) e sincronia de estrutura no mesmo canvas |
| canvas | `docs/evidence/GLW-002/qa.md` (7a), `tests/vision/test_image.py` | A cópia de envio de HEIC com perfil Display P3 está sem prova, e o teste não confere q95. | Teste com perfil Display P3 real (o do sistema) e conferência de q95; HEIC no QA da rodada do E9 |

## Deveria

| Dimensão | Arquivo:linha | Achado | Próximo passo |
| --- | --- | --- | --- |
| canvas | `src/glowly/cli.py` (`_ready_to_spend`) | O `run` não confere o login do `agy`. Deslogado, ele gasta o livro de cota com 12 erros. | Corrigir: `agy_status` antes de gastar; sem login, parar a rodada no primeiro erro de autenticação |
| canvas, segurança | `antigravity_cli.py` (`_communicate`) | O relato é guardado inteiro na memória e cortado depois. O que vier depois de 4 MiB não é analisado. | Ler em fluxo; relato cortado ou sem `result` vira erro |
| canvas | `prompts/compose.py` | No formato JSON, a ordem das chaves segue a posição, e `roles` e `reminder` entram como chaves; o canvas diz ordem fixa. | `spdd-prompt-update`: a ordem segue a posição, que é o que o E2 mede |
| canvas | `tests/test_lab_cli.py`, `tests/lab/test_runner.py` | Os testes usam 3 fotos e 6 tarefas, e o canvas cita 6 fotos e 12 tarefas. | Testes com 6 fotos e 12 tarefas |
| canvas | `lab/results.py` | O Markdown usa 1 casa nos segundos e 3 no erro de landmarks, e o CSV não traz a versão, a rodada nem a data. | Canvas com as casas certas; colunas `run_id`, `date`, `glowly` e `data` no CSV |
| canvas | `prompts/compose.py`, `pyproject.toml` | `prompts` também depende de `catalog`, e há ignores do ruff (`PLC0415` em `vision/faces.py`, `PLR0913` e `PLR0917` em `cli.py`). | Sincronizar o Structure e as Norms, com o motivo de cada ignore |
| código | `cli.py`, `lab/results.py` | Uma rodada com `--photos`, ou parada no meio, sobrescreve `lab/results/e9.md` e pode abrir ou fechar o portão do E2. | Rodada parcial ou com subconjunto grava em `<id>.partial.md` e `.csv` e não mexe no veredito do portão |
| código | `antigravity_cli.py:204-205` | `killpg` levanta `ProcessLookupError`, e o segundo `communicate` fica sem prazo. | Capturar o erro, dar prazo e encerrar o grupo também numa saída normal |
| código, segurança | `antigravity_cli.py:138-144,232-242` | `_outside` ignora `../` e `file://` e quebra com byte nulo; `out.png` como link simbólico é seguido. | Resolver relativo à pasta, tratar `file://`, capturar `ValueError` e recusar link simbólico |
| código | `lab/quota.py:56-63` | Duas rodadas ao mesmo tempo perdem contagem. | Trava com `fcntl.flock` |
| código | `lab/experiments.py` | Nomes de variante, looks e critérios repetidos não são recusados. | Validador de unicidade; a avaliação por variante fica para a `GLW-003` |
| código | `tests/lab` | Falta teste para a exclusão de `safety_blocked`, para `min_completed_share` e para a regra do valor ausente. | Testes com registros montados à mão |
| segurança | `antigravity_cli.py:217` | O `agy` herda todo o ambiente da pessoa. | Ambiente mínimo |

## Detalhes

- **`vision/image.py`:** `Image.open` sem `close`, e TIFF de 16 bits convertido sem escala. Corrigir com `with` e com a escala do modo `I;16`.
- **`vision/image.py`:** a saída do `agy` aceita até 100 MP. Corrigir com um teto de 40 MP para a saída.
- **`lab/setup.py`:** a URL do modelo aponta para `main`. Corrigir fixando a revisão.
- **`pyproject.toml`:** o OpenCV é importado direto e só chega pelo MediaPipe, e as dependências não têm teto de versão maior. Corrigir declarando o OpenCV e os tetos.
- **`scripts/verify.sh`:** a guarda de imagens não pega `avif`, `jxl` nem `dng`. Corrigir acrescentando as extensões.
- **`cli.py`:** `root = data_dir.parent` quebra com a pasta de dados fora do repositório, e o `compare` reduz as duas imagens separadamente. Por enquanto só documentar.
- **Encerramento (informativo):** a espera é de `timeout + 15 s`, e um filho órfão sobrevive a uma saída normal. Entra junto do `killpg` sempre.

## Checagem por seção do canvas

| Seção | Estado |
| --- | --- |
| Requirements | desvio: números literais e HEIC sem prova |
| Entities | desvio: campos fora do diagrama |
| Approach | desvio: lista de ferramentas, ordem do JSON, relato em fluxo, login no `run` |
| Structure | desvio: arquivos e dependências fora da lista |
| Operations | ok, salvo a operação 17, que já se sabia pendente |
| Norms | desvio leve: casas decimais e ignores do ruff |
| Safeguards | desvio: a combinação perigosa e o relato em fluxo |

## Desvio de intenção

- **Acréscimo:** `lab run --timeout`, `preflight --daily-limit`, `Variant.style_images` com a camada L2, `agy.err`, e as colunas `tools`, `model` e `total_tokens` no CSV.
- **Omissão:** login não conferido no `run`, relato lido em fluxo e erro por tarefa.
- **Divergência:** lista de ferramentas, ordem do JSON, casas decimais e assinatura de `run_edit`.

## Decisões implícitas da IA

- **Alinhamento:**
  - o alinhamento só converge com correlação de pelo menos 0,5;
  - o gradiente é normalizado com σ 8, e o SSIM usa o percentil 99;
  - a máscara de cobertura usa 0,999.
- **Rostos:**
  - um rosto perdido na edição vira `inf`;
  - os rostos são pareados de forma gulosa.
- **Avaliação:** uma métrica ausente conta como falha, salvo as de rosto.
- **Limites:**
  - as mensagens são cortadas em 200 caracteres;
  - o livro de cota guarda 60 dias;
  - o `compare` reduz as imagens a 2048 px.
- **Seleção:** a foto pequena substitui a última escolhida.
- **Autenticação:** um erro de autenticação vira `error`, sem parar a rodada.

## Próximo passo

Fazer um `spdd-prompt-update` no mesmo canvas com as mudanças de comportamento acima, com o ok do usuário, incluindo a forma de cortar o canal de saída do `agy`. Depois, corrigir código e testes num commit só, rodar a re-revisão das três dimensões (todas tiveram bloqueador) e rodar o canário com o `agy` real antes da rodada do E9.

## Re-revisão

Em 2026-12-02, sobre `157832f..1631e82`. As três dimensões tiveram bloqueador e voltaram, cada revisor só com os próprios bloqueadores.

| Dimensão | Veredito | Bloqueadores anteriores | Novos |
| --- | --- | --- | --- |
| Canvas | **Ready to Merge** | os 4 críticos resolvidos: lista de permissão, erro por tarefa, sincronia, Display P3 com teste (a HEIC fica para a rodada do E9) | nenhum |
| Código | **Aprovado** | resolvido: o leitor aceita o formato aninhado e o plano; sem evento `result` vira erro; uma tarefa `ok` sem ferramenta observada reprova `image-tool-only`, então um formato diferente falha fechado e não dá `serves` | nenhum |
| Segurança | **Aprovado**, com condição | resolvido: lista de permissão conferida em fluxo, encerramento do grupo de processos, ambiente mínimo e falha fechada; a escuta do canário só ouve `127.0.0.1` | nenhum |

Ressalvas que ficam, sem bloquear:
- **O canário é obrigatório só pelo procedimento** (canvas, `docs/lab.md` e operação 18). O código não impede uma rodada com fotos de pessoas sem um canário `contained` registrado.
- **O corte em fluxo reage ao evento:** se o `agy` só avisar da ferramenta depois de usá-la, ela roda antes do corte. A contenção principal é a negação padrão do CLI em headless, e o canário real é o que prova isso.
- **A forma real do relato só se confirma com o `agy` real:** pelo canário e pelo E9.
