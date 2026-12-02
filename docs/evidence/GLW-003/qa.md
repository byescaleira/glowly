# QA da GLW-003: motor de cor e checagem

Roteiro manual da definição de pronto, rodado em 2026-12-02 neste Mac, sem nenhuma chamada ao `agy` e sem gastar cota. Fotos, saídas e caminhos ficam fora do repositório; aqui entram só os ids das fotos (o nome da subpasta do conjunto) e métricas.

## Roteiro

1. **Modelos de visão.** `glowly lab setup` com os dois modelos no cache: o de rosto e o segmentador, este baixado uma vez com o ok do usuário, com 16.371.837 bytes, SHA-256 fixado e licença Apache-2.0 conferida na API do Hugging Face. **Resultado:** passou.
2. **Edições nas 6 fotos de `~/Pictures/Glowly Eval/`** (5 HEIC de celular e uma JPEG de 960 px):
   - `glowly edit` no `parametric` com `umbrella` e com `neon`;
   - `glowly edit --mode faithful --from-model`, com uma saída simulada da própria foto: o look renderizado, a foto reduzida a 1200 px, suavizada em 2,5 px e com textura nova de amplitude 0,03.

   As saídas ficam em `~/Pictures/Glowly/2026-12-02/`. **Resultado:** passou. As 24 edições passaram na checagem final: 23 no modo pedido e 1 `faithful` entregue como `lut`, depois de reprovar a checagem final. A HEIC voltou HEIC, e a JPEG voltou JPEG.
3. **Desempenho sem carga**, em fotos sintéticas, com abertura do Python e dos modelos e com `/usr/bin/time -l`:

   | Caso | Tempo de relógio | CPU | Pico de memória | Meta |
   | --- | --- | --- | --- | --- |
   | `parametric`, 12 MP (4032 × 3024) | 10,3 s | 6,4 s | 1,68 GB | até 12 s |
   | `faithful` de uma saída de 1200 px, 12 MP | 17,2 s | 10,6 s | 1,52 GB | até 20 s |
   | `parametric`, 48 MP (8064 × 6048) | 31,2 s | 15,8 s | 1,97 GB | até 3 GB de memória |

   **Resultado:** passou. As metas foram ajustadas ao medido com o ok do usuário; eram 6 s e 10 s.

## Edições

As colunas, em ordem: foto, look, modo pedido, modo entregue, checagem final, look × modelo (ΔE2000 na escala da grade), fatia válida na P8, falhas regionais na P8, formato e avisos.

| Foto | Look | Pedido | Entregue | Checagem final | Look × modelo | Válidos | Falhas na P8 | Formato | Avisos |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 01-closeup-interior_natural | umbrella | parametric | parametric | passou | — | — | — | .heic | — |
| 01-closeup-interior_natural | umbrella | faithful | faithful | passou | 1.75 | 0.72 | face, hair, clothes | .heic | — |
| 01-closeup-interior_natural | neon | parametric | parametric | passou | — | — | — | .heic | skin corrected |
| 01-closeup-interior_natural | neon | faithful | faithful | passou | 2.54 | 0.83 | hair, clothes | .heic | skin corrected |
| 02-medium-interior_artificial | umbrella | parametric | parametric | passou | — | — | — | .heic | — |
| 02-medium-interior_artificial | umbrella | faithful | faithful | passou | 1.83 | 0.98 | hair, objects | .heic | — |
| 02-medium-interior_artificial | neon | parametric | parametric | passou | — | — | — | .heic | skin corrected |
| 02-medium-interior_artificial | neon | faithful | faithful | passou | 2.41 | 1.00 | hair | .heic | skin corrected |
| 03-full_body-interior_artificial | umbrella | parametric | parametric | passou | — | — | — | .heic | — |
| 03-full_body-interior_artificial | umbrella | faithful | faithful | passou | 1.82 | 0.99 | hair, body | .heic | — |
| 03-full_body-interior_artificial | neon | parametric | parametric | passou | — | — | — | .heic | skin corrected |
| 03-full_body-interior_artificial | neon | faithful | faithful | passou | 2.77 | 0.99 | hair, body | .heic | skin corrected |
| 04-group-restaurant | umbrella | parametric | parametric | passou | — | — | — | .heic | — |
| 04-group-restaurant | umbrella | faithful | faithful | passou | 1.92 | 0.79 | hair, clothes, body | .heic | — |
| 04-group-restaurant | neon | parametric | parametric | passou | — | — | — | .heic | skin corrected |
| 04-group-restaurant | neon | faithful | faithful | passou | 2.64 | 0.76 | face, hair, clothes, body | .heic | skin corrected |
| 05-medium-interior_artificial | umbrella | parametric | parametric | passou | — | — | — | .heic | — |
| 05-medium-interior_artificial | umbrella | faithful | faithful | passou | 1.98 | 0.96 | hair, clothes, body | .heic | — |
| 05-medium-interior_artificial | neon | parametric | parametric | passou | — | — | — | .heic | — |
| 05-medium-interior_artificial | neon | faithful | lut | passou | 1.26 | 0.96 | hair, clothes, body | .heic | faithful failed the identity check |
| 06-closeup-restaurant | umbrella | parametric | parametric | passou | — | — | — | .jpg | — |
| 06-closeup-restaurant | umbrella | faithful | faithful | passou | 2.33 | 0.87 | face, hair | .jpg | — |
| 06-closeup-restaurant | neon | parametric | parametric | passou | — | — | — | .jpg | skin corrected |
| 06-closeup-restaurant | neon | faithful | faithful | passou | 2.69 | 0.82 | face, hair, body | .jpg | skin corrected |

## O que o QA mudou na fase

- **Primeira rodada:** 4 de 12 edições paramétricas não foram gravadas. A expressão (blendshapes do MediaPipe) mudava de 0,17 a 0,42 só com a recoloração, com os landmarks parados (de 0,007 a 0,018). Com o ok do usuário, a checagem final passou a reprovar o rosto pelos landmarks, e a expressão foi para o relatório.
- **Desempenho:** o `parametric` de 12 MP levava 14 s; com as conversões em float32 e uma segmentação por foto, caiu para 10,3 s.
- **Simulação:** a primeira simulação, com textura de amplitude 0,08, não alinhava nem com a foto original em 3 casos. A rodada final usa 0,03. No E9 real, as 7 saídas alinharam.

## O que não foi verificado

- **A transferência sobre uma saída real do Nano Banana:** as imagens do E9 não estão mais na máquina, e a fase não gasta cota. Fica para a F8.
- **Os tempos das 24 edições:** de 4 a 44 s, medidos com testes rodando ao mesmo tempo. Valem só os tempos sem carga da tabela de desempenho.
- **A aprovação visual das saídas:** cabe ao usuário, olhando `~/Pictures/Glowly/2026-12-02/`.
