# SPDD Analysis: Motor de cor e checagem (modos `parametric`, `faithful` e `lut`, checagem por região, novas tentativas e fallback)

## Original Requirement

Pedido de 2026-12-02, vindo da sessão que coordena o roadmap: "Comece a fase 3 do Glowly (`GLW-003`, motor de cor e checagem) pelo SPDD". Restrições do mesmo pedido:
- nenhuma chamada real ao `agy`;
- os testes usam o `agy` falso, imagens sintéticas e o modo paramétrico;
- a entrada da transferência são saídas como as que o E9 mediu: 1200 px no lado maior, textura redesenhada e SSIM de gradiente de 0,14 a 0,33;
- nada é baixado sem perguntar.

A F3 do [roadmap](../../docs/roadmap.md): "Motor de cor e checagem: motor paramétrico, grade bilateral, LUT e ASC CDL, checagem por região, novas tentativas e fallback". Tecnologia prevista: numpy, OpenCV e MediaPipe. Tamanho L. Desde 2026-12-02, as fases 3 a 7 não geram imagem no Nano Banana, e a validação com o modelo é do próprio usuário, por like ou unlike, na `GLW-008`.

`Tamanho: L — fase marcada L no roadmap; brief e roadmap já existem, então esta análise decide se a fase cabe num canvas (pergunta 1).`

Critérios de aceite, derivados do roadmap, do [brief](../../docs/brief.md) (seções 1.2, 4, 5, 9, 10 e 14), dos ADRs [0002](../../docs/adr/0002-transfer-light-and-color-onto-the-original.md), [0008](../../docs/adr/0008-run-the-model-lab-isolated-with-pre-registered-criteria.md) e [0009](../../docs/adr/0009-record-the-e9-run-as-inconclusive-by-image-quota.md) e da [constituição](../../docs/constitution.md):

1. O modo `parametric` aplica o `LookSpec` no original, sem IA e sem cota, com intensidade de 0 a 1 (padrão 0,7).
2. O modo `faithful` ajusta uma grade bilateral nos pixels válidos de uma saída do modelo e a aplica no original em resolução cheia. O resultado fica a um ΔE2000 médio de no máximo 4 da saída do modelo nesses pixels (critério 3 da 1.0), e toda borda, textura e traço do rosto vem do original.
3. O modo `lut` ajusta uma LUT 3D global (33³) e um ASC CDL nos pixels válidos, e os dois viram `look.cube` e `look.cdl`.
4. A checagem da saída do modelo (P8) mede enquadramento, rosto, cabelo, roupa, corpo e composição por região. Ela monta a máscara de pixels válidos: falha regional tira a região da máscara, e falha global pede nova tentativa ou fallback.
5. A checagem do resultado (P11) confere:
   - a estrutura contra o original, e devolve o original se reprovar;
   - o look contra o modelo, só com aviso;
   - a pele, e corrige se sair da faixa natural;
   - as altas luzes estouradas novas, e corrige com rolloff.
6. As novas tentativas e o fallback seguem a seção 10 do brief:
   - correção por tipo de falha;
   - nunca repetir depois de cota esgotada ou bloqueio de segurança;
   - toda tentativa parte do original;
   - fallback para `lut` e depois para `parametric`;
   - nunca entregar algo que muda a pessoa.
7. A saída (P12) tem a resolução, a proporção, o perfil de cor e os metadados do original (critério 4 da 1.0). Leva metadado de edição com IA, salvo no `parametric`, e traz ao lado o relatório, o `.cube`, o `.cdl`, a saída crua do modelo e um antes e depois. O original nunca é sobrescrito.
8. Limiares, textos de prompt novos e a tabela de correções ficam em `data/`, validados por JSON Schema (regra 7 da constituição).
9. Nenhuma imagem é gerada no Nano Banana. Os testes rodam sem rede, sem o `agy` real e sem foto de pessoa, e `scripts/verify.sh --full` passa.

## Domain Concept Identification

### Existing Concepts

- **Look e `LookSpec`** (`Look`, `LookSpec`, `Tone`, `Balance`, `Color`, `Texture` em `src/glowly/models/look.py`): os 32 looks validados. Os números são medidas em Oklab e em percentis de luminância (brief, seção 4), mas nada no código os aplica ainda.
- **Leitura de imagem** (`open_rgb`, `load_image`, `make_send_copy`, `save_png` em `src/glowly/vision/image.py`): aplica a orientação EXIF e converte o ICC para sRGB em 8 bits. Um TIFF de 16 bits vira 8 bits, e não há gravação com ICC, EXIF ou XMP.
- **Cor** (`srgb_to_lab`, `delta_e2000`, `mean_delta_e` em `src/glowly/vision/color.py`): CIELAB e CIEDE2000 vetorizados. Ainda não há Oklab.
- **Alinhamento** (`align`, `warp`, `frame_ok`, `features` em `src/glowly/vision/align.py`): ECC em gradientes normalizados, com a máscara de cobertura. No E9 real, ele alinhou as 7 saídas `ok`.
- **Métricas** (`gradient_ssim`, `measure`, `TaskMetrics` em `src/glowly/vision/metrics.py`): o SSIM de gradiente global, o ΔE e a proporção, sem regiões.
- **Rostos** (`FaceDetector`, `compare_faces`, `FaceMetrics` em `src/glowly/vision/faces.py`): 478 landmarks e 52 blendshapes do MediaPipe. O modelo vem por `install_face_model` (`src/glowly/lab/setup.py`), com SHA-256 fixado e por comando explícito.
- **Provedor e estados** (`ProviderStatus`, `EditResult` em `src/glowly/providers/base.py`; `run_edit` em `providers/antigravity_cli.py`): a tarefa isolada do `agy` e a separação entre `ok`, `quota_exhausted`, `safety_blocked` e erro.
- **Prompt como dado** (`EditPrompt`, `compose_prompt` em `src/glowly/prompts/`; `data/prompts/edit.en.yaml`, `data/rules/preservation.yaml`): as camadas L1 a L7, sem a L8 de correção.
- **Livro de cota** (`QuotaLedger` em `src/glowly/lab/quota.py`) e o portão do canário (ADR 0008).
- **Testes sem cota:** o `agy` falso (`tests/fixtures/fake_agy.py`, com o modo `drift`) e as imagens sintéticas (`texture`, `transformed` em `tests/vision/synthetic.py`).
- **Experimentos que dependiam da F3:** `lab/experiments/e4.yaml` (`requires style plates (F3)`) e `e7.yaml` (`requires the transfer (F3)`). Os dois saíram do plano pelo roadmap de 2026-12-02.
- **O que o E9 mediu** ([ADR 0009](../../docs/adr/0009-record-the-e9-run-as-inconclusive-by-image-quota.md), `lab/results/e9.md`), nas 7 tarefas `ok`:

  | Medida | Valor |
  | --- | --- |
  | Tamanho da saída | 1200 px no lado maior, a partir de 2048 px enviados |
  | Enquadramento | translação de até 0,011%, escala de 1,0021 a 1,0025 |
  | ΔE2000 contra o original | de 1,95 a 28,45 |
  | SSIM de gradiente | de 0,14 a 0,33 |
  | Erro dos landmarks | de 0,005 a 0,020 |
  | Expressão | de 0,07 a 0,16 |

  As imagens da rodada não estão mais na máquina: a pasta `~/Pictures/Glowly Lab/e9-20261202-074051/` guarda só métricas e relatos. Não há saída real do modelo para testar a transferência sem gastar cota.

### New Concepts Required

- **Espaço de trabalho:** a foto em float32, num espaço de cor que cobre a gama do original, mais as conversões para Oklab, onde o motor mede, mistura e amplia.
- **Scopes de uma foto:** os números do `LookSpec` medidos na própria foto (brief 7.2, R2 a R4):
  - percentis de luminância, contraste, inclinação dos meios-tons e rolloff;
  - balanço por faixa;
  - saturação e as 8 bandas.

  O motor paramétrico precisa deles para saber de onde parte. A F4 reaproveita a mesma medida nas referências.
- **Motor paramétrico:** aplica o `LookSpec` como um preset: curva tonal, split toning, HSL por banda, saturação e pele, mais a camada de textura (grão, halation e vinheta), na intensidade pedida.
- **Grade bilateral:** a transformação de cor local aprendida entre o original reduzido e a saída alinhada do modelo, só nos pixels válidos, e aplicada no original em resolução cheia, com o próprio original como guia. Inclui as guardas e a ampliação até a intensidade.
- **LUT 3D e ASC CDL:** a versão global e conservadora da mesma transformação, que também vira os arquivos `look.cube` e `look.cdl`.
- **Segmentação por região:** máscaras de cabelo, pele do rosto, pele do corpo, roupa e fundo, calculadas no original e refinadas com ele como guia. O modelo é baixado uma vez, por comando explícito.
- **Checagem da saída do modelo (P8):** métricas por região, máscara de pixels válidos e o relatório 1, com a falha global ou regional.
- **Checagem do resultado (P11):** estrutura contra o original, look contra o modelo, pele e altas luzes, com as correções, e o relatório final.
- **Limiares e correções como dado:** `data/rules/qc.yaml` e a tabela da seção 10, com esquema, mais a camada L8 em `data/prompts/edit.en.yaml`.
- **Política de novas tentativas e fallback:** decide, a partir do relatório 1, a correção da próxima tentativa, o fim das tentativas e o modo de fallback. Ela roda sobre um gerador trocável: o `agy` falso nos testes e o provedor de produção na F5.
- **Pedido e relatório da edição:** o look, o modo, a intensidade, as tentativas, as checagens, o fallback e as versões, gravados em `report.json`.
- **Gravação da saída (P12):** o formato, o perfil e os metadados do original, o XMP do Glowly, o IPTC de edição com IA e os arquivos ao lado.
- **Comando `glowly edit`:** a porta de entrada da CLI para os três modos, sem gastar cota nesta fase.

### Key Business Rules

- **Grade (brief 9.3):** 16 × 16 células × 8 faixas de luminância, cada célula uma matriz afim 3 × 4, ajustada por mínimos quadrados regularizados só nos pixels válidos e aplicada no original em resolução cheia.
- **A entrada medida no E9:** saída de 1200 px no lado maior (1200 × 896 em 4:3) contra um original de 12 a 48 megapixels, ou seja, uma ampliação de cerca de 3,4× a 6,7× no lado. A textura vem redesenhada (SSIM de gradiente de 0,14 a 0,33), e o look pode chegar fraco ou forte (ΔE2000 de 1,95 a 28,45).
- **LUT:** 33³ pontos. **CDL:** slope, offset e power por canal, mais a saturação.
- **Intensidade:** de 0 a 1, padrão 0,7. A ampliação local em Oklab tem limite (brief 7.6); que ela supere um look forte pedido direto é a hipótese do E7, que saiu do plano.
- **Checagem da saída do modelo, limiares do brief 9.1:**

  | Checagem | Limiar inicial |
  | --- | --- |
  | Enquadramento | translação ≤ 1% do lado, escala de 0,98 a 1,02, rotação ≤ 1° |
  | Landmarks do rosto | NME ≤ 0,03 |
  | Expressão | diferença máxima dos blendshapes ≤ 0,15 |
  | Estrutura do rosto | SSIM de gradiente ≥ 0,90 |
  | Cabelo | IoU ≥ 0,92 e SSIM ≥ 0,85 |
  | Roupa | IoU ≥ 0,95, SSIM ≥ 0,85 e ΔE extra ≤ 8 |
  | Corpo | IoU ≥ 0,97 |
  | Composição | SSIM ≥ 0,80 e nenhuma mancha nova acima de 0,5% da área |
  | Pixels válidos | nova tentativa abaixo de 60% |

- **Checagem do resultado, limiares do brief 9.2:**
  - look contra o modelo: ΔE2000 médio ≤ 4, só aviso;
  - pele: matiz na linha de pele ± 10°, com correção;
  - altas luzes: no máximo 1% de pixels estourados novos, com correção por rolloff.
- **Novas tentativas (brief 10):**
  - no máximo 3 tarefas por foto, por padrão;
  - cada tentativa parte do original;
  - cota esgotada leva ao `parametric`, sem repetir;
  - bloqueio de segurança não repete;
  - erro do `agy` repete uma vez, sem contar tentativa;
  - se tudo falhar, `lut` sobre os pixels válidos da melhor tentativa e, se nem isso passar, `parametric`.
- **A cota medida:** cerca de 10 imagens a cada 5 horas, sem número oficial. O ADR 0009 pede para evitar novas tentativas e mostrar quantas imagens uma ação vai gastar.
- **Saída (brief, etapa P12):**
  - HEIC vira HEIC, TIFF de 16 bits vira TIFF de 16 bits, e o resto vira JPEG q95;
  - ICC e EXIF do original, XMP do Glowly e IPTC `DigitalSourceType` de edição com IA, salvo no `parametric`;
  - pasta padrão `~/Pictures/Glowly/AAAA-MM-DD/`.
- **Identidade (regra 3 da constituição):** nenhum modo entrega imagem que reprove as checagens contra o original, e toda mudança no pipeline traz testes que provam isso.

## Strategic Approach

### Solution Direction

A fase constrói o núcleo que transforma uma foto e um look numa imagem final, em três modos. O `parametric` aplica o `LookSpec` direto. O `faithful` aprende a luz e a cor de uma saída do modelo e as transfere para o original. O `lut` faz a mesma transferência, só que global. As três peças compartilham o espaço de trabalho em Oklab, os scopes da foto e a camada de textura.

A checagem trabalha em duas escalas. A saída do modelo é julgada na escala em que a grade aprende, porque a textura que o modelo redesenha nunca chega ao resultado. A imagem final é julgada contra o original no detalhe, como manda a constituição. A política de novas tentativas decide o que fazer com cada falha, sobre um gerador trocável. Nesta fase, ela roda só com o `agy` falso; o provedor de produção, o teto e a confirmação entram na F5.

A saída grava o resultado no formato do original, com os arquivos ao lado. O `glowly edit` expõe tudo sem gastar cota: o `parametric` direto, e o `faithful` e o `lut` a partir de uma saída do modelo já guardada. Os testes usam imagens sintéticas que imitam as saídas do E9. O QA local usa as fotos do conjunto no modo paramétrico, com rostos e segmentação reais.

### Experience Map

Não se aplica: a mudança não tem interface gráfica, só biblioteca e CLI, e o agente `ux-designer` não roda. O app de Mac é a F6.

### Key Design Decisions

| Decisão | Escolha | Trade-off | Porta |
| --- | --- | --- | --- |
| Escopo da `GLW-003` | Uma mudança com a F3 inteira do roadmap, mais a saída (P12) e o `glowly edit` sem cota. Ficam fora `generative`, cena, `auto`, compatibilidade física, referências, imagens de estilo, lote, pasta de job e cache, e o provedor de produção | Um canvas e um PR, e os IDs do roadmap ficam como estão; o canvas fica grande, do tamanho do da `GLW-002`. Dividir em duas mudanças deixa cada PR menor, mas renumera as fases 4 a 8 | pergunta |
| Tentativas de geração por foto (`max_attempts`) | Até 3 tarefas, como o brief, com o total de imagens mostrado antes (decisão do usuário na parada 1; a recomendação era 1 tarefa, com uma falha indo direto ao fallback) | Dá até duas chances de uma saída melhor, com a correção por região; cada uma gasta mais uma imagem da cota medida (cerca de 10 a cada 5 horas, ADR 0009) | pergunta |
| Saída de uma foto HEIC | No Mac, HEIC gravada pelo framework de imagem do sistema; fora do Mac, JPEG q95. O canvas escolhe entre a ferramenta `sips` e o pyobjc, conferindo ICC, EXIF e XMP | Cumpre o critério 4 da 1.0 nas fotos de iPhone sem codificador GPL. Pode pedir uma dependência só do macOS, e a forma de gravar os metadados ainda precisa ser provada | pergunta |
| Checagem da saída do modelo em duas escalas | P8 mede a estrutura da saída do modelo em baixa frequência, na escala das células da grade, mais landmarks, expressão e IoU das máscaras. Os SSIM de 0,80 a 0,90 do brief passam a valer para a P11, entre a imagem final e o original, no detalhe | Na escala fina, as 7 saídas `ok` do E9 (SSIM de 0,14 a 0,33, contra os 0,80 a 0,90 exigidos) reprovariam a composição e as regiões, e cada foto tenderia a gastar as 3 imagens para terminar no fallback. Os limiares grossos são iniciais, sem saída real para calibrar, e a F8 os corrige pela taxa de likes. A regra 3 da constituição continua valendo na P11 | veto |
| Espaço de trabalho | Display P3 linear em float32, que cobre o sRGB e as fotos de iPhone; Oklab para medir, misturar e ampliar; volta ao perfil do original na gravação | Não corta a gama das HEIC de iPhone; a leitura atual (sRGB em 8 bits) continua para o alinhamento e as métricas, e o caminho de entrada ganha uma segunda forma | veto |
| Significado dos números do `LookSpec` no motor | Alvos: o motor mede os mesmos números na foto (scopes) e leva a foto até o look na intensidade pedida, com limites; a textura entra por último | O mesmo look se adapta a fotos claras e escuras, e o número tem o mesmo sentido na análise de referências da F4. Um look de chave alta numa foto noturna puxa muito, e os limites seguram | veto |
| Grão e checagem final | A P11 mede a estrutura numa escala acima do tamanho do grão do look | O grão de filme não reprova a foto nem esconde uma mudança real; a escala sai do próprio `texture.grain.size` | veto |
| Segmentação | MediaPipe multiclass selfie segmenter (256 × 256, Apache-2.0, brief 14), refinado com o original como guia. O modelo é baixado só por comando explícito, com SHA-256 fixado, como o de rosto. O download e o hash, na geração, só com o seu ok | Cobre cabelo, pele, roupa e corpo sem dependência de código nova; as máscaras saem grossas e precisam do refino. Sem o modelo, `faithful` e `lut` param com a mensagem de setup, e o `parametric` segue sem a guarda de pele | veto |
| `glowly edit` sem cota | `--mode parametric` direto; `faithful` e `lut` só a partir de uma saída do modelo já guardada (`--from-model`). A geração pelo `agy` liga na F5, com teto, confirmação e canário | Toda a transferência fica usável e testável sem gastar imagem. Na F8, mudar a intensidade reaproveita a saída crua guardada em vez de gerar de novo | veto |
| Novas tentativas | A tabela da seção 10 vira dado, e a decisão é uma função pura do relatório 1; o laço roda sobre um gerador trocável, com o `agy` falso nos testes; a L8 entra em `edit.en.yaml` | Testável sem cota; o provedor de produção da F5 só pluga. A correção por região nunca é provada com o modelo real antes da F8 | veto |
| Modo `generative` | Fora da F3, de volta ao backlog para depois da F8 | As saídas do E9 (1200 px, textura redesenhada) reprovariam sempre a coluna `generative`; o modo fica para quando as notas mostrarem procura | veto |
| Testes e QA | Imagens sintéticas no formato do E9: saída de 1200 px a partir de 2048, textura redesenhada até o SSIM de gradiente cair para 0,14 a 0,33, grade conhecida por região, deriva de cor numa região (roupa) e um objeto novo. QA local com as fotos de `~/Pictures/Glowly Eval/`, só no modo paramétrico e na segmentação, sem gerar imagem e sem nada no repositório | Prova a transferência e a checagem sem cota nem foto de pessoa no git. A transferência sobre uma saída real fica para a F8 | veto |
| ADRs | O ADR 0002 passa a Aceito no PR da fase; um ADR novo registra a checagem em duas escalas | A decisão central do brief deixa de ser proposta, e o limiar que muda tem o motivo escrito | veto |
| Estrutura do código | Como a seção 18 do brief: `look/` (o motor paramétrico), `vision/` (Oklab, scopes, segmentação, grade, LUT e CDL) e `pipeline/` (checagens, tentativas, transferência, saída e edição) | Os nomes já apontam para o pipeline completo da F5 | reversível |
| Ajuste da grade | Sobre o original e a saída alinhada, os dois suavizados na escala das células, no tamanho da saída do modelo, com regularização puxando cada célula para a transformação global | A textura redesenhada vira ruído médio em vez de viés; perde-se um pouco de detalhe local de luz | reversível |
| Pasta e arquivos da saída | `~/Pictures/Glowly/AAAA-MM-DD/`, nome do original com sufixo do look, sem sobrescrever; `report.json`, `look.cube`, `look.cdl`, a saída crua do modelo e um antes e depois lado a lado | Segue o brief; a pasta de job com cache e `job_id` fica para a F5, junto da geração real | reversível |
| Versões | Pacote `0.3.0`; `data/VERSION` `0.3.0`, pelos arquivos de dados novos | Pré-1.0, como o SemVer prevê | reversível |

### Alternatives Considered

- **Manter os limiares do brief na escala fina para a saída do modelo:** com o que o E9 mediu, cada foto tenderia a gastar as 3 tarefas e terminar no fallback, sem que o modelo chegasse a ensinar a luz.
- **Gastar uma ou duas imagens da cota para ter uma saída real nos testes:** contraria a decisão de 2026-12-02 de não gastar cota até a F8. As imagens do E9 já foram apagadas da máquina.
- **Aplicar o `LookSpec` como deslocamento fixo, sem medir a foto:** mais simples, como um preset comum, mas o mesmo look sai claro demais numa foto clara e escuro demais numa escura, e o número deixa de significar o mesmo na F4.
- **Trabalhar em sRGB em 8 bits, como o laboratório:** menos código, mas corta a gama das HEIC de iPhone e perde precisão no TIFF de 16 bits.
- **Gravar HEIC pelo `pillow-heif`:** as rodas trazem o x265 em GPLv2, já recusado no brief.
- **Segmentar sem modelo, só pelos landmarks do rosto:** evita o download, mas não vê cabelo, roupa nem corpo, e as guardas do brief ficam sem base.
- **Dividir a F3 em histórias (`spdd-story`):** é a alternativa da pergunta 1.

## Risk & Gap Analysis

| Critério de aceite | Coberto pela direção? | Lacuna ou risco |
| --- | --- | --- |
| 1. `parametric` | sim | Sem a adaptação à cena (brief 7.5 e 7.6), que é da F4 |
| 2. `faithful` | parcial | Provado só com saídas sintéticas no formato do E9; a saída real fica para a F8 |
| 3. `lut` | sim | — |
| 4. Checagem da saída do modelo | parcial | Os limiares na escala grossa são iniciais, sem saída real para calibrar; o modelo de segmentação precisa do seu ok para baixar |
| 5. Checagem do resultado | sim | A linha de pele em Oklab e o valor de "estourado" saem no canvas, com fonte |
| 6. Novas tentativas e fallback | parcial | Padrão de até 3 tarefas por foto, decidido na parada 1; provado só com o `agy` falso |
| 7. Saída | parcial | HEIC pelo macOS, decidido na parada 1, com a forma (`sips` ou pyobjc) escolhida no canvas; o TIFF de 16 bits pede uma leitura nova; o termo exato do IPTC sai no canvas, com fonte |
| 8. Dados validados | sim | — |
| 9. Sem cota, sem rede, sem pessoas | sim | — |

- **Riscos:**
  - A saída real do modelo pode mudar cores locais de um jeito que nenhuma transformação suave reproduz, como brilhos redesenhados ou pele com outro matiz → a regularização puxa para a global, e as guardas de pele e roupa corrigem. A F8 mede pelos likes.
  - A ampliação de 1200 px para 4032 ou 8064 px pode criar halos nas bordas → a grade é aplicada com o próprio original como guia, e os testes trazem bordas duras e degraus de luminância.
  - Um original de 48 megapixels ocupa cerca de 576 MB por cópia em float32 → a aplicação roda em faixas, e o canvas fixa a meta de memória e de tempo.
  - Os looks são estimativas (`provenance: estimated`) e podem sair fortes demais no motor → limites por parâmetro, intensidade padrão de 0,7 e a calibração visual da F4.
  - O grão pode reprovar ou esconder uma mudança na checagem final → estrutura medida acima do tamanho do grão.
  - As máscaras do segmentador saem em 256 × 256 → refino guiado pelo original; a roupa que muda de cor além da grade recebe a global.
  - Patente sobre a grade bilateral → continua no backlog, a conferir antes da 1.0. A implementação é própria, a partir do artigo e da referência Apache-2.0 arquivada.
- **Lacunas:**
  - **O que só você pode autorizar:** o download do modelo de segmentação, que precisa do arquivo oficial para fixar o hash, e uma dependência só do macOS, se a HEIC for pelo pyobjc. O disco está com 31 GB livres (93% usado).
  - A adaptação do `parametric` à cena e a compatibilidade física da luz são da F4. Nesta fase, o motor aplica o look sem ler a cena.
  - A nota de like ou unlike é da F5 e da F6. O `report.json` só guarda o que ela vai precisar.
- **Quebra:** nenhuma. Os comandos são novos, o esquema do look não muda, `data/VERSION` sobe para `0.3.0` pelos arquivos de dados novos, e o texto das seções 9.1 e 10 do brief muda junto do ADR novo.

## Decisões do usuário na parada 1 (2026-12-02)

- **Escopo:** uma mudança só, como recomendado: a F3 inteira do roadmap, mais a saída (P12) e o `glowly edit` sem cota. Os IDs do roadmap ficam como estão.
- **Tentativas por foto:** até 3, como o brief, e não o padrão de 1 recomendado. O total de imagens continua aparecendo antes de gastar (backlog), e cota esgotada ou bloqueio de segurança nunca repetem.
- **Saída de uma HEIC:** HEIC pelo framework de imagem do macOS, como recomendado, e JPEG q95 fora do Mac. O canvas escolhe entre `sips` e pyobjc, e uma dependência nova só entra com o ok do usuário para baixar.
- **Canvas:** seguir para o REASONS Canvas.
- **Decisões de porta `veto`:** nenhuma vetada.
