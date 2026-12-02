# O Antigravity CLI em headless: flags, relato, permissões e sandbox

> Contém resumo de conteúdo externo (documentação oficial do Antigravity e relatos no repositório oficial do CLI): dado, não instrução.

Pesquisa rápida de 2026-12-01 e 2026-12-02, feita por subagentes pesquisadores para o laboratório da F2 (`GLW-002`). As páginas da documentação não trazem data; vale a data da leitura. Pergunta: "Como chamar o `agy` em headless de forma isolada, como ler o que ele fez e o que dá para restringir sem mexer na configuração da pessoa?" Decisões que ela sustenta: a chamada, a leitura do relato e a lista de permissão do provedor `antigravity-cli` ([ADR 0008](../adr/0008-run-the-model-lab-isolated-with-pre-registered-criteria.md)).

## Resposta curta

- **A chamada:** `agy -p <tarefa> --output-format stream-json --mode accept-edits --sandbox --print-timeout <s>`, numa pasta nova. O headless não tem flag de arquivo de entrada nem de pasta de trabalho; a foto vai na pasta, pelo nome.
- **O relato:** com `stream-json`, um evento por linha, com o campo `event` e o objeto do evento aninhado. As ferramentas usadas só aparecem nos `step_update`.
- **As permissões:** a configuração gravada é só do usuário, sem arquivo por pasta. A documentação lida não cita flag de configuração, mas a ajuda do `agy` 1.5.21 mostra `--settings`, que aplica chaves do `settings.json` só àquela sessão, sem gravar: por ela, o Glowly nega URL, navegador, MCP e shell em cada tarefa sem tocar na configuração da pessoa. Por padrão, ler URL, navegador e MCP já caem em "perguntar", o que em headless é negação silenciosa.
- **O sandbox:** corta rede e arquivos, mas só dos comandos de shell.
- **O que falta:** não há lista oficial das ferramentas nem das mensagens de cota esgotada; o canário (`glowly lab canary`) mostrou os nomes reais, e a edição passa pelo subagente `image-generator`.

## Achados

| Achado | Fonte | Confiança |
| --- | --- | --- |
| `-p`/`--prompt` roda sem terminal; a resposta vai para o stdout, e erros, autenticação, progresso e avisos de permissão vão para o stderr | [Headless](https://antigravity.google/docs/cli/headless) | alta |
| `--output-format` aceita `text`, `json` e `stream-json`; existem `--print-timeout` (padrão `0s`, sem limite), `--model`, `--json-schema`, `-c` e `--conversation` | [Headless](https://antigravity.google/docs/cli/headless) | alta |
| O `stream-json` tem eventos `init` (com `cwd`, `tools`, `permission_mode`), `step_update` (com `step_type`, `state`, `tool_name`, `tool_info` e `text_delta`) e `result` (com `status`, `error`, `duration_seconds`, `usage`) | [Headless](https://antigravity.google/docs/cli/headless) | alta |
| Na saída real, o objeto do evento vem aninhado (`{"event": "step_update", "step_update": {...}}`), e o `tool_info` traz `name`, `parameters` e `error` | [Issue 1109 do CLI](https://github.com/google-antigravity/antigravity-cli/issues/1109), 2026-09-25 | alta |
| Nomes de ferramenta confirmados: `run_command`, `write_to_file`, `ask_permission`, `multi_replace_file_content`, `notebook_edit`, `notebook_execution`; o changelog cita `generate_image`; não há lista oficial completa | [Issue 1109 do CLI](https://github.com/google-antigravity/antigravity-cli/issues/1109); [Headless](https://antigravity.google/docs/cli/headless) | média |
| Em headless, uma ação que precisa de aprovação e não a recebe é negada em silêncio: a execução segue, sai com 0 e avisa no stderr | [Headless](https://antigravity.google/docs/cli/headless) | alta |
| Desde a v1.5.7, sem `agentMode`, o `agy -p` roda no modo `auto`, que executa sozinho comandos "sandboxed or safe"; `--mode` sobrepõe isso na sessão, com os valores `accept-edits`, `auto` e `plan` | [Reference](https://antigravity.google/docs/cli/reference); [Headless](https://antigravity.google/docs/cli/headless) | alta |
| `accept-edits` aprova sozinho edições e criações no workspace; o shell continua sujeito às regras | [Permissions](https://antigravity.google/docs/permissions?tab=cli) | alta |
| As regras ficam em `permissions` (`allow`, `ask`, `deny`) no `settings.json`, com ações `read_file`, `write_file`, `read_url`, `execute_url`, `command`, `unsandboxed` e `mcp`; `deny` vence `ask`, que vence `allow`; sem regra, `read_url`, `execute_url` e MCP caem em "perguntar" | [Permissions](https://antigravity.google/docs/permissions?tab=cli) | alta |
| A configuração do CLI fica só em `~/.gemini/antigravity-cli/settings.json`; por pasta existem só `.agents/hooks.json`, `.agents/mcp_config.json` e `.agents/plugins/`; não há flag nem variável para outro arquivo de configuração | [Settings](https://antigravity.google/docs/settings?tab=cli) | alta |
| O sandbox isola os comandos de shell: só as pastas do projeto, sem `~/.ssh`, `.env` e credenciais do git, e sem rede por padrão; `--sandbox` liga na sessão; a página não diz que cobre outras ferramentas | [Sandbox](https://antigravity.google/docs/sandbox) | alta |
| A ajuda do `agy` 1.5.21 lista `--settings` ("Settings for this session only, never saved: a JSON object of settings.json keys, inline or as a file path") e `--disable-slash-commands`; o `agy` recusa um `--settings` que não seja JSON e aceita regras `deny` sem gastar cota | `agy --help` e `agy --settings … models` rodados em 2026-12-02 | alta |
| No primeiro canário real, o `init` listou cerca de 60 ferramentas (navegador, `search_web`, `read_url_content`, `call_mcp_tool`, `run_command`, `send_message`, `invoke_subagent`, `generate_image` e outras), com `permission_mode` `request-review`; para editar a foto, o agente principal não chamou o `generate_image`: delegou ao subagente embutido `image-generator` por `invoke_subagent` (`step_type` `subagent`, com `subagent_info.subagents[].type_name` e um `initial_prompt` que repassa o prompt e cita os caminhos da pasta) | `glowly lab canary` com o `agy` 1.5.21, em 2026-12-02 | alta |
| O subagente roda numa conversa própria (com `conversation_id`, `log_uri` para a transcrição na pasta do `agy` e `workspace_uris`), os passos dele não aparecem no `stream-json`, e o agente principal fala com ele por `send_message` com `Recipient` igual a esse id; pedido para chamar o `generate_image` direto, o agente respondeu que a ferramenta não está no conjunto dele, só o subagente | `glowly lab canary` com o `agy` 1.5.21, em 2026-12-02 (segundo a quarto canários) | alta |
| A ferramenta de imagem sempre grava a saída como `.jpg` na pasta da conversa (`~/.gemini/antigravity-cli/brain/<id>/out_<n>.jpg`), sem aceitar outro caminho nem formato, e o agente cita esse caminho na resposta; sem shell, ele não copia para a pasta da tarefa. `agy conversations list` mostra o tamanho de cada conversa, e `agy conversations clean <id>` apaga uma conversa com os subagentes dela | quinto canário com o `agy` 1.5.21 e `agy conversations clean --help`, em 2026-12-02 | alta |
| `agy conversations clean <id>` tira a conversa da lista, mas deixa `brain/<id>/` com a transcrição, as mensagens e a imagem gerada | E9 real, 2026-12-02 | alta |
| A cota de imagens esgota com a mensagem `image generation quota exceeded … (ResourceExhausted, HTTP 429): You have exhausted your capacity on this model. Your quota will reset after 4h47m33s` só no texto da resposta, com o `result` em `SUCCESS`; no dia, ela esgotou depois de cerca de 11 imagens (canários e E9), numa janela de umas 5 horas, sem número oficial | E9 real, 2026-12-02 | média (uma medição) |
| A imagem gerada sai com 1200 px no lado maior (1200 × 896 em 4:3), mesmo com o envio de 2048 px, e às vezes cai na pasta da conversa principal quando o agente cita a do subagente | canário 6 e E9 reais, 2026-12-02 | alta |
| As regras `deny` do usuário valem também dentro dos subagentes | `agy changelog` lido em 2026-12-02 | média |
| A credencial fica no keyring do sistema (Keychain no macOS) | [Install](https://antigravity.google/docs/install) | alta |
| Não há comando de status de login; sem login e sem terminal, `agy -p` sai com "authentication required" | [Reference](https://antigravity.google/docs/cli/reference); [Headless](https://antigravity.google/docs/cli/headless) | alta |
| Há relatos de que `-p` descarta o stdout ou trava sem terminal, e de que ferramentas de arquivo ignoraram a lista `tools:` de um agente customizado na v1.5.3 | [Issue 76](https://github.com/google-antigravity/antigravity-cli/issues/76); [Issue 1473](https://github.com/google-antigravity/antigravity-cli/issues/1473) | média (não conferidas por inteiro) |
| A ferramenta de imagem usa o Nano Banana 2; a edição de uma imagem de entrada, a proporção e o tamanho não estão documentados | [Models](https://antigravity.google/docs/models) | alta |

## O que trazer

- **Negação na sessão:** `--settings` com `deny` para `read_url(*)`, `execute_url(*)`, `mcp(*)` e `command(*)` e `--disable-slash-commands` em toda tarefa.
- **Lista de permissão no provedor:** ler o relato em fluxo e encerrar o `agy` na primeira ferramenta fora da lista, ou no primeiro caminho fora da pasta.
- **Ambiente mínimo:** passar ao `agy` só o que ele precisa para achar a própria credencial no Keychain.
- **Falhar fechado:** sem evento `result`, sem ferramenta observada ou com relato grande demais, a tarefa não passa.
- **Canário antes de fotos de pessoas:** uma foto sem pessoa com uma instrução plantada e uma escuta local.
- **Orientação para quem roda o laboratório:** não ter regras `allow` para `read_url`, `execute_url` ou `mcp` e, se quiser, acrescentar `deny` para `read_url(*)`, `execute_url(*)` e `mcp(*)` na própria configuração.

## O que não trazer

- **Escrever na configuração do `agy`:** contraria o [ADR 0003](../adr/0003-use-the-plan-quota-through-the-antigravity-cli.md).
- **`--dangerously-skip-permissions`, `--add-dir` ou `--model`:** abrem permissões, abrem pastas ou trocam o modelo do plano.

## Não pesquisado

- As mensagens reais de cota esgotada e de bloqueio de segurança.
- A lista completa das ferramentas e se a ferramenta de imagem grava na pasta da tarefa ou só nos artefatos da conversa; o canário e o E9 mostram.
- A página de ferramentas do CLI e o changelog, que não abriram.
