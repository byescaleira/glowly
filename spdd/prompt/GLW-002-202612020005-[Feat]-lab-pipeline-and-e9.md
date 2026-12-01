# Laboratório do modelo: pipeline mínimo, `glowly lab` e o experimento E9

## Requirements

O Glowly decidiu gerar pela cota do plano, com o Antigravity CLI ([ADR 0003](../../docs/adr/0003-use-the-plan-quota-through-the-antigravity-cli.md)), sem saber se a ferramenta de imagem do `agy` edita uma foto de forma alinhável. Esta mudança constrói o caminho mínimo de uma foto até um número e o executor de experimentos:
- a cópia de envio;
- uma tarefa isolada do `agy`;
- o alinhamento da saída ao original;
- as métricas de enquadramento, estrutura, cor e rosto.

Com isso ela roda o E9, que decide se a rota serve. Por decisão do usuário em 2026-12-02, a mudança define os sete experimentos (E2, E3, E4, E5, E7, E8 e E9), mas só roda o E9, com 12 tarefas. As corridas de E2 a E8 ficam para a `GLW-003`, desenhada com a cota que o E9 medir. Ficam de fora: segmentação por região, transferência, LUT, motor paramétrico, novas tentativas, entendimento da cena, vocabulário da F4, servidor MCP e provedores por chave.

Definição de pronto:

- **Given** o repositório **When** se roda `uv run glowly --version` e `uv run glowly data validate` **Then** as saídas são `glowly 0.2.0` e `32 looks valid, data 0.2.0`, código 0.
- **Given** `data/prompts/edit.en.yaml`, `data/prompts/agy-task.en.yaml` e `data/rules/preservation.yaml` **When** se roda `glowly data validate` **Then** os três validam contra os modelos, código 0; **Given** um campo desconhecido num deles **Then** a mensagem diz o arquivo e `unknown field`, código 1; **Given** um nome da lista de hashes em qualquer texto de prompt **Then** a mensagem diz `possible artist name` sem o nome, código 1.
- **Given** o modelo **When** se roda `glowly data schema --check` **Then** os esquemas `look`, `edit-prompt`, `agy-task` e `preservation` em `data/schema/` conferem, código 0; um desatualizado sai com 1.
- **Given** o look `umbrella`, posição da preservação `start`, formato `prose` e nenhuma imagem de estilo **When** se compõe o prompt **Then** ele traz, nesta ordem:
  - L1 (tarefa);
  - L3 (preservação);
  - L4 (o `prompt_style` do `umbrella`, na força `moderate`);
  - L6 (saída).

  O texto da tarefa do `agy` traz o prompt entre os marcadores do modelo e pede para salvar `out.png` na pasta atual. Duas composições com a mesma entrada saem idênticas.
- **Given** a posição `end` **Then** L3 vem depois de L6; **Given** `both` **Then** L3 vem antes de L4 e L7 depois de L6; **Given** o formato `json` **Then** o prompt é um objeto JSON com as chaves `task`, `preservation`, `look` e `output`, em ordem fixa; **Given** o vocabulário `numeric` **Then** L4 descreve os números do `LookSpec` (ponto preto, contraste, saturação, balanço por faixa, grão) em vez do `prompt_style`.
- **Given** um `prompt_style` de look com uma frase proibida **When** se compõe **Then** a composição é recusada com `forbidden phrase`; as camadas fixas, que dizem o que não pode mudar, não passam por essa lista.
- **Given** `GLOWLY_EVAL_DIR` com `01-closeup-beach/` contendo `photo.jpg` e um `labels.yaml` válido **When** se carrega o conjunto **Then** há 1 foto válida com o id `01-closeup-beach`, e o id leva o enquadramento e a cena.
- **Given** uma subpasta `praia-ana` **When** se carrega o conjunto **Then** a pasta é recusada com `folder name must match NN-<framing>-<scene>` e não entra em nenhum resultado.
- **Given** um `labels.yaml` com `people: 1` e `consent: not_applicable` **When** se carrega **Then** a mensagem diz `people > 0 needs consent: written`, código 1 no `glowly lab preflight`.
- **Given** uma subpasta sem foto ou com duas **When** se carrega **Then** a mensagem diz `expected exactly one photo`.
- **Given** uma foto HEIC de 4032 × 3024 com orientação EXIF 6 e perfil Display P3 **When** se faz a cópia de envio com lado maior de 2048 **Then** `photo.jpg` tem 1536 × 2048, está em sRGB, é JPEG q95 e não traz EXIF, ICC nem GPS; **Given** uma foto de 800 × 600 **Then** a cópia fica com 800 × 600, sem ampliar.
- **Given** uma imagem acima de 100 megapixels **When** se carrega **Then** ela é recusada com `image is larger than 100 megapixels`.
- **Given** nenhum `agy` no PATH nem em `GLOWLY_AGY` **When** se roda `glowly lab preflight` **Then** a linha do `agy` diz `agy not found; install the Antigravity CLI from https://antigravity.google/docs/getting-started and sign in by running agy`, código 1.
- **Given** um `agy` cuja listagem de modelos (`agy models`) sai com erro de autenticação **When** se roda o preflight **Then** a linha diz `agy is not signed in; run agy and sign in with your account`, código 1. O preflight nunca roda `agy -p` e nunca gasta cota.
- **Given** o `agy` falso no modo `ok` **When** o provedor roda uma tarefa **Then**:
  - a chamada tem `-p`, `--output-format stream-json`, `--mode accept-edits`, `--sandbox` e `--print-timeout 300s`, e nunca `--dangerously-skip-permissions`, `--add-dir` nem `--model`;
  - a pasta de trabalho é uma pasta temporária nova, que começa só com `photo.jpg` e é apagada no fim;
  - o resultado traz o estado `ok`, a imagem de saída, os segundos, o modelo informado e a lista de ferramentas usadas.
- **Given** o `agy` falso nos modos `quota`, `safety`, `shell`, `extra-file`, `no-output`, `hang` e `huge-stdout` **When** o provedor roda **Then** o estado é, na ordem:
  - `quota_exhausted`;
  - `safety_blocked`;
  - `ok` com `foreign_tools` não vazio;
  - `ok` com `unexpected_files` não vazio;
  - `no_output`;
  - `timeout`, depois do tempo configurado e com o grupo de processos encerrado;
  - `ok`, com o relato cortado em 4 MiB.
- **Given** uma imagem sintética de 1024 × 768 com textura e uma cópia dela deslocada em 8 px, escalada em 1,01, girada em 0,5° e com outra grade (ganho 1,1, gama 0,9) **When** se alinha **Then**:
  - o alinhamento converge;
  - a translação fica a até 0,2 px de 8 px;
  - a escala, a até 0,002 de 1,01;
  - a rotação, a até 0,05° de 0,5°.

  **Given** uma imagem sem relação com o original **Then** o alinhamento não converge ou reprova o enquadramento.
- **Given** os pares de referência do CIEDE2000 (Sharma, Wu e Dalal, 2005) **When** se calcula o ΔE2000 **Then** os valores 2,0425, 2,8615, 3,4412, 2,3669 e 27,1492 saem com erro de até 0,0001; **Given** duas imagens iguais **Then** o ΔE médio é 0.
- **Given** uma imagem e a mesma com outra grade **When** se mede o SSIM de gradiente **Then** ele fica em pelo menos 0,95; **Given** duas imagens sem relação **Then** fica abaixo de 0,5.
- **Given** dois conjuntos iguais de 478 landmarks e 52 blendshapes **When** se comparam os rostos **Then** o erro dos landmarks e a diferença máxima dos blendshapes são 0. **Given** os landmarks deslocados em 1% da distância interocular **Then** o erro é 0,01. **Given** nenhum rosto **Then** as métricas de rosto ficam vazias.
- **Given** o modelo do Face Landmarker ausente do cache **When** se roda o preflight **Then** a linha diz `face model missing; run glowly lab setup`. **Given** `glowly lab setup` com um arquivo baixado cujo SHA-256 não confere **Then** o arquivo é apagado e a mensagem diz `face model checksum mismatch`, código 1.
- **Given** 19 tarefas registradas hoje e o teto de 20 **When** se pede uma rodada de 12 tarefas **Then** a mensagem diz `this run needs 12 agy tasks; 1 left today (limit 20)`, código 1, sem nenhuma chamada ao `agy`. Cada tarefa é registrada no livro antes de chamar o `agy`, e o dia seguinte começa do zero.
- **Given** as definições em `lab/experiments/` **When** se roda `glowly lab list` **Then** a tabela mostra:
  - `e9` como `ready`;
  - `e2`, `e3`, `e5` e `e8` como `after e9`;
  - `e4` como `requires style plates (F3)`;
  - `e7` como `requires the transfer (F3)`.

  **Given** uma definição com campo desconhecido ou métrica inexistente num critério **Then** a mensagem diz o arquivo e o campo, código 1.
- **Given** 6 fotos válidas e o catálogo **When** se roda `glowly lab run e9 --dry-run` **Then**:
  - o plano mostra 12 tarefas (6 fotos × `umbrella` e `neon`), escolhidas em rodízio pelos enquadramentos;
  - a pasta da rodada guarda as cópias de envio e os textos das tarefas;
  - o `agy` não é chamado e o livro de cota não muda.
- **Given** o `agy` falso no modo `ok` **When** se roda `glowly lab run e9 --yes` **Then** a pasta da rodada guarda, por tarefa, `send.jpg`, `out.png`, `aligned.png`, `agy.jsonl`, `task.txt` e `metrics.json`. Em `lab/results/` ficam `e9.csv`, com 12 linhas, e `e9.md`, com a tabela dos critérios e o veredito `serves`.
- **Given** o `agy` falso que desloca a saída em 5% do lado **When** se roda o E9 **Then** o veredito é `fails`, com o critério de edição alinhável abaixo de 80%.
- **Given** o `agy` falso que esgota a cota na terceira tarefa **When** se roda o E9 **Then** a rodada para, 2 tarefas ficam completas e o veredito é `inconclusive`.
- **Given** o comando sem `--yes` **When** a pergunta `Run 12 agy tasks on your plan quota? [y/N]` recebe `N` **Then** nada é gasto e a saída diz `cancelled`, código 0.
- **Given** nenhum `lab/results/e9.md` com o veredito `serves` **When** se roda `glowly lab run e2 --yes` **Then** a mensagem diz `e2 runs after e9 serves; run glowly lab run e9 first`, código 1. Com `--dry-run`, o plano roda.
- **Given** um resultado gravado **When** se lê `lab/results/e9.md` e `e9.csv` **Then** eles trazem só ids de foto, enquadramento, cena, look, variante, estado e métricas, mais a versão do Glowly, a dos dados, o id da rodada e a data. Nenhum caminho do computador e nenhuma imagem.
- **Given** uma imagem rastreada pelo git dentro de `lab/` **When** se roda `scripts/verify.sh --quick` **Then** ele falha com `images are not allowed under lab/`.
- **Given** duas imagens **When** se roda `glowly lab compare original.jpg edited.jpg` **Then** a saída mostra o alinhamento, a proporção, o ΔE2000, o SSIM de gradiente e as métricas de rosto, código 0; **Given** um caminho inexistente **Then** a mensagem diz `original.jpg does not exist`, código 2.
- **Given** o repositório **When** se roda `scripts/verify.sh --quick` e `--full` **Then** os dois passam com zero avisos do ruff e do pyright. Os testes rodam sem rede (um fixture recusa sockets), sem o `agy` real e sem foto de pessoa.
- **Given** o `agy` instalado e logado, pelo menos 6 fotos suas em `~/Pictures/Glowly Eval/` e o seu ok para baixar o modelo **When** se roda `glowly lab setup` e `glowly lab run e9` **Then** saem 12 tarefas, dentro do teto de 20, e entram `lab/results/e9.md` e `e9.csv`. O ADR 0009 registra o veredito com os números. Se o veredito for `fails`, a mudança para e o ADR 0003 volta ao usuário.

## Entities

```mermaid
classDiagram
  class Labels {
    SceneType scene_type
    Setting setting
    TimeOfDay time_of_day
    LightQuality light_quality
    list~LightSource~ light_sources
    Framing framing
    int people
    Consent consent
    str notes
  }
  class EvalPhoto {
    str id
    Path path
    Labels labels
  }
  class SendCopy {
    Path path
    int width
    int height
    str sha256
  }
  class EditPrompt {
    str task
    str roles
    str output
    str reminder
    dict~Degree,str~ degrees
  }
  class Preservation {
    list~str~ keep
  }
  class AgyTask {
    str template
  }
  class PromptOptions {
    Position position
    PromptFormat format
    Vocabulary vocabulary
    Degree degree
    bool aspect_hint
  }
  class EditResult {
    ProviderStatus status
    Path image
    float seconds
    str model
    list~str~ tools
    list~str~ foreign_tools
    list~str~ unexpected_files
    str message
  }
  class AgyStatus {
    bool found
    str version
    Login login
    list~str~ models
  }
  class Alignment {
    bool converged
    float tx
    float ty
    float scale
    float rotation_deg
    float translation_pct
  }
  class FaceMetrics {
    int faces
    float nme
    float blendshape_max
  }
  class TaskMetrics {
    int out_width
    int out_height
    float aspect_delta_pct
    Alignment alignment
    float delta_e
    float ssim_gradient
    FaceMetrics face
  }
  class Experiment {
    str id
    str question
    list~str~ looks
    PhotoSelection photos
    list~Variant~ variants
    int repetitions
    list~Criterion~ criteria
    list~str~ after
    str requires
  }
  class Variant {
    str name
    int send_long_side
    PromptOptions prompt
  }
  class Criterion {
    str name
    Metric metric
    Comparator comparator
    float threshold
    float min_share
    bool blocking
  }
  class TaskRecord {
    str photo_id
    str look
    str variant
    int repetition
    ProviderStatus status
    TaskMetrics metrics
  }
  class RunRecord {
    str run_id
    str experiment
    list~TaskRecord~ tasks
    Verdict verdict
  }
  class QuotaLedger {
    Path path
    int limit
    used_today() int
    reserve(int) bool
  }
  EvalPhoto --> Labels
  Experiment "1" --> "*" Variant
  Experiment "1" --> "*" Criterion
  Variant --> PromptOptions
  RunRecord "1" --> "*" TaskRecord
  TaskRecord --> TaskMetrics
  TaskMetrics --> Alignment
  TaskMetrics --> FaceMetrics
```

- **Labels** valida o `labels.yaml` do [guia do conjunto](../../docs/eval-set.md) com os enums de `src/glowly/models/enums.py`; `consent` é `written` ou `not_applicable`, e `people` vai de 0 a 20.
- **EditPrompt**, **Preservation** e **AgyTask** são os modelos dos três arquivos novos em `data/`, com `extra="forbid"`, como os looks. `EditPrompt` também traz o texto da camada L2 para quando houver imagens de estilo.
- **ProviderStatus:** `ok`, `quota_exhausted`, `safety_blocked`, `no_output`, `timeout`, `error`. **Login:** `yes`, `no`, `unknown`.
- **Position:** `start`, `end`, `both`. **PromptFormat:** `prose`, `json`. **Vocabulary:** `descriptive`, `numeric`. **Degree:** `subtle`, `moderate`, `strong`.
- **Metric:** `aligned`, `frame_ok`, `aspect_delta_pct`, `out_long_side`, `delta_e`, `ssim_gradient`, `foreign_tools`, `unexpected_files`, `face_nme`, `face_blendshape_max`, `seconds`. **Comparator:** `le`, `ge`, `eq`. **Verdict:** `serves`, `fails`, `inconclusive`.
- **PhotoSelection** diz quantas fotos, em rodízio por enquadramento, e se exige uma abaixo de 1024 px quando houver.
- O `Look` e o `Catalog` da F1 não mudam.

## Approach

1. **Estratégia da solução:** um caminho de quatro peças, cada uma testável sozinha:
   - a cópia de envio (`vision/image`);
   - o provedor `antigravity-cli`, que roda o `agy` isolado;
   - o alinhamento ECC sobre gradientes normalizados (`vision/align`);
   - as métricas (`vision/color`, `vision/metrics`, `vision/faces`).

   O `glowly lab` lê experimentos definidos em YAML, planeja as tarefas sobre o conjunto de avaliação, reserva a cota, roda, mede e aplica os critérios registrados antes. Os detalhes vão para uma pasta fora do repositório, e o resultado vira duas tabelas em `lab/results/`. Os testes trocam o `agy` por um falso e usam imagens sintéticas.
2. **Decisões:**
   - **Escopo e orçamento:** pipeline mínimo, sete experimentos definidos e só a rodada do E9, com 12 tarefas e teto local de 20 por dia, por decisão do usuário em 2026-12-02. A F2 passa a ter duas mudanças (`GLW-002` e `GLW-003`), e as fases seguintes ficam com `GLW-004` a `GLW-008`.
   - **Isolamento, critérios registrados antes, rodadas fora do repositório, livro de cota e download do modelo** seguem o [ADR 0008](../../docs/adr/0008-run-the-model-lab-isolated-with-pre-registered-criteria.md), que fica Proposto e passa a Aceito com o ok deste canvas.
   - **Chamada do `agy`**, pela documentação oficial lida em 2026-12-02:
     - o comando é `agy -p <tarefa> --output-format stream-json --mode accept-edits --sandbox --print-timeout 300s`, com `cwd` numa pasta temporária nova;
     - o `stream-json` traz as ferramentas de cada passo (`step_update.tool_name`) e o `result` final (`status`, `error`, `duration_seconds`, `usage`);
     - o modo `accept-edits` aceita gravar arquivos na pasta, e um comando de shell fica sem aprovação, o que em headless quer dizer negado;
     - `--sandbox` liga o sandbox do terminal, que vem desligado por padrão.

     Nunca entram `--dangerously-skip-permissions`, `--add-dir` nem `--model`. O Glowly nunca lê nem escreve `~/.gemini/antigravity-cli/`, e a credencial fica no Keychain do sistema.
   - **Como a foto entra e a saída sai:** o headless não tem flag de arquivo. A foto vai como `photo.jpg` na pasta, e a tarefa pede pelo nome para editá-la com a ferramenta de imagem e salvar `out.png` ali. Se a saída não aparecer, o estado é `no_output`, e o E9 registra o que a ferramenta fez. Mudar esse contrato depois do E9 passa por `spdd-prompt-update`.
   - **Login sem gastar cota:** não há comando de status documentado. O preflight roda `agy --version` e `agy models` com tempo máximo de 20 s, lê o código de saída e o stderr, e trata qualquer outro resultado como `unknown`. A primeira tarefa confirma o login.
   - **Classificação do resultado:** `ok` exige `out.png` legível. `quota_exhausted` e `safety_blocked` saem do `status` e do `error` do `result` e do stderr, comparados sem maiúsculas com `RESOURCE_EXHAUSTED`, `quota`, `rate limit`, `PROHIBITED_CONTENT`, `IMAGE_SAFETY` e `safety`. O resto é `error`. O E9 documenta as mensagens reais.
   - **Ferramentas e arquivos:** a ferramenta de imagem esperada é a que o `stream-json` nomeia ao gerar a imagem (o changelog cita `generate_image`). Ferramentas de leitura e escrita dentro da pasta da tarefa são aceitas. Qualquer outra entra em `foreign_tools`. Qualquer arquivo novo além de `out.png` entra em `unexpected_files`.
   - **Prompts como dado, em YAML:**
     - `data/prompts/edit.en.yaml` (L1, L2, L6, L7 e as palavras de força), `data/rules/preservation.yaml` (L3) e `data/prompts/agy-task.en.yaml` (a tarefa, com `$prompt` e `$aspect`);
     - a composição usa `string.Template` da biblioteca padrão, sem Jinja2;
     - o rascunho de texto é o da seção 8.2 do brief;
     - o brief (seção 13.1) passa a citar `edit.en.yaml` no lugar de `edit.en.j2`.

     A lista de frases proibidas vale para o texto que vem do look (L4), não para as camadas fixas, que dizem justamente o que não pode mudar. Isso corrige a análise. A guarda de nomes vale para todo texto de prompt.
   - **Vocabulário `numeric` (E3):** um tradutor dos números do `LookSpec` em frases curtas em inglês, só para o E3. A variante com nomes genéricos de filme fica para a `GLW-003`, junto do vocabulário.
   - **E4 e E7** dependem das imagens de estilo e da transferência da F3. Ficam definidos com `requires`, e o executor recusa rodá-los até a dependência existir.
   - **Seleção das fotos:** rodízio pelos enquadramentos, em ordem de id, até o limite. Se houver foto abaixo de 1024 px no lado maior, uma delas entra. `--photos` aceita ids explícitos.
   - **Alinhamento:**
     - a saída é redimensionada para o tamanho da cópia de envio, e as duas são reduzidas a no máximo 1024 px;
     - o ECC usa `MOTION_AFFINE` sobre a magnitude do gradiente normalizada, em pirâmide de 3 níveis, com até 200 iterações e epsilon de 1e-6;
     - a matriz se decompõe em escala (média das normas das colunas), rotação e translação, e a translação se mede em porcentagem do lado.

     O enquadramento passa com translação de até 1%, escala entre 0,98 e 1,02 e rotação de até 1° (seção 9.1 do brief).
   - **Cor:** sRGB para Lab D65 e CIEDE2000 vetorizados em numpy, só nos pixels válidos depois do alinhamento.
   - **Estrutura:** SSIM de gradiente, com janela gaussiana de 11 px e sigma de 1,5, nos pixels válidos.
   - **Rosto:**
     - o MediaPipe Face Landmarker em modo IMAGE, com até 4 rostos e blendshapes;
     - rostos pareados pelo centro mais próximo;
     - erro médio dos 478 landmarks dividido pela distância entre os cantos externos dos olhos (landmarks 33 e 263);
     - diferença máxima dos 52 blendshapes.

     O modelo vem da URL oficial em `huggingface.co/litert-community/MediaPipe-FaceLandmarker` (Apache-2.0, 3,76 MB), com o SHA-256 fixado no código. O hash é calculado na geração a partir do arquivo oficial, baixado com o ok do usuário.
   - **Dependências** (licenças conferidas em 2026-12-02):
     - `numpy` (BSD-3);
     - `mediapipe` 1.2.3 (Apache-2.0; roda `py3-none` para macOS arm64; traz `opencv-contrib-python`, Apache-2.0, com FFmpeg LGPL nas rodas, e `matplotlib`);
     - `pillow` (MIT-CMU);
     - `pi-heif` (BSD-3, com libheif e libde265 em LGPLv3 nas rodas, só decodifica).

     O `opencv-python-headless` fica de fora, para não haver dois módulos `cv2`. O `pillow-heif` fica de fora porque as rodas dele saem em GPLv2 (x265), e a gravação em HEIC é da F3.
   - **Tipos:** o MediaPipe não traz tipos. Um stub mínimo em `typings/mediapipe/`, só com o que o código usa, mantém o pyright estrito sem `Any` nem `type: ignore`.
   - **Pastas:**
     - conjunto de avaliação: `GLOWLY_EVAL_DIR`, ou `~/Pictures/Glowly Eval`;
     - rodadas: `GLOWLY_LAB_DIR`, ou `~/Pictures/Glowly Lab`;
     - cache: `GLOWLY_CACHE_DIR`, ou `~/Library/Caches/Glowly` no macOS e `$XDG_CACHE_HOME/glowly` nos outros sistemas;
     - estado: `GLOWLY_STATE_DIR`, ou `~/Library/Application Support/Glowly` e `$XDG_STATE_HOME/glowly`;
     - `agy`: `GLOWLY_AGY`, ou o PATH.
   - **Resultados:** `e9.csv`, com uma linha por tarefa e colunas fixas, e `e9.md`, com cabeçalho (experimento, rodada, data, versões), tabela de critérios (critério, limiar, fatia exigida, fatia medida, passa ou não), veredito e tabela por tarefa. Cada rodada sobrescreve os dois arquivos do experimento, e a história fica no git.
   - **Veredito:**
     - `serves` quando todo critério bloqueante atinge a fatia exigida;
     - `fails` quando algum não atinge;
     - `inconclusive` quando menos de dois terços das tarefas planejadas terminaram com estado `ok`, ou seja, menos de 8 de 12 no E9.

     Tarefas `safety_blocked` saem do denominador e aparecem contadas.
3. **Tratamento de erros:**
   - **Ingredientes faltando** (`agy` ausente ou sem login, conjunto vazio ou inválido, modelo de rosto ausente, cota insuficiente): o preflight e o `run` param com a mensagem e o que resolve, código 1.
   - **Uso errado** (experimento desconhecido, id de foto inexistente, caminho inexistente): código 2.
   - **Erro dentro de uma tarefa:** não derruba a rodada. A tarefa fica com o estado e a mensagem, e a rodada segue. A exceção é `quota_exhausted`, que encerra a rodada no ato e grava o resultado parcial.
   - **Bloqueio de segurança e cota esgotada** nunca geram nova tentativa.
   - **Saídas do `agy`:** o relato é cortado em 4 MiB, e imagem de saída acima de 50 MB ou de 100 megapixels é recusada.
   - **Mensagens:** nenhum stack trace sem `--debug`, e todo texto vindo do `agy` ou dos dados passa pelo `printable` e pelo `escape` do Rich.
4. **Riscos:**
   - O `-p` sem terminal pode descartar a saída ou travar (issue aberta no repositório do `agy`) → tempo máximo no processo e no `--print-timeout`; o E9 registra.
   - A ferramenta de imagem pode só usar a foto como referência → o critério de edição alinhável reprova, e o ADR 0003 volta ao usuário.
   - O `agy` pode não conseguir salvar `out.png` sem um comando de shell negado → `no_output` em massa deixa o E9 `inconclusive` ou `fails`, e o canvas volta por `spdd-prompt-update`.
   - O MediaPipe pesa (`matplotlib`, `sounddevice`, OpenCV contrib) → aceitável numa ferramenta de visão; o import fica preguiçoso, só no código de rosto.
   - O hash do modelo pode mudar no servidor → `setup` recusa e apaga; trocar o hash exige commit.

## Structure

- **Criados:**
  - `src/glowly/models/labels.py`
  - `src/glowly/vision/__init__.py`, `image.py`, `color.py`, `align.py`, `metrics.py`, `faces.py`
  - `src/glowly/prompts/__init__.py`, `models.py`, `compose.py`
  - `src/glowly/providers/__init__.py`, `base.py`, `antigravity_cli.py`
  - `src/glowly/lab/__init__.py`, `evalset.py`, `quota.py`, `experiments.py`, `runner.py`, `results.py`, `setup.py`
  - `typings/mediapipe/` (stub mínimo)
  - `data/prompts/edit.en.yaml`, `data/prompts/agy-task.en.yaml`, `data/rules/preservation.yaml`, `data/schema/edit-prompt.schema.json`, `data/schema/agy-task.schema.json`, `data/schema/preservation.schema.json`
  - `lab/experiments/e2.yaml`, `e3.yaml`, `e4.yaml`, `e5.yaml`, `e7.yaml`, `e8.yaml`, `e9.yaml`; `lab/results/e9.md` e `e9.csv` (só depois da rodada real)
  - `tests/vision/`, `tests/prompts/`, `tests/providers/` (com `tests/fixtures/fake_agy.py`), `tests/lab/`, mais casos em `tests/test_cli.py` e um `tests/conftest.py` que recusa sockets
  - `docs/lab.md` (guia do laboratório, em pt-BR), `docs/adr/0008-run-the-model-lab-isolated-with-pre-registered-criteria.md`, `docs/adr/0009-…` (veredito do E9, depois da rodada), `docs/evidence/GLW-002/qa.md`
- **Alterados:**
  - `pyproject.toml`, `uv.lock`, `src/glowly/__init__.py` (`0.2.0`), `data/VERSION` (`0.2.0`)
  - `src/glowly/paths.py` (pastas e variáveis de ambiente)
  - `src/glowly/catalog/schema.py` (vários esquemas)
  - `src/glowly/cli.py` (grupo `lab`; `data validate` e `data schema` cobrindo os arquivos novos)
  - `scripts/verify.sh` (recusa imagem em `lab/`)
  - `docs/brief.md` (seção 13.1 com `edit.en.yaml`; seção 14 com `pi-heif` e `opencv-contrib-python`)
  - `docs/roadmap.md` (a F2 com duas mudanças e os IDs seguintes), `docs/backlog.md`, `docs/adr/README.md`, `docs/adr/0003-use-the-plan-quota-through-the-antigravity-cli.md` (só a linha "Mudança", com o resultado do E9)
  - `CHANGELOG.md`, `AGENTS.md` (comandos do laboratório), `spdd/README.md`
- **Dependências entre módulos:**
  - `vision` depende só de numpy, Pillow, pi-heif, OpenCV e MediaPipe;
  - `providers` depende só da biblioteca padrão;
  - `prompts` depende de `models` e `guard`;
  - `lab` depende de todos;
  - `cli` depende de `lab`.

## Operations

1. **Projeto e dependências:** acrescentar `numpy`, `mediapipe`, `pillow` e `pi-heif` às dependências; configurar `stubPath = "typings"` no pyright; subir a versão para `0.2.0` em `pyproject.toml` e `src/glowly/__init__.py`; escrever o stub mínimo de `mediapipe` (FaceLandmarker, FaceLandmarkerOptions, BaseOptions, RunningMode, Image, ImageFormat, os resultados de landmarks e blendshapes). Verificação: `uv sync` e `uv run python -c "import cv2, mediapipe, numpy, PIL, pi_heif"`, depois `uv run pyright`.
2. **Pastas:** em `paths.py`, `eval_dir()`, `lab_dir()`, `cache_dir()` e `state_dir()`, cada uma com a variável de ambiente e o padrão do Approach, e `agy_path() -> Path | None` (`GLOWLY_AGY`, depois o PATH). Depende de: 1. Verificação: `uv run pytest tests/test_paths.py`.
3. [P] **Rótulos e conjunto:** `models/labels.py` com `Labels` (`extra="forbid"`, `frozen`, `people` de 0 a 20, `notes` até 200 caracteres sem caracteres de controle, a regra `people > 0` exige `consent: written`). `lab/evalset.py` com `EvalPhoto`, mais:
   - `load_eval_set(folder) -> tuple[list[EvalPhoto], list[ValidationIssue]]`: subpastas no padrão `^\d{2}-[a-z_]+-[a-z_]+$`, exatamente uma foto (`photo.jpg`, `.jpeg`, `.png`, `.heic`, `.heif`, `.tif`, `.tiff` ou `.webp`) e um `labels.yaml` lido por `read_yaml`, ignorando ocultos;
   - `select_photos(photos, limit, prefer_small) -> list[EvalPhoto]`: rodízio por enquadramento, em ordem de id.

   Depende de: 2. Cobre: conjunto válido, pasta fora do padrão, consentimento, foto ausente ou duplicada.
4. [P] **Imagem e cópia de envio:** `vision/image.py` com:
   - `load_image(path) -> NDArray[float32]` (orientação EXIF, ICC convertido para sRGB pelo `ImageCms`, HEIC pelo `pi-heif`, recusa acima de 100 megapixels, valores de 0 a 1);
   - `make_send_copy(path, long_side, folder) -> SendCopy` (redução Lanczos sem ampliar, JPEG q95, sRGB, sem EXIF, ICC nem GPS, nome `photo.jpg`, SHA-256);
   - `save_png(image, path)`.

   Depende de: 1. Cobre: HEIC girado com P3, foto pequena, foto grande demais.
5. [P] **Cor:** `vision/color.py` com `srgb_to_lab(image) -> NDArray`, `delta_e2000(lab_a, lab_b) -> NDArray` e `mean_delta_e(a, b, mask) -> float`. Depende de: 1. Cobre: pares de referência do CIEDE2000, imagens iguais.
6. [P] **Alinhamento:** `vision/align.py` com:
   - `Alignment`;
   - `align(reference, moving) -> tuple[Alignment, NDArray]`, que devolve a transformação e a matriz 2 × 3;
   - `warp(moving, matrix, size) -> tuple[NDArray, NDArray[bool]]`, que devolve a imagem alinhada e a máscara de pixels válidos;
   - `frame_ok(alignment) -> bool`, com os limites do Approach.

   O ECC que não converge devolve `converged = False`, sem exceção. Depende de: 1. Cobre: deslocamento, escala e rotação conhecidos com outra grade; imagem sem relação.
7. [P] **Rostos e modelo:** `vision/faces.py` com:
   - `Face` (478 × 2 landmarks em pixels, 52 blendshapes);
   - `FaceDetector`, que importa o MediaPipe só ao ser criado e lê o modelo do cache;
   - `detect(image) -> list[Face]`;
   - `compare_faces(original, edited) -> FaceMetrics`.

   `lab/setup.py` com `FACE_MODEL_URL`, `FACE_MODEL_SHA256` e `install_face_model(cache, download) -> Path`, que baixa para um arquivo temporário, confere o hash, move ou apaga. Depende de: 1, 2. Cobre: rostos iguais, deslocados em 1%, nenhum rosto, hash errado.
8. **Estrutura e proporção:** `vision/metrics.py` com `gradient_ssim(a, b, mask) -> float`, `aspect_delta_pct(send_size, out_size) -> float` e `measure(send, out, faces) -> TaskMetrics`. A função `measure` junta o alinhamento, o ΔE, o SSIM, a proporção, o tamanho e os rostos. Depende de: 4, 5, 6, 7. Cobre: imagem com outra grade, imagens sem relação.
9. **Prompts como dado:** os três arquivos de dados com o rascunho da seção 8.2 do brief. `prompts/models.py` com `EditPrompt`, `Preservation` e `AgyTask`, mais os enums de `PromptOptions`. `prompts/compose.py` com:
   - `look_text(look, vocabulary) -> str`;
   - `compose_prompt(edit, preservation, look, options) -> str`, que recusa frase proibida no texto do look;
   - `render_task(task, prompt, aspect_hint) -> str`;
   - `load_prompts(data_dir) -> tuple[Prompts | None, list[ValidationIssue]]`.

   `catalog/schema.py` passa a gerar e conferir os quatro esquemas. O `glowly data validate` carrega os prompts e aplica a guarda de nomes neles. `data/VERSION` vai para `0.2.0`. Depende de: 1. Cobre: ordem das camadas, posições, formato JSON, vocabulário numérico, frase proibida, nome da lista, campo desconhecido, esquemas.
10. [P] **Livro de cota:** `lab/quota.py` com `QuotaLedger(path, limit)`:
    - `used_today() -> int`;
    - `remaining() -> int`;
    - `reserve(count) -> bool`, que grava antes de cada tarefa e usa o dia local.

    O arquivo é JSON em `state_dir()/quota.json`, com uma lista de datas e contagens e gravação atômica. Depende de: 2. Cobre: teto, virada do dia.
11. [P] **Provedor `antigravity-cli`:** `providers/base.py` com `ProviderStatus` e `EditResult`. `providers/antigravity_cli.py` com:
    - `agy_status(agy) -> AgyStatus`: `--version` e `models`, 20 s cada;
    - `run_edit(agy, send_copy, task_text, timeout) -> EditResult`: pasta temporária nova com `photo.jpg`; os argumentos do Approach; `subprocess` com lista de argumentos, sem shell, em sessão própria; encerramento do grupo de processos no tempo máximo; relato `stream-json` cortado em 4 MiB e lido evento por evento; classificação; ferramentas e arquivos novos; cópia de `out.png` e do relato para a pasta da tarefa; remoção da pasta temporária.

    `tests/fixtures/fake_agy.py` imita o `agy` nos modos `ok`, `drift`, `quota`, `safety`, `shell`, `extra-file`, `no-output`, `hang`, `huge-stdout` e `logged-out`, escolhidos por variável de ambiente. Depende de: 1. Cobre: todos os estados e os argumentos proibidos.
12. **Experimentos:** `lab/experiments.py` com `Experiment`, `Variant`, `Criterion` e `PhotoSelection` (`extra="forbid"`), mais:
    - `load_experiments(folder) -> tuple[list[Experiment], list[ValidationIssue]]`;
    - `status(experiment, results_dir) -> str`.

    Os sete YAML em `lab/experiments/`:
    - `e9`: 6 fotos em rodízio com uma pequena; looks `umbrella` e `neon`; 1 variante (2048 px, `start`, `prose`, `descriptive`, `moderate`, com `aspect_hint`); 1 repetição; os critérios bloqueantes e informativos da análise;
    - `e2`: posições × formatos;
    - `e3`: `descriptive` × `numeric`;
    - `e5`: 1024 × 2048 × 3072;
    - `e8`: com e sem `aspect_hint`;
    - `e4` e `e7`: com `requires`.

    Todos, menos o `e9`, ficam com `after: [e9]`. Depende de: 9. Cobre: `glowly lab list`, definição inválida.
13. **Executor e resultados:** `lab/runner.py` com:
    - `plan_run(experiment, photos, catalog, prompts) -> RunPlan`;
    - `execute(plan, agy, ledger, folder, dry_run, on_task) -> RunRecord`: cópia de envio, texto da tarefa, reserva da cota, chamada, alinhamento e métricas, `metrics.json` por tarefa, parada em `quota_exhausted`.

    `lab/results.py` com:
    - `evaluate(experiment, records, planned) -> tuple[Verdict, list[CriterionResult]]`;
    - `write_results(experiment, run, results_dir)`, que grava o Markdown e o CSV só com ids e métricas.

    Depende de: 3, 4, 7, 8, 10, 11, 12. Cobre: plano do E9, dry run, rodada `serves`, `fails` com deslocamento, `inconclusive` com cota, resultado sem caminho nem imagem.
14. **CLI:** grupo `glowly lab` em `cli.py`:
    - `preflight`: tabela do `agy`, do conjunto, do modelo de rosto, da pasta de rodadas e da cota de hoje;
    - `setup [--yes]`: mostra a URL e o tamanho, pede confirmação e instala o modelo;
    - `list`;
    - `run <experiment> [--photos id,…] [--yes] [--dry-run] [--daily-limit N]`: confirmação `Run N agy tasks on your plan quota? [y/N]`, progresso por tarefa, regra `after`, `requires`;
    - `compare <original> <edited>`.

    Os códigos de saída e o texto saem pelo `printable` e pelo `escape`. Depende de: 13. Verificação: `uv run glowly lab --help` e os casos da CLI em `tests/test_cli.py`.
15. **Verificação do repositório:** `scripts/verify.sh --quick` ganha o passo `lab`, que falha se `git ls-files lab` listar `.jpg`, `.jpeg`, `.png`, `.heic`, `.heif`, `.tif`, `.tiff`, `.webp`, `.gif` ou `.bmp`. O `tests/conftest.py` recusa a criação de sockets em todo teste. Depende de: 14. Verificação: `scripts/verify.sh --full`.
16. **Documentos:**
    - `docs/lab.md`, em pt-BR: instalar e entrar no `agy`, juntar as 6 fotos do E9, `glowly lab preflight`, `setup` e `run e9`, onde ficam as rodadas, o que entra no repositório;
    - a seção 13.1 e a 14 do brief;
    - o roadmap (a F2 com `GLW-002` e `GLW-003`, as fases 3 a 7 com `GLW-004` a `GLW-008`);
    - o backlog;
    - o ADR 0008 Aceito, com a linha no índice;
    - `AGENTS.md`, com os comandos do laboratório e as variáveis de ambiente;
    - `CHANGELOG.md` (`Unreleased`);
    - `spdd/README.md`.

    Depende de: 15. Verificação: `scripts/verify.sh --full` e `glowly guard scan`.
17. **Rodada do E9 e ADR 0009:** com o `agy` instalado e logado e pelo menos 6 fotos em `~/Pictures/Glowly Eval/`, o que é ação do usuário:
    - rodar `glowly lab preflight`;
    - rodar `glowly lab setup`, com o ok do usuário para o download;
    - rodar `glowly lab run e9`, com a confirmação do usuário para as 12 tarefas;
    - commitar `lab/results/e9.md` e `e9.csv`;
    - escrever o ADR 0009 com o veredito, os números, o modelo e as ferramentas observadas, a forma real do relato do `agy`, o tempo e a cota por tarefa;
    - atualizar a linha "Mudança" do ADR 0003.

    Com `fails`, parar e levar o ADR 0003 ao usuário antes do PR. Com `inconclusive`, relatar e pedir a decisão. Depende de: 16. Cobre: a rodada real do E9.

## Norms

- **Constituição, regras 1 a 11:**
  - código, mensagens, prompts e resultados em inglês, e guias, ADRs e SPDD em pt-BR;
  - nenhum nome de artista;
  - identidade intocável: nada desta fase entrega imagem a uma pessoa, só mede;
  - sempre a cota do plano, pelo `agy` oficial sem modificação;
  - privado por padrão;
  - gosto é dado: prompts e critérios em YAML;
  - medir antes de decidir;
  - zero comentários e zero avisos;
  - teste para toda lógica nova;
  - licenças conferidas;
  - `verify.sh`;
  - SemVer e `CHANGELOG.md`.
- **Tipos:** toda função com tipos; imagens como `NDArray[np.float32]` em sRGB de 0 a 1, no formato altura × largura × 3; nenhum `Any` nem `type: ignore`; o que falta ao MediaPipe vai no stub de `typings/`.
- **Dados:** YAML só por `read_yaml` (`safe_load`, 64 KiB); todo modelo com `extra="forbid"` e `frozen`; definições de experimento validadas antes de qualquer gasto.
- **Processos:** `subprocess` sempre com lista de argumentos e sem shell; tempo máximo em todo processo externo; nenhum processo herda um arquivo aberto do Glowly.
- **Saída:** todo texto do `agy`, dos dados ou de caminho passa por `printable` e `escape`; progresso em uma linha por tarefa; tabelas Rich; nenhum stack trace sem `--debug`.
- **Testes:** um `agy` falso e imagens sintéticas geradas no teste, com nenhuma imagem binária versionada em `tests/`; um fixture recusa sockets; nenhum teste depende do `agy` real, do modelo do MediaPipe nem de fotos.
- **Determinismo:** mesma entrada, mesmo prompt e mesmo plano; CSV com colunas e ordem fixas; números com 4 casas no CSV e 2 no Markdown.
- **Git:** o trabalho fica na `feature/model-lab`, saída da `development`. Cada commit traz `Canvas: spdd/prompt/GLW-002-202612020005-[Feat]-lab-pipeline-and-e9.md`. A análise e este canvas entram no primeiro commit de código, e o PR da fase vai para a `development`.

## Safeguards

- **Funcional:**
  - o E9 aplica os critérios exatos registrados em `lab/experiments/e9.yaml`, com 12 tarefas e teto de 20 por dia;
  - nenhuma rodada real de E2 a E8 nesta mudança;
  - nenhuma nova tentativa depois de `quota_exhausted` ou `safety_blocked`;
  - toda tarefa parte da cópia de envio do original, nunca de uma saída;
  - um veredito `fails` para a mudança antes do PR.
- **Desempenho:**
  - o trabalho local por tarefa (cópia, alinhamento e métricas, sem o tempo do `agy`) fica abaixo de 5 s com 2048 px num Mac com Apple Silicon;
  - `glowly lab preflight` termina em até 45 s, com cada chamada ao `agy` limitada a 20 s;
  - `glowly data validate` continua abaixo de 2 s.
- **Segurança e privacidade:**
  - só a cópia de envio (reduzida, sem metadados, `photo.jpg`) sai da máquina;
  - nunca entram `--dangerously-skip-permissions`, `--add-dir` nem `--model`;
  - o Glowly nunca lê nem escreve `~/.gemini/antigravity-cli/` nem o Keychain;
  - a pasta da tarefa é nova e apagada no fim;
  - ferramenta estranha ou arquivo inesperado reprova a tarefa;
  - o relato do `agy` é limitado a 4 MiB e a imagem a 100 megapixels;
  - nenhuma imagem é rastreada em `lab/`, e os resultados não trazem caminho;
  - pasta do conjunto fora do padrão não entra;
  - rede só no `glowly lab setup` (URL fixa, SHA-256 fixo, com confirmação) e dentro do próprio `agy`;
  - sem telemetria.
- **Integração e compatibilidade:**
  - `data/VERSION` vai para `0.2.0`;
  - o esquema do look não muda;
  - os três esquemas novos são contrato público a partir de `0.2.0`;
  - os comandos da F1 continuam com o mesmo comportamento, e `data validate` e `data schema` passam a cobrir os arquivos novos.

  Nenhuma **QUEBRA**: só mudam os IDs planejados das fases 3 a 7 no roadmap, que ainda não existem.
- **Fora do escopo:**
  - segmentação de cabelo, pele e roupa;
  - transferência por grade bilateral, LUT, CDL e motor paramétrico;
  - novas tentativas e camada L8;
  - entendimento da cena e camada L5;
  - vocabulário da F4 e variante de nomes de filme;
  - imagens de estilo;
  - `glowly edit` e `glowly eval`;
  - servidor MCP;
  - provedores `gemini-api` e `vertex`, e os experimentos E1, E6 e E10;
  - corridas de E2 a E8;
  - gravação em HEIC;
  - GitHub Actions;
  - app de desktop.
