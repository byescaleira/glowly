# Motor de cor e checagem: `parametric`, `faithful` e `lut`, checagem em duas escalas, novas tentativas, fallback e saída

## Requirements

O Glowly já mede o modelo, mas ainda não transforma uma foto e um look numa imagem final. O E9 mostrou que a saída do modelo tem 1200 px no lado maior e textura redesenhada. Ela não serve como entrega, só como fonte de luz e cor para o original ([ADR 0002](../../docs/adr/0002-transfer-light-and-color-onto-the-original.md)). Esta mudança constrói:
- o motor paramétrico, que aplica o look sem IA e sem cota;
- a transferência fiel por grade bilateral e a versão global por LUT 3D e ASC CDL;
- a checagem da saída do modelo na escala da transferência e a do resultado no detalhe ([ADR 0010](../../docs/adr/0010-check-the-model-output-at-the-transfer-scale.md));
- as novas tentativas e o fallback, sobre um gerador trocável;
- a gravação no formato, no perfil e com os metadados do original, com os arquivos ao lado ([ADR 0011](../../docs/adr/0011-write-the-output-like-the-original-and-mark-ai-edits.md));
- o `glowly edit`, que roda tudo isso sem gastar cota.

Por decisão do usuário em 2026-12-02 (parada 1 da [análise](../analysis/GLW-003-202612020854-[Analysis]-color-engine-and-checks.md)):
- é uma mudança só;
- cada foto tem até 3 tentativas de geração;
- uma HEIC volta HEIC pelo macOS.

Nenhuma imagem é gerada no Nano Banana: a geração real liga na F5. Ficam de fora:
- o modo `generative`;
- da F4: entendimento da cena, `auto`, compatibilidade física da luz, vocabulário e referências;
- as imagens de estilo e o lote;
- da F5: pasta de job, cache, provedor de produção, teto de cota e nota de like;
- o app (F6).

Definição de pronto:

- **Given** o repositório **When** se roda `uv run glowly --version` e `uv run glowly data validate` **Then** as saídas são `glowly 0.3.0` e `32 looks valid, data 0.3.0`, código 0.
- **Given** `data/rules/engine.yaml`, `data/rules/qc.yaml`, `data/rules/retry.yaml` e o `data/prompts/edit.en.yaml` com as frases de correção **When** se roda `glowly data validate` **Then** todos validam, código 0. Os casos de erro:
  - um campo desconhecido em `qc.yaml` dá uma mensagem com `rules/qc.yaml` e `unknown field`, código 1;
  - `max_attempts: 4` em `retry.yaml` dá uma mensagem com o arquivo e o campo, código 1 (faixa de 1 a 3);
  - um nome da lista de hashes numa frase de correção dá `possible artist name`, sem o nome, código 1.
- **Given** o modelo **When** se roda `glowly data schema --check` **Then** os esquemas `look`, `edit-prompt`, `agy-task`, `preservation`, `engine`, `qc` e `retry` em `data/schema/` conferem, código 0. Um desatualizado sai com código 1.
- **Given** o branco e o vermelho do sRGB **When** se convertem para Oklab **Then** saem (1, 0, 0) e (0,627955; 0,224863; 0,125846), com erro de até 1e-5.
- **Given** o vermelho do Display P3 **When** se converte para Oklab **Then** sai (0,6485; 0,2620; 0,1450), com erro de até 1e-3, e a volta Oklab → P3 linear erra no máximo 1e-5.
- **Given** um PNG de 64 × 48 com o perfil sRGB e outro com o perfil Display P3 do sistema **When** se lê para a imagem de trabalho e se grava de volta no perfil do original, sem edição **Then** os valores de 8 bits voltam com diferença máxima de 1. Os outros casos de leitura:
  - um TIFF RGB de 16 bits é lido em 16 bits, com erro de até 1/65535 por canal, e gravado com 16 bits por amostra;
  - um JPEG sem perfil é tratado como sRGB;
  - um perfil de tabela (um JPEG CMYK gerado no teste) passa pelo `ImageCms`, e a saída sai em sRGB, com `profile converted to sRGB` no relatório.
- **Given** uma rampa com L do Oklab uniforme de 0 a 1 **When** se medem os scopes **Then** saem, com erro de até 0,01:
  - ponto preto 0,01;
  - ponto branco 0,99;
  - contraste 0,90;
  - inclinação dos meios-tons 1,00.

  **Given** sombras tingidas no matiz 200° com croma 0,05 **Then** o balanço das sombras sai com matiz entre 195° e 205° e força entre 0,045 e 0,055.
- **Given** o look `umbrella` e a intensidade 0 **When** o motor paramétrico renderiza **Then** a imagem final é igual ao original, com diferença máxima de 1e-6.
- **Given** uma foto sintética sem tinta, com ponto preto 0,02, ponto branco 0,97 e contraste 0,80, e o look `umbrella` na intensidade 1 **When** o motor renderiza **Then** os scopes do resultado antes da textura mostram:
  - ponto preto 0,05 ± 0,01;
  - ponto branco 0,94 ± 0,01;
  - contraste 0,45 ± 0,02;
  - balanço das sombras com matiz 330° ± 10° e força 0,04 ± 0,01.

  **Given** a intensidade 0,7 **Then** cada um desses números fica a 70% do caminho entre a foto e o look, com erro de até 0,02.
- **Given** uma foto de croma uniforme no centro da banda verde e o look `umbrella` (saturação 0,7; verde 0,6) na intensidade 1 **When** o motor renderiza **Then** o croma médio vira 0,42 do original, ± 0,03.
- **Given** um look com ponto preto 0,25 numa foto com ponto preto 0 **When** o motor renderiza **Then** o deslocamento fica limitado a 0,15, e a curva tonal continua estritamente crescente. **Given** a mesma foto, o mesmo look e a mesma intensidade duas vezes **Then** os pixels do resultado são idênticos: o grão usa uma semente tirada do SHA-256 dos pixels e do codinome.
- **Given** os 32 looks na intensidade 1 sobre a cena sintética de retrato, com o detector de rostos e o segmentador falsos **When** se roda a checagem final **Then** 32 de 32 passam na estrutura, nos rostos e nas regiões.
- **Given** o look `umbrella` (grão 0,35, tamanho 0,4) **When** a checagem final compara o resultado com o original **Then** a estrutura passa. **Given** o mesmo resultado com um bloco de 5% da área deslocado em 20 px **Then** a estrutura reprova.
- **Given** a cena sintética de retrato em 4032 × 3024 e a versão dela no formato do E9 (grade local conhecida, reduzida a 1200 × 900 e com a textura trocada) **When** se mede o SSIM de gradiente entre as duas, na escala fina **Then** ele fica entre 0,14 e 0,33, como no E9.
- **Given** essa saída no formato do E9 e a intensidade 0,7 **When** o modo `faithful` roda **Then**:
  - o ΔE2000 médio entre o resultado e a saída do modelo, na escala da transferência (os dois em 256 px, suavizados em 1 px) e nos pixels válidos, é de no máximo 4 (critério 3 da 1.0);
  - o ΔE2000 médio entre o resultado e o original com a grade verdadeira aplicada em resolução cheia é de no máximo 2;
  - o SSIM de gradiente entre o resultado e o original, na escala fina, é de pelo menos 0,95.

  **Given** a intensidade 0 **Then** o resultado é o original, com diferença máxima de 1e-6. **Given** a intensidade 1,0 **Then** a mudança em Oklab é 1/0,7 da mudança na intensidade 0,7, limitada a 1,5 vez.
- **Given** um degrau de luminância com uma grade diferente de cada lado **When** a grade ajustada em 1200 px é aplicada em 4032 px **Then** o erro em L, a até 8 px da borda, fica abaixo de 0,02.
- **Given** uma saída cuja roupa ganhou um desvio de matiz de 40° além da grade (ΔE extra acima de 8) **When** a checagem e a transferência rodam **Then**:
  - a roupa sai da máscara, com `clothes` entre as falhas regionais;
  - ela recebe a transformação global;
  - ela fica a no máximo ΔE2000 1 do original com essa transformação global.
- **Given** uma saída com um disco novo de 2% da área **When** a checagem roda **Then** ela acha uma mancha nova acima de 0,5%, tira os pixels da máscara e registra `objects`. No resultado, os pixels do disco vêm do original, com a grade das células vizinhas.
- **Given** o detector falso com os landmarks da saída deslocados em 5% da distância interocular **When** a checagem roda **Then** o rosto falha (`face`, erro 0,05 acima de 0,03) e sai da máscara. **Given** um deslocamento de 1% **Then** o rosto passa.
- **Given** uma saída deslocada em 5% do lado **When** a checagem roda **Then** a falha global é `frame`, sem nenhum pixel válido. **Given** uma saída com 50% dos pixels reprovados **Then** a falha global é `low_valid`, com a fatia válida de 0,50.
- **Given** uma saída igual ao original passado por um CDL conhecido, sem textura trocada **When** o modo `lut` ajusta **Then**:
  - o CDL verdadeiro: slope 1,10, 0,95 e 0,90; offset 0,02, 0 e −0,01; power 0,90, 1,00 e 1,10; saturação 0,8;
  - cada parâmetro ajustado fica a até 0,02 do verdadeiro;
  - o resultado da LUT fica a um ΔE2000 médio de no máximo 1 da saída;
  - o `look.cube` traz `LUT_3D_SIZE 33`, `DOMAIN_MIN 0 0 0`, `DOMAIN_MAX 1 1 1` e 35.937 linhas de valores, com o vermelho variando mais rápido;
  - o `look.cdl` é XML no namespace `urn:ASC:CDL:v1.2`, com `SOPNode` (`Slope`, `Offset`, `Power`) e `SatNode` (`Saturation`).
- **Given** todos os pixels válidos de uma cor só, de modo que o ajuste da grade não tem posto cheio **When** o `faithful` roda **Then** a transferência cai para a `lut`, com `grid ill-conditioned; used the global LUT` no relatório.
- **Given** um resultado cuja pele ficou no ângulo 140° do vetorscópio (Rec. 709) **When** a checagem final roda **Then** a pele volta para no máximo 133°, com `skin corrected` no relatório. **Given** a pele em 125° **Then** nada muda.
- **Given** um resultado com 3% de pixels estourados novos (luma Rec. 709 ≥ 0,996) **When** a checagem final roda **Then** o rolloff baixa a fatia para no máximo 1%, com `highlights corrected` no relatório.
- **Given** um resultado a ΔE2000 6 da saída do modelo **When** a checagem final roda **Then** ele é entregue com o aviso `look is 6.0 ΔE from the model output (limit 4)`.
- **Given** um resultado com a estrutura reprovada (um bloco deslocado, simulando um bug) **When** o `glowly edit` roda **Then** nenhuma imagem editada é gravada, o `report.json` diz `structure_failed`, e a saída diz `the edit failed the identity check; nothing was written and the original is untouched`, código 1.
- **Given** um gerador falso cuja primeira saída se desloca 5% e a segunda não **When** o pipeline roda no `faithful` com `max_attempts` 3 **Then**:
  - saem 2 tentativas;
  - o segundo prompt traz `Do not crop, zoom, pad or reframe the photograph.` logo depois da camada de saída (L6);
  - o modo entregue é `faithful`.
- **Given** um gerador que sempre se desloca **When** o pipeline roda **Then** saem 3 tentativas, e o fallback é `parametric`, com `all 3 attempts changed the framing`. **Given** um gerador com 50% de pixels válidos nas 3 tentativas **Then**:
  - cada nova tentativa pede a força um degrau abaixo (`moderate` → `subtle`);
  - o fallback é `lut`, sobre os pixels válidos da tentativa com a maior fatia válida.
- **Given** a primeira tentativa com `low_valid` e a roupa reprovada **When** o pipeline pede a segunda **Then** o prompt traz a camada L8 `The previous attempt changed the clothes. Keep those regions exactly as in photo.jpg.`
- **Given** a primeira tentativa com `quota_exhausted`, `safety_blocked` ou `foreign_tool` **When** o pipeline decide **Then** não há segunda tentativa, e o fallback é `parametric`, com o motivo no relatório.
- **Given** a primeira chamada com `error` e a segunda `ok` **When** o pipeline conta as tentativas **Then** a tentativa conta uma vez só. **Given** duas chamadas seguidas com `error` **Then** a tentativa conta como falha.
- **Given** qualquer tentativa **When** o gerador é chamado **Then** ele recebe a cópia de envio feita do original, nunca uma saída anterior.
- **Given** o `agy` falso no modo `ok` **When** o `AgyGenerator` gera uma tentativa com correção **Then** o texto da tarefa traz o prompt com a L8, e o resultado é `ok` com a imagem. **Given** os modos `drift` e `quota` **Then** o pipeline faz a nova tentativa e cai para o `parametric`, respectivamente. Nenhum teste chama o `agy` real.
- **Given** um JPEG com o perfil Display P3, EXIF com `Model` igual a `ProbeCam` e orientação 6, e o relógio em 2026-12-02 **When** se roda `glowly edit foto.jpg --look umbrella` **Then** sai `foto-glowly-umbrella.jpg` em `<pasta de saída>/2026-12-02/`, com:
  - o tamanho do original já de pé;
  - JPEG q95 e o perfil Display P3;
  - o EXIF com `ProbeCam` e a orientação 1;
  - o XMP com `glowly:Look` igual a `umbrella` e `glowly:Mode` igual a `parametric`, sem `DigitalSourceType`.

  Ao lado ficam `foto-glowly-umbrella.report.json`, `foto-glowly-umbrella.cube`, `foto-glowly-umbrella.cdl` e `foto-glowly-umbrella-compare.jpg`, com até 2048 px no lado maior.
- **Given** o modo `faithful` **When** a saída é gravada **Then** o XMP traz `Iptc4xmpExt:DigitalSourceType` igual a `http://cv.iptc.org/newscodes/digitalsourcetype/compositeWithTrainedAlgorithmicMedia`, e a saída crua do modelo fica ao lado como `foto-glowly-umbrella-model.<ext>`, com a extensão do arquivo do modelo.
- **Given** o macOS com `/usr/bin/sips` e uma HEIC com o perfil Display P3, EXIF e XMP, gerada no próprio teste pelo `sips` **When** se grava a saída **Then** sai uma HEIC com o perfil, o EXIF e o XMP do Glowly. **Given** um sistema sem o `sips` **Then** sai JPEG q95, com `HEIC written as JPEG on this system` no relatório.
- **Given** um TIFF de 16 bits **When** se grava a saída **Then** sai um TIFF com 16 bits por amostra, com o perfil embutido no macOS, e com `EXIF and XMP are not copied into 16-bit TIFF yet` no relatório.
- **Given** um arquivo de saída que já existe com o mesmo nome **When** se grava **Then** o novo ganha `-2`, depois `-3`, e nenhum arquivo é sobrescrito. O SHA-256 do original é o mesmo antes e depois de toda edição.
- **Given** `--output-dir` sem permissão de escrita **When** se grava **Then** a saída vai para a pasta padrão, com o aviso `could not write to <nome da pasta>; saved to the default folder`, sem o caminho absoluto, que não pode ir para o relatório.
- **Given** um `report.json` **When** se lê **Then** ele traz:
  - as versões do Glowly e dos dados;
  - o look e a versão dele;
  - o modo pedido e o entregue;
  - a intensidade;
  - as tentativas, com o estado e as checagens de cada uma;
  - o fallback e o motivo;
  - os avisos e as correções.

  Ele cita só nomes de arquivo, nunca um caminho absoluto.
- **Given** `glowly edit nada.jpg --look umbrella` **When** o arquivo não existe **Then** a mensagem diz `nada.jpg does not exist`, código 2. Os outros erros de uso:
  - `--look foo` dá `unknown look 'foo'` com a sugestão, código 1, como no `glowly look`;
  - `--mode faithful` sem `--from-model` dá `faithful and lut need --from-model <file> in this version`, código 2;
  - `--intensity 1.5` sai com código 2.
- **Given** `--mode faithful --from-model out.jpg` sem os modelos de visão **When** o comando roda **Then** a mensagem diz `vision models missing; run glowly lab setup`, código 1. **Given** `--mode parametric` sem os modelos **Then** o resultado sai, e a saída e o relatório dizem `face and region checks skipped; run glowly lab setup`.
- **Given** `--from-model` com uma saída deslocada 5% **When** o comando roda **Then** não há nova tentativa, porque a saída já existe, e o fallback é `parametric`, código 0, com o aviso.
- **Given** `glowly lab setup` **When** a pergunta aparece **Then** ela mostra as duas URLs e os tamanhos (3.758.596 e 16.371.837 bytes) e instala os dois modelos. **Given** o segmentador baixado com o SHA-256 errado **Then** o arquivo é apagado e a mensagem diz `segmenter model checksum mismatch`, código 1. **Given** o `glowly lab preflight` **Then** a tabela traz a linha `segmenter model`.
- **Given** o repositório **When** se roda `scripts/verify.sh --quick` e `--full` **Then** os dois passam com zero avisos do ruff e do pyright. Os testes rodam sem rede, sem o `agy` real, sem os modelos do MediaPipe e sem foto de pessoa.
- **Given** os modelos de visão instalados, com o ok do usuário para baixar o segmentador, e as 6 fotos de `~/Pictures/Glowly Eval/` **When** se roda o `glowly edit` assim:
  - no `parametric`, com `umbrella` e com `neon`;
  - no `faithful`, com `--from-model` sobre uma saída simulada da própria foto (o look aplicado, a foto reduzida a 1200 px e a textura trocada), com os dois looks.

  **Then** 24 de 24 resultados passam na checagem final, e a HEIC volta HEIC. O `docs/evidence/GLW-003/qa.md` registra só métricas e tempos, sem imagem nem caminho.

## Entities

```mermaid
classDiagram
  class Source {
    str format
    int bit_depth
    bytes icc
    ProfileKind profile
    bytes exif
    int width
    int height
  }
  class Original {
    NDArray linear_p3
    Source source
    str sha256
  }
  class MatrixProfile {
    NDArray to_xyz_d65
    Curve red
    Curve green
    Curve blue
  }
  class Scopes {
    float black_point
    float white_point
    float contrast
    float midtone_slope
    RangeTint shadows
    RangeTint midtones
    RangeTint highlights
    float chroma
  }
  class Rules {
    EngineRules engine
    QcRules qc
    RetryRules retry
  }
  class Rendered {
    NDArray graded
    NDArray final
  }
  class BilateralGrid {
    int cells_x
    int cells_y
    int bins
    NDArray coefficients
    NDArray global_affine
  }
  class Lut3D {
    int size
    NDArray table
  }
  class Cdl {
    tuple slope
    tuple offset
    tuple power
    float saturation
  }
  class Regions {
    Mask hair
    Mask face_skin
    Mask body_skin
    Mask clothes
    Mask background
    Mask others
  }
  class RegionResult {
    Region region
    float iou
    float ssim
    float delta_e_extra
    bool passed
    bool guarded
  }
  class ModelCheck {
    Alignment alignment
    bool frame_ok
    float composition_ssim
    int blobs
    FaceMetrics faces
    list~RegionResult~ regions
    Mask valid
    Mask guarded
    float valid_share
    list~Failure~ failures
  }
  class FinalContext {
    FinalThresholds rules
    float skin_line_deg
    float grain_sigma
    Checkers checkers
    ModelReference reference
    float skin_feather
  }
  class FinalCheck {
    bool structure_ok
    dict~str,float~ structure
    FaceMetrics faces
    float look_delta_e
    bool skin_corrected
    bool highlights_corrected
    list~str~ warnings
    list~str~ skipped
  }
  class GenerationRequest {
    Path send_copy
    Degree degree
    str correction
    bool reframe
    int attempt
  }
  class GenerationResult {
    ProviderStatus status
    Path image
    str message
  }
  class Generator {
    <<protocol>>
    generate(GenerationRequest) GenerationResult
  }
  class AttemptRecord {
    int number
    ProviderStatus status
    ModelCheck check
    Degree degree
    str correction
    bool reframe
    int calls
    Path image
    str message
  }
  class Decision {
    DecisionKind kind
    Degree degree
    list~Failure~ failures
    bool reframe
    Mode mode
    int attempt
    str reason
  }
  class EditRequest {
    Path photo
    Look look
    Mode mode
    float intensity
    int max_attempts
  }
  class Services {
    Rules rules
    EditPrompt edit_prompt
    Generator generator
    FaceFinder detector
    RegionSegmenter segmenter
    Path workdir
  }
  class EditOutcome {
    EditRequest request
    Original original
    Mode delivered
    NDArray final
    list~AttemptRecord~ attempts
    FinalCheck final_check
    str fallback_reason
    list~str~ warnings
    Lut3D lut
    Cdl cdl
    Path model_output
  }
  class OutputPlan {
    Path folder
    Path default_folder
    datetime now
    Versions versions
    str platform
    Path sips
  }
  class OutputFiles {
    Path folder
    Path image
    Path report
    Path cube
    Path cdl
    Path compare
    Path model
  }
  Original --> Source
  Source ..> MatrixProfile
  ModelCheck "1" --> "*" RegionResult
  AttemptRecord --> ModelCheck
  Generator ..> GenerationRequest
  Generator ..> GenerationResult
  Services --> Rules
  Services --> Generator
  EditRequest --> EditOutcome
  EditOutcome --> Original
  EditOutcome "1" --> "*" AttemptRecord
  EditOutcome --> FinalCheck
  EditOutcome --> Lut3D
  EditOutcome --> Cdl
  OutputPlan ..> OutputFiles
```

- **Mode:** `parametric`, `faithful` e `lut`. **ProfileKind:** `matrix` (perfil de matriz lido pelo ICC) e `converted` (passou pelo `ImageCms` para sRGB). **Region:** `face`, `hair`, `clothes` e `body`. **Failure:** `frame`, `low_valid`, `face`, `hair`, `clothes`, `body` e `objects`; só `frame` e `low_valid` são globais. **DecisionKind:** `repeat` (repetir a mesma tentativa depois de um erro, sem contar), `retry`, `transfer` e `fallback`.
- **Source** e **Original** são a foto lida para o motor: pixels em Display P3 linear, float32, altura × largura × 3, sem cortar valores fora de 0 a 1. O `load_image` da F2 continua igual, em sRGB de 8 bits, para o alinhamento e as métricas.
- **EngineRules**, **QcRules** e **RetryRules** são os modelos de `data/rules/engine.yaml`, `qc.yaml` e `retry.yaml`, com `extra="forbid"` e `frozen`, como os looks.
- **EditPrompt** ganha os campos opcionais `correction` (a L8, com `$failures`), `reframe`, `objects` e `regions` (frase por região). Um `edit.en.yaml` da `0.2.0` continua válido.
- **ModelCheck** é o relatório 1 (P8), e **FinalCheck** é o relatório final (P11). **FinalContext** junta os limiares, a linha de pele, o borrão do grão, os detectores (**Checkers**) e a referência do modelo (**ModelReference**: saída alinhada, máscara válida, escala grossa). A LUT do `parametric` não fica em **Rendered**: a orquestração a assa (`bake_global`) a partir do `global_grade`.
- **EditRequest** não traz `--from-model` nem a pasta de saída: o `--from-model` vira o gerador `StoredOutput` nos **Services**, e a pasta vai no **OutputPlan** da gravação. **EditOutcome** traz o pedido e o original, para a gravação e o relatório.
- O `Look`, o `LookSpec`, o `EditResult`, o `Alignment`, o `FaceMetrics` e os experimentos não mudam.

## Approach

1. **Estratégia da solução:** a fase constrói o núcleo que leva uma foto e um look a uma imagem final, em três modos:
   - o `parametric` aplica o `LookSpec` direto;
   - o `faithful` aprende a luz e a cor de uma saída do modelo e as transfere para o original;
   - o `lut` faz a mesma transferência, só que global.

   As três peças compartilham o espaço de trabalho, o Oklab, os scopes e a camada de textura. A checagem trabalha em duas escalas: a saída do modelo é julgada na escala da grade, e o resultado é julgado contra o original no detalhe. A política de novas tentativas decide cada falha sobre um gerador trocável, que nesta fase é falso ou uma saída já guardada. A saída grava o resultado como o original. O `glowly edit` expõe tudo sem gastar cota.

2. **Decisões:**
   - **Escopo, tentativas e HEIC:** decididos pelo usuário na parada 1, em 2026-12-02. O padrão de `max_attempts` é 3, como o brief, e não 1. O `--from-model` força 1, porque a saída já existe.
   - **Checagem em duas escalas:** a saída do modelo é medida em 256 px no lado maior, pelo termo de contraste e estrutura do SSIM com piso de ruído, com os números do brief como valores iniciais. O resultado é medido contra o original no detalhe, com uma suavização do tamanho do grão. A alternativa descartada é manter a escala fina, que reprovaria todas as saídas do E9. ADR: [0010](../../docs/adr/0010-check-the-model-output-at-the-transfer-scale.md).
   - **Espaço de trabalho, leitura e gravação:** Display P3 linear em float32, gravado no formato e no perfil do original. A HEIC passa pelo `sips` do macOS, e os modos com IA levam o termo do IPTC. A alternativa descartada é o sRGB de 8 bits da F2, que corta a gama das fotos de iPhone. ADR: [0011](../../docs/adr/0011-write-the-output-like-the-original-and-mark-ai-edits.md).
     - Um perfil é de matriz quando tem as tags `rXYZ`, `gXYZ`, `bXYZ`, `rTRC`, `gTRC` e `bTRC`. As curvas podem ser `curv` (0 entradas: identidade; 1: gama em u8Fixed8; n: tabela de 16 bits interpolada) ou `para` (funções 0 a 4 da especificação ICC). As colorantes vêm em D50: a tag `chad` é invertida quando existe, e senão vale a adaptação de Bradford de D50 para D65.
     - Os outros perfis (tabela, CMYK, cinza) passam pelo `ImageCms` para sRGB, e uma foto sem perfil é sRGB.
     - O Display P3 linear vai para XYZ D65 pela matriz padrão das primárias P3 com branco D65.
     - O Oklab usa as matrizes da página de referência (atualizada em janeiro de 2021; código em domínio público ou MIT, [Oklab](https://bottosson.github.io/posts/oklab/)), a partir de XYZ D65.
     - Os valores de referência dos testes foram calculados com essas matrizes em 2026-12-02.
   - **Significado do `LookSpec` no motor** (veto da análise, sem objeção):
     - os números de tom (`black_point`, `white_point`, `contrast`, `midtone_slope`) e de balanço (`hue` e `strength` por faixa) são alvos medidos: o motor mede os mesmos números na foto e anda de um para o outro na proporção da intensidade;
     - `saturation`, as bandas (`sat`, `lum`) e a pele (`skin.sat`) são ganhos sobre o neutro 1,0, como o brief define na seção 4;
     - `skin.hue_offset_deg` desloca a pele em relação à linha de pele;
     - `light.intents` e `palette` não entram no motor: servem ao prompt e à pontuação da F4;
     - `key` é descritivo e não é aplicado à parte;
     - `highlight_rolloff` escolhe o joelho do ombro da curva: 0,95 em `hard`, 0,85 em `soft` e 0,75 em `very_soft`.
   - **Curva tonal:** uma curva cúbica monótona (Fritsch–Carlson) sobre o L do Oklab passa por pontos de controle:
     - p1 vai para o ponto preto, e p99 para o ponto branco;
     - p5 e p95 ficam simétricos em torno da mediana, a uma distância igual ao contraste;
     - p25 e p75 ficam a uma distância igual a 0,5 vez a inclinação dos meios-tons;
     - a mediana fica onde está, para não mudar a exposição.

     Cada alvo é interpolado pela intensidade, limitado a um deslocamento de 0,15, e os pontos mantêm uma folga mínima de 0,01 entre si. Os limites ficam em `engine.yaml`.
   - **Balanço:** pesos suaves por faixa de L (sombras abaixo de 0,40, altas luzes acima de 0,60, com rampas de 0,25 e os meios-tons no resto). Em cada faixa, o (a, b) anda pela intensidade do valor medido até o alvo `strength · (cos hue, sin hue)`. A força fica limitada a 0,15.
   - **Saturação e bandas:** o croma é multiplicado por `1 + i · (saturation − 1)` e pelo ganho da banda, também interpolado pela intensidade. As 8 bandas têm centros de matiz em Oklab (vermelho 25°, laranja 55°, amarelo 100°, verde 140°, aqua 190°, azul 250°, roxo 300°, magenta 340°, em `engine.yaml`) e pesos de cosseno elevado com meia largura de 40°. O `lum` da banda age em L, pesado pela banda e por `min(1, C / 0,05)`. O ganho total de croma fica limitado a 1,6.
   - **Pele no motor:** só com o segmentador. Dentro da máscara de pele, suavizada em 1% do lado maior, o matiz anda até a linha de pele mais o `hue_offset_deg`, e o croma é multiplicado por `skin.sat`, os dois pela intensidade. O ângulo de 123° do vetorscópio é levado ao matiz Oklab localmente, pela diferença de ângulo medida na própria pele.
   - **Textura**, sempre por último:
     - vinheta: L multiplicado por `1 − vignette · 0,35 · smoothstep(0,3, 1,0, r)`;
     - halation: as altas luzes acima de L 0,85, borradas em 1% do lado maior e somadas com um tom quente (matiz 40°), na proporção de `halation`;
     - grão: ruído gaussiano em L, com desvio `0,04 · amount`, borrado em `0,5 + 2 · size` px a cada 1000 px do lado maior e mais fraco em 50% abaixo de L 0,1.

     A semente vem do SHA-256 dos pixels e do codinome. A checagem final de estrutura suaviza as duas imagens com σ igual ao do grão antes de comparar.
   - **Grade bilateral:** implementação própria em numpy, a partir do artigo de Bilateral Guided Upsampling (2016) e da referência `google/bgu` (Apache-2.0, arquivada), como a seção 14 do brief. Os passos:
     1. O original é reduzido ao tamanho da saída do modelo (`INTER_AREA`), e as duas imagens vão para Oklab e são suavizadas com σ de 0,25 célula.
     2. Cada pixel válido entra nas células vizinhas com peso trilinear: 16 × 16 no espaço e 8 faixas de L.
     3. Cada célula resolve uma afim 3 × 4 de (L, a, b, 1) para (L', a', b') por mínimos quadrados, regularizada para a afim global com λ 0,1, por equações normais 4 × 4 empilhadas e resolvidas de uma vez. Uma célula sem amostras fica com a global.
     4. Os coeficientes passam por um borrão gaussiano de 2 células (`coefficient_blur`; era 1 no canvas aprovado e subiu na geração, com o ok do usuário, porque com 1 célula o SSIM do resultado contra o original ficava em 0,947, abaixo da meta de 0,95, e com 2 vai a 0,954).
     5. A aplicação no original em resolução cheia interpola os coeficientes de forma trilinear, com o próprio L do original como guia, em faixas de 512 linhas.

     A afim global sem posto cheio (`numpy.linalg.matrix_rank` < 4 nas amostras) é o "ajuste mal condicionado" do brief e cai para a `lut`.
   - **Ampliação:** o resultado é `original + k · (transformado − original)` em Oklab, com `k = intensidade / 0,7` e limite de 1,5. O 0,7 é a intensidade que a força `moderate` do prompt representa, em `engine.yaml`. Que isso supere um look forte pedido direto é a hipótese do E7, que saiu do plano. A F8 mede pelos likes.
   - **Guardas na transferência:** o cabelo e a roupa com ΔE extra acima de 8 recebem a afim global, com a máscara suavizada em 1% do lado maior. O ΔE extra é a média da diferença de matiz ΔH\*ab do CIELAB, nessa região, entre a saída e o original passado pela afim global ajustada nos pixels válidos fora do cabelo e da roupa. É o "desvio de matiz local contra a grade global" do brief. O ΔE2000 total, previsto antes, misturava a grade local legítima com a troca de cor: o cabelo de uma saída boa já chegava a 8,6. Ele foi trocado na geração, por `spdd-prompt-update` de 2026-12-02. A pele é corrigida na P11.
   - **LUT e CDL:**
     - a LUT de 33³ é ajustada no RGB codificado do original, nos pixels válidos: média ponderada das amostras em cada nó, nós vazios preenchidos pela afim global no RGB e suavização laplaciana com peso 0,1 em 20 iterações;
     - a aplicação é trilinear;
     - o CDL é ajustado por canal: busca do `power` de 0,5 a 2,0 em passos de 0,01, mínimos quadrados para `slope` e `offset` com a entrada limitada a 0 a 1, e a saturação por mínimos quadrados em torno do luma Rec. 709 (0,2126, 0,7152, 0,0722).

     O `.cube` segue a especificação de 2013 (vermelho mais rápido, 6 casas). O `.cdl` usa o `ColorDecisionList` do ASC CDL v1.2 ([formato](https://help.autodesk.com/cloudhelp/2025/ENU/Flame-ColourManagement/files/Autodesk-Colour-Management/Autodesk-CTF-File-Format-Version/Operator-Elements/GUID-8591FA2F-FC79-4C2A-8D46-64F6F43C17F9.html), [fórmula](https://en.wikipedia.org/wiki/ASC_CDL)). Os dois valem no RGB codificado do original, e o relatório diz o perfil em `lut_domain`. No `parametric`, a LUT é a parte global do render (tom, balanço, saturação e bandas), sem pele nem textura, e o CDL é ajustado sobre ela.
   - **Segmentação:** o MediaPipe selfie multiclass (256 × 256, classes 0 a 5: fundo, cabelo, pele do corpo, pele do rosto, roupa, outros; [página oficial](https://developers.google.com/edge/mediapipe/solutions/vision/image_segmenter)). O arquivo é `https://huggingface.co/litert-community/MediaPipe-ImageSegmenter-Selfie-Multiclass/resolve/main/selfie_multiclass_256x256.tflite`, com 16.371.837 bytes e licença Apache-2.0 pelo model card do Google, que é conferido quando o arquivo é baixado.
     - O `ImageSegmenter` roda em modo IMAGE, com `output_confidence_masks`.
     - As confianças são ampliadas para o tamanho da imagem e refinadas por filtro guiado no L (raio de 1% do lado maior, ε 1e-3) antes do argmax.
     - O corpo é tudo o que não é fundo.
     - O SHA-256 é calculado na geração a partir do arquivo oficial, baixado só com o ok do usuário, e fixado no código, como o do rosto.
     - O `glowly lab setup` passa a instalar os dois modelos numa confirmação só. O import é preguiçoso.
   - **Checagem da saída do modelo (P8)**, com os limiares de `qc.yaml`:
     1. Alinha a saída ao original reduzido, com o `align` da F2. Uma falha de enquadramento é global (`frame`) e deixa a máscara vazia.
     2. A máscara começa pela cobertura do `warp`.
     3. Na escala grossa (256 px), as duas imagens passam por uma suavização gaussiana de σ 1 px (`coarse_blur` em `qc.yaml`), e o mapa do termo de contraste e estrutura do SSIM sobre a luminância, com janela gaussiana de σ 1,5 e piso de ruído de 0,02 (`coarse_floor`), dá:
        - a composição, que é a média nos pixels válidos e precisa ser ≥ 0,80;
        - as manchas novas: componentes conexos com valor abaixo de 0,5 e área acima de 0,5% saem da máscara como `objects`.

        O termo ignora a média local, então a grade não pesa, e o piso faz a textura fraca que o modelo redesenha nas áreas lisas valer como igual; uma área que perde ou ganha estrutura de verdade cai. O SSIM de gradiente, previsto antes, reprovou a saída sintética no formato do E9 mesmo suavizado (composição 0,84, três manchas falsas, roupa 0,56) e foi trocado na geração, por `spdd-prompt-update` de 2026-12-02. A suavização entrou na mesma data, com o ok do usuário: numa textura redesenhada no formato do E9, a composição subia só a 0,82 sem ela e vai a 0,95 com ela, e o disco novo, o bloco deslocado e a metade invertida continuam reprovando.
     4. Os rostos são comparados com o `compare_faces` por rosto. Um rosto com NME acima de 0,03, blendshapes acima de 0,15 ou estrutura grossa abaixo de 0,90 na caixa sai da máscara pelo casco dos landmarks, dilatado em 10% da distância interocular, como `face`.
     5. Cabelo, roupa e corpo:
        - o cabelo precisa de IoU ≥ 0,92 e estrutura grossa ≥ 0,85;
        - a roupa precisa de IoU ≥ 0,95 e estrutura grossa ≥ 0,85;
        - o corpo precisa de IoU ≥ 0,97, e senão a diferença das silhuetas sai da máscara;
        - o cabelo e a roupa com ΔE extra acima de 8 saem da máscara e ficam marcados como guardados.
     6. Uma fatia válida abaixo de 0,60 é a falha global `low_valid`.
   - **Checagem final (P11):**
     - a estrutura é medida entre o resultado e o original reduzidos a até 2048 px, depois da suavização do grão, pela correlação local da luminância (o termo de estrutura do SSIM, janela gaussiana de σ 1,5, piso de 0,01). Ela reprova quando a média global fica abaixo de 0,80, quando aparece uma mancha com correlação abaixo de 0,5 maior que 0,5% da foto ou que 5% da área do rosto, do cabelo ou da roupa, ou quando os landmarks passam de 0,03, com os modelos presentes. A diferença dos blendshapes vai só para o relatório: na imagem final a geometria vem do original, e no QA com as fotos do usuário só recolorir movia os blendshapes de 0,17 a 0,42 com os landmarks parados (0,007 a 0,018), o que impedia 4 de 12 edições paramétricas; a troca entrou com o ok do usuário em 2026-12-02. As médias por região vão para o relatório. O SSIM de gradiente, previsto antes, dava cerca de 0,6 só pela curva tonal de um look sobre textura fina e reprovava os 32 looks; a troca entrou na geração, com o ok do usuário (32 de 32 passam, pior global 0,92, maior mancha 0,02%; um bloco deslocado de 5% cai para 0,14 dentro dele);
     - o look contra o modelo é o ΔE2000 médio nos pixels válidos, na escala da transferência (256 px, suavizados em 1 px, como na P8): acima de 4, só aviso. Pixel a pixel, até uma transferência perfeita dava 6,5 numa saída no formato do E9, pela textura redesenhada; a troca entrou na geração, com o ok do usuário;
     - a pele é o ângulo mediano no plano CbCr Rec. 709 dos pixels de pele: fora de 123° ± 10°, o matiz da pele gira até a borda mais próxima, com a máscara suavizada;
     - as altas luzes são os pixels com luma Rec. 709 ≥ 0,996 no resultado e não no original: acima de 1%, um ombro em L desce o joelho em passos de 0,01 até a fatia ficar ≤ 1%. A busca usa uma vista de até 512 px e só os pixels acima do joelho mínimo. Na geração, a definição prevista (algum canal ≥ 0,996) contava até 28% de cores saturadas fora do sRGB, que um ombro em L não resolve, e achatava as altas luzes de 12 looks; ela foi trocada com o ok do usuário.

     Uma estrutura reprovada no `faithful` tenta a `lut` da mesma tentativa e depois o `parametric`; só um `parametric` reprovado termina sem imagem gravada. Os limites do joelho (`knee_start`, `knee_min`, `knee_long_side`) e o borrão mínimo do grão (`min_grain_sigma`) estão em `qc.yaml`, e a suavização da máscara de pele usa `skin_feather` de `engine.yaml`. Os detectores ausentes só cabem no `parametric`, e a checagem lista o que pulou.
   - **Novas tentativas** (`pipeline/retry.py`, função pura das tentativas e de `retry.yaml`):
     - `quota_exhausted`, `safety_blocked` e `foreign_tool` param e caem para o `parametric`, com o motivo;
     - `error` repete a mesma tentativa uma vez, sem contar; um segundo erro conta como tentativa falha;
     - `no_output` e `timeout` contam como tentativa falha;
     - uma saída `ok` sem falha global vai para a transferência;
     - com falha global e tentativas sobrando, uma nova tentativa sai do original: `frame` acrescenta a frase de reenquadramento depois da L6, `low_valid` desce a força um degrau, e toda falha regional da tentativa anterior entra na L8;
     - sem tentativas, vai para a `lut` sobre a tentativa com a maior fatia válida, se ela tiver o enquadramento ok e pixels válidos; senão, para o `parametric`.

     A parte "só intenções tonais" da seção 10 do brief depende do vocabulário e fica para a F4. A linha do vazamento de referências depende das imagens de estilo e fica fora.
   - **Geradores:**
     - `Generator` é um protocolo;
     - o `AgyGenerator` faz a cópia de envio de 2048 px, compõe o prompt com as opções do E9 (`start`, `prose`, `descriptive`, a força da tentativa e `aspect_hint`) mais a correção, renderiza a tarefa e chama o `run_edit` da F2. Ele não tem livro de cota, confirmação nem canário, e nenhum comando o usa: a F5 o embrulha nesses três ([ADR 0008](../../docs/adr/0008-run-the-model-lab-isolated-with-pre-registered-criteria.md));
     - o `StoredOutput` devolve a saída guardada do `--from-model` uma vez.
   - **Saída:**
     - o nome é `<nome do original>-glowly-<codinome>.<ext>`, com `-2`, `-3` na colisão;
     - a pasta é `--output-dir`, ou `GLOWLY_OUTPUT_DIR`, ou `~/Pictures/Glowly`, mais a data local `AAAA-MM-DD`;
     - ao lado ficam `.report.json`, `.cube`, `.cdl`, `-compare.jpg` (antes e depois lado a lado, sRGB, até 2048 px) e, nos modos com IA, `-model.<ext>` com a saída crua;
     - o `report.json` traz `report_version: 1` e só nomes de arquivo.
   - **Versões:** pacote `0.3.0` e `data/VERSION` `0.3.0`.
   - **Testes:** imagens sintéticas geradas no teste:
     - uma cena de retrato com fundo texturizado, rosto, pele do corpo, cabelo e roupa, com as máscaras verdadeiras;
     - a versão no formato do E9;
     - o degrau.

     O detector, o segmentador e o gerador são dublês que seguem os protocolos. O `AgyGenerator` roda contra o `tests/fixtures/fake_agy.py`. Os testes com `sips` e com o perfil Display P3 do sistema são pulados onde eles não existem.

3. **Tratamento de erros:**
   - **Uso errado** (arquivo inexistente, `--intensity` fora de 0 a 1, `faithful` ou `lut` sem `--from-model`): código 2.
   - **Problema** (look desconhecido, imagem ilegível, modelos de visão ausentes no `faithful` e no `lut`, estrutura reprovada): código 1.
   - **Dados inválidos** em `engine.yaml`, `qc.yaml` ou `retry.yaml`: o `glowly edit` para com o arquivo e o campo, código 1.
   - **Fallback:** sai com código 0 e o aviso do motivo.
   - **`sips`:** um código diferente de 0 ou o tempo de 60 s esgotado vira JPEG q95, com o aviso.
   - **Pasta de saída sem escrita:** cai na pasta padrão, com aviso.
   - **Arquivos temporários:** num `tempfile.mkdtemp` privado, apagado num `finally`.
   - **Mensagens:** nenhum stack trace sem `--debug`, e todo texto de arquivo, dado ou caminho passa por `printable` e `escape`.

4. **Riscos:**
   - A saída real pode mudar cores locais de um jeito que a grade não reproduz → regularização para a global, guardas de cabelo e roupa, correção de pele; a F8 mede pelos likes.
   - Os limiares grossos nunca viram uma saída real → são valores iniciais em dados, e a F8 corrige pela taxa de aprovação (constituição, regra 8).
   - Halo na ampliação de 1200 para 4032 ou 8064 px → aplicação guiada pelo L do original e o teste do degrau.
   - Memória em 48 megapixels → faixas de 512 linhas e meta de memória nos Safeguards, medida no QA.
   - Os looks são estimativas e podem pesar → limites em `engine.yaml` e intensidade padrão de 0,7; a calibração visual é da F4.
   - O `sips` muda numa versão do macOS → teste de integração que confere ICC, EXIF e XMP, e o JPEG como saída de reserva.
   - O model card do segmentador pode trazer outra licença → conferido quando o arquivo é baixado; se não for Apache-2.0, a geração para e volta ao usuário.
   - Patente sobre a grade bilateral → segue no backlog, antes da 1.0.

## Structure

- **Criados:**
  - `src/glowly/vision/oklab.py`, `icc.py`, `working.py`, `scopes.py`, `bilateral_grid.py`, `lut.py`, `cdl.py`, `segmentation.py`
  - `src/glowly/look/__init__.py`, `render.py`, `texture.py`
  - `src/glowly/pipeline/__init__.py`, `qc.py`, `retry.py`, `generate.py`, `transfer.py`, `edit.py`, `metadata.py`, `output.py`, `report.py`
  - `src/glowly/models/rules.py`
  - `data/rules/engine.yaml`, `data/rules/qc.yaml`, `data/rules/retry.yaml`, `data/schema/engine.schema.json`, `data/schema/qc.schema.json`, `data/schema/retry.schema.json`
  - stubs do `ImageSegmenter` em `typings/mediapipe/tasks/python/vision/__init__.pyi`
  - `tests/vision/test_oklab.py`, `test_icc.py`, `test_working.py`, `test_scopes.py`, `test_bilateral_grid.py`, `test_lut.py`, `test_cdl.py`, `test_segmentation.py`
  - `tests/look/` e `tests/pipeline/` (com `fakes.py`), e `tests/test_edit_cli.py`
  - `docs/evidence/GLW-003/qa.md`; os ADRs 0010 e 0011 já nasceram com este canvas
- **Alterados:**
  - `pyproject.toml` (`0.3.0` e a exceção `PLC0415` para `vision/segmentation.py`), `src/glowly/__init__.py`, `data/VERSION`
  - `data/prompts/edit.en.yaml`, `src/glowly/prompts/models.py` e `compose.py` (L8 e frases de correção), `data/schema/edit-prompt.schema.json`
  - `src/glowly/catalog/loader.py` (`load_model` genérico), `rules.py` (carregar as três regras), `schema.py` (três esquemas); a validação das regras entra no `glowly data validate` em `cli.py`
  - `src/glowly/models/enums.py` (`Mode` e `Region`)
  - `src/glowly/vision/metrics.py` (o mapa de SSIM de gradiente, `structure_map` e `correlation_map`), `oklab.py` (`map_rows`) e `working.py` (`from_encoded`)
  - `src/glowly/lab/setup.py` (o segmentador), `src/glowly/paths.py` (`output_dir`), `src/glowly/cli.py` (`edit`, `lab setup`, `lab preflight`)
  - `tests/vision/synthetic.py` (cena de retrato, formato do E9, degrau)
  - `docs/brief.md` (seções 5, 9.1, 9.2, 9.3, 10, 13.1 e 14), `docs/roadmap.md`, `docs/backlog.md`, `docs/lab.md`, `docs/adr/README.md`, `docs/adr/0002-…` (estado), `AGENTS.md`, `README.md` (tabela "How we work" e "Getting started"), `CHANGELOG.md`, `spdd/README.md`
- **Dependências entre módulos:**
  - `vision` depende só de numpy, Pillow, pi-heif, OpenCV e MediaPipe;
  - `look` depende de `models` e `vision`;
  - `pipeline` depende de `look`, `vision`, `prompts`, `providers`, `models` e `catalog`;
  - `cli` depende de `pipeline` e `lab`;
  - nada em `pipeline` importa `lab`, salvo os caminhos dos modelos em `lab/setup.py`.

## Operations

1. **Projeto e versões:** subir para `0.3.0` em `pyproject.toml`, `src/glowly/__init__.py` e `data/VERSION`, e acrescentar a exceção `PLC0415` só para `src/glowly/vision/segmentation.py`. Nenhuma dependência nova. Verificação: `uv run glowly --version` e `uv run pyright`.
2. **Regras como dado:** `models/rules.py` com `EngineRules` (tom, balanço, cor com os centros das bandas, textura, transferência, `lut_size` 33), `QcRules` (`model` e `final`, com os limiares do Approach) e `RetryRules` (`max_attempts` de 1 a 3, padrão 3; `repeat_on_error` 1; `low_valid_degree` `subtle`; `fallback` `[lut, parametric]`), todos com `extra="forbid"` e `frozen`. Mais:
   - os três YAML com os valores do Approach;
   - `load_rules(data_dir) -> tuple[Rules | None, list[ValidationIssue]]` em `catalog/rules.py`, por `read_yaml`;
   - os campos opcionais de `EditPrompt` e as frases em `edit.en.yaml`;
   - os esquemas em `catalog/schema.py`;
   - o `glowly data validate` carrega as regras e passa a guarda de nomes nas frases.

   Depende de: 1. Cobre: dados válidos, campo desconhecido, `max_attempts` fora da faixa, nome da lista, os sete esquemas.
3. [P] **Oklab:** `vision/oklab.py` com:
   - `srgb_decode(encoded) -> NDArray` e `srgb_encode(linear) -> NDArray`;
   - `p3_to_xyz` e `xyz_to_p3` como matrizes;
   - `linear_p3_to_oklab(pixels) -> NDArray` e `oklab_to_linear_p3(lab) -> NDArray`;
   - `linear_p3_to_srgb(pixels) -> NDArray`, em sRGB codificado de 0 a 1, para as métricas;
   - `vectorscope_angle(srgb) -> NDArray`, no plano CbCr Rec. 709.

   Depende de: 1. Cobre: branco e vermelho do sRGB, vermelho do P3 e a volta, ângulos da pele.
4. [P] **ICC e imagem de trabalho:**
   - `vision/icc.py` com `MatrixProfile`, `parse_matrix_profile(icc) -> MatrixProfile | None` (cabeçalho de 128 bytes, tabela de tags, `XYZ `, `curv`, `para`, `chad` ou Bradford), `decode(profile, encoded) -> linear XYZ D65` e `encode(profile, xyz) -> encoded`, com a curva inversa por interpolação na tabela;
   - `vision/working.py` com `Source`, `Original` e `read_original(path, max_pixels) -> Original`: orientação EXIF, TIFF de 16 bits pelo `cv2.imread` com `IMREAD_UNCHANGED` (detectado pela tag 258), ICC e EXIF pelo Pillow e a HEIC pelo `pi-heif`;
   - `to_encoded(original_like, source) -> tuple[NDArray, bytes]`, que devolve os pixels no perfil de saída e o ICC que vai junto.

   Depende de: 3. Cobre: ida e volta em sRGB e em Display P3, TIFF de 16 bits, foto sem perfil, perfil de tabela.
5. [P] **Sintéticos e dublês:** em `tests/vision/synthetic.py`, `portrait_scene(width, height, seed) -> Scene` (imagem e máscaras verdadeiras de rosto, pele, cabelo e roupa, com os landmarks), `e9_like(scene, grade, long_side=1200, seed) -> NDArray` (grade local conhecida em resolução cheia, redução, textura trocada), `step_edge(...)` e as variantes (deslocamento de 5%, roupa com +40°, disco de 2%, 50% reprovado). Em `tests/pipeline/fakes.py`, `FakeDetector`, `FakeSegmenter` e `FakeGenerator`, seguindo os protocolos. Depende de: 3. Cobre: o SSIM de gradiente fino entre 0,14 e 0,33.
6. **Scopes:** `vision/scopes.py` com `Scopes` e `measure_scopes(lab, mask=None) -> Scopes`, com percentis de L, contraste, inclinação, balanço por faixa (média de a e b nos pesos de faixa) e croma mediano. Depende de: 3. Cobre: rampa uniforme, sombras tingidas.
7. **Motor paramétrico e textura:**
   - `look/render.py` com `render_look(linear_p3, look: Look, intensity, rules, skin=None) -> Rendered`, que mede os scopes, aplica a curva tonal, a cor e as bandas e depois o balanço (medido nos pixels quase neutros), e a pele quando há máscara; a semente do grão sai de `grain_seed(linear_p3, codename)`;
   - `global_grade(lab, spec, intensity, rules, scopes) -> NDArray` (tom, cor, bandas e balanço, sem pele nem textura), que a orquestração usa para assar a LUT;
   - `look/texture.py` com `apply_texture(lab, texture, intensity, seed, rules) -> NDArray` e `grain_sigma(texture, long_side, rules) -> float`.

   Depende de: 2, 4, 6. Cobre: intensidade 0, intensidade 1 e 0,7 no `umbrella`, croma da banda verde, limite de deslocamento, determinismo.
8. [P] **Grade bilateral:** `vision/bilateral_grid.py` com `BilateralGrid`, `fit_grid(source_lab, target_lab, mask, rules) -> BilateralGrid` (levanta `IllConditioned` sem posto cheio) e `apply_grid(grid, guide_lab, rows=512) -> NDArray`. Depende de: 3. Cobre: grade verdadeira recuperada, degrau sem halo, posto deficiente.
9. [P] **LUT e CDL:**
   - `vision/lut.py` com `Lut3D`, `fit_lut(source, target, mask, rules: LutRules) -> Lut3D`, `apply_lut(lut, encoded) -> NDArray`, `write_cube(lut, path, title)` e `read_cube(path) -> Lut3D`;
   - `vision/cdl.py` com `Cdl`, `fit_cdl(source, target, mask, rules: LutRules) -> Cdl`, `apply_cdl(cdl, encoded) -> NDArray` e `write_cdl(cdl, path, identifier)`.

   Depende de: 3. Cobre: CDL conhecido, `.cube` com 35.937 linhas e o vermelho mais rápido, XML do `.cdl`.
10. [P] **Segmentação e setup:**
    - `vision/segmentation.py` com `Regions`, o protocolo `RegionSegmenter`, `Segmenter(model)` (MediaPipe preguiçoso) e `refine(confidences, guide) -> Regions`;
    - em `lab/setup.py`, `SEGMENTER_MODEL_URL`, `SEGMENTER_MODEL_SHA256`, `SEGMENTER_MODEL_BYTES` e `install_segmenter_model(cache, fetch) -> Path`, com o download generalizado e a mensagem por modelo;
    - os stubs do `ImageSegmenter` em `typings/`.

    O hash é fixado depois do download oficial, com o ok do usuário. Depende de: 1. Cobre: refino com confianças sintéticas, hash errado, tamanho acima do esperado.
11. **Checagem da saída do modelo (P8):** `vision/metrics.py` ganha `gradient_ssim_map(a, b) -> NDArray` e `structure_map(a, b, floor) -> NDArray` (termo de contraste e estrutura do SSIM na luminância), e `qc.yaml` ganha `coarse_floor: 0.02` e `coarse_blur: 1.0`. `pipeline/qc.py` ganha:
    - `ModelCheck`, `RegionResult` e `Failure`;
    - `check_model_output(original_small, model_out, detector, segmenter, rules) -> tuple[ModelCheck, NDArray]`, que devolve o relatório e a saída alinhada, nos passos do Approach.

    Depende de: 2, 5, 10. Cobre: deslocamento de 5%, 50% reprovado, roupa +40°, disco de 2%, rosto deslocado 5% e 1%, saída no formato do E9 aceita.
12. **Transferência (P10):** `pipeline/transfer.py` com `transfer_faithful(original, aligned_model, check, intensity, rules) -> NDArray` (grade, guardas e ampliação; `IllConditioned` vira `lut`) e `transfer_lut(original, aligned_model, check, rules) -> tuple[NDArray, Lut3D, Cdl]`. Depende de: 8, 9, 11. Cobre: os três números do `faithful`, intensidade 0 e 1,0, roupa guardada, disco, posto deficiente, `lut` com o CDL conhecido.
13. **Checagem final e correções (P11):** `vision/metrics.py` ganha `correlation_map(a, b, floor)`. Em `pipeline/qc.py`, `FinalCheck`, `Checkers`, `ModelReference`, `FinalContext` e `check_final(original, final, context: FinalContext) -> tuple[FinalCheck, NDArray]`, que mede e corrige a pele e as altas luzes e devolve a imagem corrigida. Depende de: 7, 11. Cobre: os 32 looks, grão com e sem bloco deslocado, pele em 140° e 125°, 3% estourados, aviso de ΔE 6.
14. **Novas tentativas, L8 e geradores:**
    - `pipeline/retry.py` com `AttemptRecord`, `Decision`, `DecisionKind` (com `repeat` para o erro repetido sem contar) e `decide(attempts, max_attempts, rules, requested) -> Decision`;
    - `PromptOptions` ganha `correction` e `reframe`, e `compose_prompt(prompts, look, options)` os usa; `correction_text(edit, regions, objects)` monta a L8: a frase de reenquadramento vai logo depois da L6, e a L8 por último, com as regiões na ordem `face`, `hair`, `clothes`, `body`, `objects`;
    - `pipeline/generate.py` com o protocolo `Generator`, `GenerationRequest`, `GenerationResult`, `AgyGenerator(agy, prompts, look, workdir, timeout)` e `StoredOutput(path)`.

    Depende de: 2, 11. Cobre: frame e depois ok, sempre frame, 50% nas 3, L8 da roupa, cota, segurança e ferramenta estranha, erro repetido, cópia sempre do original, `AgyGenerator` com o `agy` falso.
15. **Orquestração:** `pipeline/edit.py` com `EditRequest` (foto, look, modo, intensidade, tentativas), `Services` (regras, prompt de edição, gerador, detector, segmentador, pasta de trabalho), `bake_global(original, look, intensity, rules) -> tuple[Lut3D, Cdl]` e `edit_photo(request, services) -> EditOutcome`:
    - o `parametric` vai do render à P11;
    - `faithful` e `lut` exigem o detector e o segmentador, rodam o laço do `decide`, a P8, a P10 e a P11, e seguem a cadeia de fallback;
    - um `faithful` reprovado na estrutura cai para a `lut` da mesma tentativa, uma `lut` reprovada cai para o `parametric`, e um `parametric` reprovado termina em `structure_failed`; a cadeia entrou na geração por `spdd-prompt-update`, com o ok do usuário em 2026-12-02.

    Depende de: 7, 12, 13, 14. Cobre: fallback com motivo, `--from-model` com uma tentativa só, estrutura reprovada.
16. **Metadados e gravação (P12):**
    - `pipeline/metadata.py` com `glowly_xmp(look, mode, intensity, versions) -> bytes` (look, modo, intensidade e versões; o `DigitalSourceType` nos modos com IA), `software(look, mode, intensity, versions) -> str` e `upright_exif(exif, tool) -> bytes`, que põe a orientação em 1 e a tag EXIF `Software` com o look, o modo e as versões, porque o `sips` descarta do XMP os namespaces que não conhece ([ADR 0011](../../docs/adr/0011-write-the-output-like-the-original-and-mark-ai-edits.md)); a tag entrou por `spdd-prompt-update`, com o ok do usuário em 2026-12-02;
    - `pipeline/output.py` com `OutputPlan` e `write_outcome(outcome, plan) -> tuple[OutputFiles, tuple[str, ...]]`: nomes, colisão, pasta padrão, JPEG, TIFF de 8 e 16 bits, HEIC pelo `/usr/bin/sips` (60 s) ou JPEG, os arquivos ao lado e o antes e depois;
    - `pipeline/report.py` com `build_report(...) -> dict` sem caminhos absolutos.

    Depende de: 4, 15. Cobre: JPEG P3 com EXIF, XMP do `faithful`, HEIC no macOS e sem `sips`, TIFF de 16 bits, colisão, pasta sem escrita, relatório sem caminho, original intacto.
17. **CLI:**
    - `glowly edit PHOTO --look CODENAME [--mode parametric|faithful|lut] [--intensity 0.7] [--from-model FILE] [--output-dir DIR]`, com uma tabela do modo pedido e entregue, das tentativas, das checagens, dos avisos e dos arquivos;
    - `paths.output_dir()`;
    - `glowly lab setup` com os dois modelos numa confirmação;
    - `glowly lab preflight` com a linha `segmenter model`.

    Depende de: 10, 15, 16. Verificação: `uv run glowly edit --help` e os casos de `tests/test_edit_cli.py`.
18. **Verificação do repositório:** `scripts/verify.sh --quick` e `--full` cobrem os módulos novos sem mudar os passos. Os testes de `sips` e do perfil do sistema são pulados fora do macOS, e o bloqueio de sockets continua. Depende de: 17. Verificação: `scripts/verify.sh --full`.
19. **Documentos e ADRs:**
    - no brief: a seção 5 (P8, P11 e P12 na escala e no formato novos), a 9.1 (duas escalas), a 9.2 (linha de pele 123° Rec. 709), a 9.3 (`generative` adiado), a 10 (só falha global dispara nova tentativa; ferramenta estranha para), a 13.1 (`engine.yaml`, `qc.yaml`, `retry.yaml`) e a 14 (segmentador e `sips`);
    - no roadmap, a F3 pronta;
    - no backlog: o modo `generative` depois da F8, os metadados do TIFF de 16 bits, o HDR da HEIC, as intenções tonais da F4 e as imagens de estilo;
    - `docs/lab.md` (o setup com os dois modelos), `AGENTS.md` (o `glowly edit`), o `README.md`, o `CHANGELOG.md` e o `spdd/README.md`;
    - os ADRs 0002, 0010 e 0011 em Aceito, com o ok deste canvas.

    Depende de: 18. Verificação: `scripts/verify.sh --full` e `uv run glowly guard scan`.
20. **QA local, sem cota:**
    1. Com o ok do usuário, baixar o segmentador, conferir o model card e fixar o hash (operação 10).
    2. Rodar `glowly lab setup` e o cenário de QA da definição de pronto sobre as 6 fotos do conjunto: 24 edições, sem chamar o `agy`.
    3. Medir os tempos e a memória dos Safeguards numa foto sintética de 12 e outra de 48 megapixels.
    4. Registrar em `docs/evidence/GLW-003/qa.md` só métricas, tempos e `passou`, `falhou` ou `não executável aqui`.

    As saídas ficam em `~/Pictures/Glowly/`, fora do repositório, para o usuário ver. Depende de: 19. Cobre: o cenário de QA e os Safeguards de desempenho.

## Norms

- **Constituição, regras 1 a 12:**
  - código, mensagens, dados e nomes em inglês; canvas, ADRs e guias em pt-BR;
  - nenhum nome de artista, também nas frases de correção e nos metadados;
  - identidade intocável: nenhum modo grava imagem que reprove a P11, e os testes dos 32 looks, do `faithful` e da estrutura reprovada provam isso;
  - sempre a cota do plano, e nesta mudança nenhuma chamada real;
  - privado por padrão: nada sai da máquina, e o relatório não traz caminho;
  - gosto é dado: limites do motor, parâmetros da grade, limiares e correções em `data/rules/`, nenhum fixo no código;
  - medir antes de decidir: os limiares grossos são iniciais e só mudam com o resultado da F8;
  - zero comentários e zero avisos;
  - teste para toda lógica nova;
  - `verify.sh`, SemVer e `CHANGELOG.md`.
- **Tipos:**
  - toda função com tipos;
  - imagens como `NDArray[np.float32]` altura × largura × 3: em Display P3 linear no motor, em sRGB codificado de 0 a 1 no alinhamento e nas métricas, e em Oklab onde o nome diz;
  - máscaras como `NDArray[np.bool_]`;
  - nenhum `Any` nem `type: ignore`; o que falta ao MediaPipe vai nos stubs.
- **Numérico:**
  - tudo vetorizado em numpy, sem laço Python por pixel;
  - os laços aceitos são por faixa de linhas e por iteração de suavização;
  - as equações das células são resolvidas empilhadas.
- **Lint:** uma exceção nova, `PLC0415` em `src/glowly/vision/segmentation.py`, pelo import preguiçoso do MediaPipe, como em `faces.py`.
- **Dados:** YAML só por `read_yaml`; modelos com `extra="forbid"` e `frozen`; as regras são carregadas e validadas antes de qualquer edição.
- **Processos:** o `sips` sempre por `/usr/bin/sips`, com lista de argumentos, sem shell, com tempo máximo de 60 s e arquivos numa pasta temporária privada, apagada no fim.
- **Saída:** todo texto de dado, arquivo ou caminho passa por `printable` e `escape`; tabelas Rich; nenhum stack trace sem `--debug`.
- **Determinismo:**
  - mesma foto, look, intensidade e modo dão os mesmos pixels;
  - o XMP não traz data;
  - o relatório traz a data da edição só no campo `date`.
- **Testes:**
  - nenhuma imagem binária versionada em `tests/`; toda imagem é gerada no teste, e a HEIC de teste vem do `sips`;
  - nenhum teste depende do `agy` real, dos modelos do MediaPipe nem de foto;
  - os testes de `sips` e de perfis do sistema são pulados onde não existem;
  - os sockets continuam bloqueados.
- **Git:**
  - o trabalho fica na `feature/color-engine`, saída da `development`;
  - cada commit traz `Canvas: spdd/prompt/GLW-003-202612020907-[Feat]-color-engine-and-checks.md`;
  - a análise e este canvas entram no primeiro commit de código;
  - o PR da fase vai para a `development`.

## Safeguards

- **Funcional:**
  - nenhuma imagem é gerada no Nano Banana nesta mudança; o `AgyGenerator` só roda contra o `agy` falso, e nenhum comando o chama;
  - no máximo `max_attempts` tarefas por foto (padrão 3, de 1 a 3), com uma só no `--from-model`;
  - nenhuma nova tentativa depois de `quota_exhausted`, `safety_blocked` ou `foreign_tool`;
  - toda tentativa parte da cópia de envio do original, nunca de uma saída;
  - nenhum modo grava uma imagem editada que reprove a checagem final, e o pixel do modelo nunca é entregue;
  - os limiares da escala grossa nunca julgam a imagem final;
  - o original nunca é aberto para escrita, e nenhum arquivo é sobrescrito;
  - `faithful` e `lut` nunca rodam sem o detector e o segmentador.
- **Desempenho**, medido no QA num Mac com Apple Silicon:
  - o `parametric` numa foto de 12 megapixels (4032 × 3024) termina em até 12 s, contando a abertura do Python e dos modelos;
  - o `faithful` a partir de uma saída de 1200 px, com a P8, a P10 e a P11, termina em até 20 s, contando a abertura e o MediaPipe;
  - as metas eram 6 s e 10 s e foram ajustadas ao medido sem carga (10,3 s e 17 s), com o ok do usuário em 2026-12-02;
  - numa foto de 48 megapixels (8064 × 6048), o pico de memória fica em até 3 GB;
  - o `glowly data validate` continua abaixo de 2 s.
- **Segurança e privacidade:**
  - nenhuma chamada de rede, salvo o `glowly lab setup`, com URLs fixas, SHA-256 fixo, tamanhos mostrados e confirmação;
  - o `sips` roda pelo caminho absoluto, sem shell, numa pasta temporária privada;
  - o EXIF e o GPS do original só vão para a saída, na máquina do usuário;
  - o relatório não traz caminho absoluto;
  - nenhuma foto de pessoa no repositório nem nos testes;
  - sem telemetria;
  - o Glowly continua sem ler nem escrever a configuração e a credencial do `agy`.
- **Integração e compatibilidade:**
  - `data/VERSION` vai para `0.3.0`;
  - o esquema do look não muda;
  - o `edit-prompt` só ganha campos opcionais, e um arquivo da `0.2.0` continua válido;
  - os esquemas `engine`, `qc` e `retry` viram contrato público a partir da `0.3.0`;
  - os comandos da F1 e da F2 mantêm o comportamento; o `glowly lab setup` passa a instalar os dois modelos, com os dois na confirmação.

  Nenhuma **QUEBRA**.
- **Fora do escopo:**
  - o modo `generative` e o modelo de identidade facial;
  - entendimento da cena, `auto`, compatibilidade física, vocabulário, referências e a camada L5;
  - imagens de estilo (`data/plates/`) e a linha de vazamento de referências;
  - lote, pasta de job, cache e `job_id`;
  - provedor de produção, livro de cota no `edit`, confirmação e canário no `edit`, servidor MCP e nota de like;
  - EXIF e XMP no TIFF de 16 bits, HEIC de 10 bits e mapa de ganho HDR;
  - mudanças nos experimentos de `lab/experiments/`;
  - dependência nova de código, PyObjC e GitHub Actions;
  - app de desktop.
