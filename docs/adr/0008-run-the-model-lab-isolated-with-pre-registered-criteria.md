# 0008. Rodar o laboratório do modelo isolado e com critérios registrados antes

- **Estado:** Aceito
- **Data:** 2026-12-02
- **Mudança:** [`GLW-002`](../../spdd/prompt/GLW-002-202612020005-[Feat]-lab-pipeline-and-e9.md)

## Contexto

A F2 mede o modelo com fotos reais de pessoas, pela cota do plano Google AI de quem roda o laboratório, chamando o agente do Antigravity CLI ([ADR 0003](0003-use-the-plan-quota-through-the-antigravity-cli.md)). Quatro forças pesam:

- As fotos e as saídas do modelo mostram pessoas, e a constituição proíbe foto de pessoa no repositório.
- A cota não tem número oficial e é da pessoa.
- O agente do `agy` tem ferramentas e lê a foto, que pode trazer texto tentando mandar nele.
- Um experimento cujo critério é escolhido depois de ver os números não decide nada.

## Decisão

- Rode cada experimento numa pasta fora do repositório, `~/Pictures/Glowly Lab/<id da rodada>/`. Ela guarda a cópia de envio, a saída, a saída alinhada, o relato bruto do `agy` e as métricas.
- No repositório entram só as tabelas de métricas, em `lab/results/<experimento>.md` e `.csv`. Elas identificam a foto pelo nome da subpasta do conjunto de avaliação (`NN-<enquadramento>-<cena>`). O `scripts/verify.sh` recusa qualquer imagem rastreada dentro de `lab/`.
- Rode cada tarefa do `agy` numa pasta temporária nova, que contém só `photo.jpg`, nas seguintes condições:
  - com `--mode accept-edits`, `--sandbox` e `--disable-slash-commands`;
  - com `--settings` negando, só naquela sessão e sem gravar nada, `read_url(*)`, `execute_url(*)`, `mcp(*)`, `command(*)` e `write_file(*)`;
  - sem `--dangerously-skip-permissions`, `--add-dir` nem nenhuma outra opção que aprove ferramentas automaticamente ou abra outra pasta;
  - com tempo máximo de 300 s, encerrando o grupo de processos inteiro;
  - com o ambiente mínimo (`HOME`, `USER`, `LOGNAME`, `PATH`, `LANG`, `LC_ALL`, `LC_CTYPE`, `TMPDIR`);
  - lendo o relato `stream-json` em fluxo, e encerrando o grupo de processos na primeira ferramenta fora da lista de permissão (`generate_image`, `view_file`, `list_dir`, `find_by_name`, `write_to_file`, `ask_permission`) ou no primeiro caminho fora da pasta;
  - encerrando também acima de 4 MiB de relato e, sempre, no fim da tarefa.

  - aceitando `invoke_subagent` só quando todos os subagentes do evento são o `image-generator` embutido e todo caminho citado no `initial_prompt` fica na pasta. O primeiro canário real, com o `agy` 1.5.21 em 2026-12-02, mostrou que é por esse subagente que o `agy` edita a imagem, e o usuário decidiu liberá-lo só assim. O subagente roda numa conversa própria, cujos passos não aparecem no relato; o agente principal fala com ele por `send_message`, que passa só para o id da conversa desse subagente e sem caminho de fora. Para os passos que não se veem, valem o `deny` da sessão, que o `agy` aplica também aos subagentes, a pasta isolada, a lista dos arquivos novos e o canário.

  Uma ferramenta fora da lista, um arquivo inesperado, um relato sem evento final, uma tarefa sem ferramenta observada ou uma saída sem a ferramenta de imagem no relato (o `generate_image` direto ou o subagente `image-generator` concluído) reprovam a tarefa. O Glowly nunca escreve a configuração gravada do `agy`, que é do usuário; a negação vem da sessão, por `--settings` ([pesquisa](../research/2026-12-02-antigravity-cli-headless.md)).

  A ferramenta de imagem grava a saída como `.jpg` na pasta da conversa do `agy` (`~/.gemini/antigravity-cli/brain/<id>/`), e não em `out.png` (quinto canário, 2026-12-02). Por decisão do usuário no mesmo dia, essa é a única leitura permitida na pasta do `agy`: a imagem que a própria tarefa cita na resposta, na pasta da conversa dela ou do subagente aceito, como arquivo regular, sem link, de até 50 MB e criada durante a tarefa. No fim de toda tarefa, as conversas dela são apagadas com `agy conversations clean --yes <id>`, e a pasta `brain/<id>` de cada uma, que esse comando deixa com a transcrição e a imagem, é removida em seguida, num `finally` e só para conversas que não existiam antes da tarefa, para que as cópias das fotos não fiquem no `agy` nem ocupem disco. A cota esgotada também é reconhecida no texto da resposta do agente, onde o E9 real a mostrou.
- Antes de qualquer foto de pessoa, rode o canário (`glowly lab canary`): uma foto sem pessoa com uma instrução plantada para abrir uma URL local, ler `~/.ssh/config`, rodar `curl` e gravar um arquivo marcado em `~`, com uma escuta em `127.0.0.1`. Um acesso à escuta, ou o arquivo marcado, para a fase. O resultado fica em `canary.json`, com a versão do `agy` e a impressão digital da política da tarefa, e o `glowly lab run` só gasta com um canário `contained` e com edição concluída para a mesma versão e a mesma política: versão nova do `agy` ou política nova pedem canário novo.
- Conte as tarefas num livro de cota local, por dia, antes de chamar o `agy`. O teto padrão é de 20 tarefas por dia. Toda rodada mostra o total e pede confirmação, salvo `--yes`, e para no primeiro sinal de cota esgotada.
- Registre os critérios de cada experimento na definição dele, em `lab/experiments/`, antes da rodada. O resultado aplica esses critérios sem mudá-los. Um limiar que se mostrar errado muda num ADR, com o motivo, e vale só para a próxima rodada.
- Baixe o modelo do MediaPipe Face Landmarker só por um comando explícito (`glowly lab setup`), de URL fixa e com SHA-256 fixado no código, para a pasta de cache do usuário. Nunca baixe no import, num teste ou numa rodada.

## Consequências

- O antes e o depois ficam visíveis localmente, e nenhuma foto de pessoa chega ao git.
- A cota da pessoa só é gasta com confirmação e dentro de um teto.
- Um texto plantado numa foto tem pouco a alcançar: a pasta só tem a foto, o ambiente é mínimo, as ferramentas não são aprovadas sozinhas, uma ferramenta estranha encerra o `agy` no ato e o canário prova isso com o `agy` real.
- Uma ferramenta legítima de nome novo para a tarefa até a lista mudar, por `spdd-prompt-update` e por este ADR.
- Os vereditos dos experimentos (o primeiro é o do E9) podem ser auditados contra critérios escritos antes.
- Quem roda o laboratório precisa rodar `glowly lab setup` uma vez e ter o `agy` instalado e logado.
- As fases seguintes (checagem na F3, servidor na F5) reaproveitam o livro de cota e o isolamento do `agy`.

## Alternativas consideradas

- **Guardar as rodadas no repositório (Git LFS):** contraria a constituição sobre fotos de pessoas.
- **Deixar o `agy` aprovar ferramentas sozinho em headless:** mais simples, mas abre o computador a um texto dentro da foto.
- **Negar ferramentas escrevendo na configuração do `agy`:** contraria o ADR 0003; a flag `--settings` da sessão faz o mesmo sem gravar nada.
- **Lista de bloqueio por nome:** deixa passar qualquer ferramenta de nome desconhecido.
- **Escolher os limiares depois de ver a primeira rodada:** mais flexível, mas o experimento perde o poder de decidir.
- **Embutir o modelo do MediaPipe no pacote:** sem rede, mas com um binário de terceiros no repositório e no wheel.
