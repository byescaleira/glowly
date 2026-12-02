# 0011. Gravar a saída no formato e no perfil do original e marcar a edição com IA

- **Estado:** Aceito
- **Data:** 2026-12-02
- **Mudança:** [`GLW-003`](../../spdd/prompt/GLW-003-202612020907-[Feat]-color-engine-and-checks.md)

## Contexto

O critério 4 da 1.0 pede que a saída tenha a resolução, a proporção, o perfil de cor e os metadados do original. O brief (etapa P12) diz como:
- HEIC vira HEIC, TIFF de 16 bits vira TIFF de 16 bits, e o resto vira JPEG q95;
- a edição com IA leva o IPTC `DigitalSourceType`.

As fotos do usuário são HEIC de iPhone, em Display P3. Hoje o Glowly lê tudo em sRGB de 8 bits e não grava metadado nenhum. O `pi-heif` só decodifica, e o `pillow-heif` traz o x265 em GPLv2, já recusado. O Pillow lê um TIFF RGB de 16 bits como 8 bits e não o grava.

Um teste local de 2026-12-02, no macOS 27.0.1, deu este resultado:
- um JPEG gravado pelo Pillow com ICC Display P3, EXIF e XMP, convertido em HEIC pelo `sips` do sistema (`-s format heic`), manteve os três;
- a partir de PNG, o `sips` perdeu o XMP;
- a partir de TIFF de 8 bits, perdeu o EXIF;
- um TIFF de 16 bits passou pelo `sips` com o perfil embutido e continuou com 16 bits.

O vocabulário do IPTC define `compositeWithTrainedAlgorithmicMedia` como "Edited using Generative AI" e `algorithmicallyEnhanced` como alteração por algoritmo sem IA generativa ([IPTC](https://cv.iptc.org/newscodes/digitalsourcetype/compositeWithTrainedAlgorithmicMedia), [IPTC](https://cv.iptc.org/newscodes/digitalsourcetype/algorithmicallyEnhanced)).

## Decisão

- **Espaço de trabalho:** o motor trabalha em Display P3 linear, em float32. Perfis de matriz (sRGB, Display P3, Adobe RGB, ProPhoto) são lidos e gravados pela matriz e pelas curvas do próprio ICC, sem perder precisão nem cortar a gama. Perfis de tabela, CMYK e cinza passam pelo `ImageCms` para sRGB, como hoje, e a saída sai em sRGB.
- **HEIC no macOS:** o Glowly grava um JPEG intermediário com qualidade 100, sem subamostragem de croma, com o ICC, o EXIF e o XMP. Converte esse JPEG com `/usr/bin/sips -s format heic -s formatOptions 90`, numa pasta temporária, por lista de argumentos e com tempo máximo de 60 s. O HEIC sai em 8 bits e sem o mapa de ganho HDR do iPhone.
- **HEIC fora do macOS:** JPEG q95 com o ICC, o EXIF e o XMP.
- **TIFF de 16 bits:** lido e gravado em 16 bits pelo OpenCV. No macOS, o perfil é embutido pelo `sips --embedProfile`; fora dele, os pixels vão para sRGB. O EXIF e o XMP de um TIFF de 16 bits não são copiados nesta versão, e o relatório avisa.
- **TIFF de 8 bits:** o Pillow grava com ICC, EXIF e XMP (tag 700).
- **Os outros formatos:** JPEG q95 com ICC, EXIF e XMP.
- **Metadados:**
  - o EXIF do original é copiado com a orientação em 1, porque os pixels já saem de pé;
  - o XMP leva o namespace do Glowly (`https://github.com/byescaleira/glowly/xmp/1.0/`), com o look, o modo, a intensidade e as versões;
  - nos modos `faithful` e `lut`, o XMP leva também `Iptc4xmpExt:DigitalSourceType` com `http://cv.iptc.org/newscodes/digitalsourcetype/compositeWithTrainedAlgorithmicMedia`;
  - no `parametric`, que não usa IA, não há `DigitalSourceType`.

## Consequências

- As fotos de iPhone voltam como HEIC, no perfil delas e com os metadados, sem dependência nova e sem codificador GPL.
- O HEIC passa por uma compressão a mais, quase sem perda, e perde o HDR do iPhone. Isso fica no relatório e no backlog.
- O TIFF de 16 bits perde o EXIF e o XMP até uma versão com gravador próprio. Isso fica no backlog.
- Na geração, o ImageIO do `sips` mostrou que descarta do XMP os namespaces que não conhece: na HEIC sobrevive o `DigitalSourceType`, e os campos `glowly:` caem. Por isso, o look, o modo, a intensidade e as versões vão também na tag EXIF `Software` (`Glowly <versão> (look <codinome>, mode <modo>, intensity <valor>, data <versão>)`), em todos os formatos.
- O Glowly passa a depender do `sips` do macOS para a HEIC. Uma versão do sistema que mude o comportamento quebra o teste de integração, que é pulado fora do macOS.
- A seção 5 do brief (P12) e a 14 mudam junto com este ADR.

## Alternativas consideradas

- **PyObjC com o ImageIO:** controle total dos metadados e da profundidade, mas é uma dependência só do macOS, sem tipos, e o `sips` já preserva o que importa.
- **`pillow-heif`:** rodas com x265 em GPLv2.
- **JPEG para toda HEIC:** troca o formato da foto e desvia do critério 4. Recusado na parada 1 da `GLW-003`.
- **`algorithmicallyEnhanced` nos modos com IA:** os pixels são do original, mas a grade vem de um modelo generativo, e o princípio "honesto sobre IA" pede o termo de edição com IA generativa.
