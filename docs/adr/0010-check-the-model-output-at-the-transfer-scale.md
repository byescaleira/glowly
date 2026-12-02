# 0010. Checar a saída do modelo na escala da transferência e o resultado no detalhe

- **Estado:** Aceito
- **Data:** 2026-12-02
- **Mudança:** [`GLW-003`](../../spdd/prompt/GLW-003-202612020907-[Feat]-color-engine-and-checks.md)

## Contexto

O brief (seção 9.1) checa a saída do modelo contra o original com SSIM de gradiente na escala fina:
- composição ≥ 0,80;
- rosto ≥ 0,90;
- cabelo e roupa ≥ 0,85.

Com menos de 60% de pixels válidos, a checagem pede nova tentativa. O E9 real de 2026-12-02 ([ADR 0009](0009-record-the-e9-run-as-inconclusive-by-image-quota.md)) mediu as 7 saídas `ok`:
- 1200 px no lado maior;
- enquadramento dentro do limite em todas;
- landmarks do rosto com erro de 0,005 a 0,020;
- SSIM de gradiente de 0,14 a 0,33, porque o modelo redesenha a textura enquanto muda luz e cor.

No modo `faithful`, essa textura nunca chega ao resultado: a grade bilateral aprende só a transformação de cor em células de dezenas de pixels, e todo detalhe vem do original ([ADR 0002](0002-transfer-light-and-color-onto-the-original.md)). Na escala fina, toda saída como as do E9 reprovaria, e cada foto gastaria as 3 tarefas para terminar no fallback. Cada tarefa é uma imagem de uma cota de cerca de 10 imagens a cada 5 horas.

## Decisão

- Meça a saída do modelo (etapa P8) na escala em que a grade aprende:
  - as duas imagens reduzidas a 256 px no lado maior;
  - o SSIM de gradiente por pixel para a composição, as manchas novas e a estrutura do rosto, do cabelo e da roupa;
  - mais o enquadramento, os landmarks, a expressão e a sobreposição (IoU) das máscaras de cabelo, roupa e corpo.

  Os números iniciais são os do brief: 0,80, 0,90, 0,85, 0,92, 0,95, 0,97, manchas de até 0,5% da área e 60% de pixels válidos. Eles vivem em `data/rules/qc.yaml`.
- Meça a imagem final (etapa P11) contra o original no detalhe, com os mesmos limiares do brief e a análise em até 2048 px no lado maior. Antes da comparação, aplique uma suavização do tamanho do grão do look, para que o grão de filme não reprove a foto nem esconda uma mudança. Uma reprovação aqui é bug: nenhuma imagem editada é gravada.
- Os limiares das duas escalas são iniciais. A F8 os corrige pela taxa de aprovação do usuário (constituição, regra 8).

## Consequências

- O modelo volta a ensinar a luz nas saídas como as do E9, e a nova tentativa fica para o que muda a cena de verdade: enquadramento, objetos e forma das pessoas.
- A regra 3 da constituição continua valendo, agora na P11, entre o que se entrega e o original.
- Não há saída real do modelo para calibrar a escala grossa antes da F8, porque as imagens do E9 não estão mais na máquina. Os testes usam imagens sintéticas no formato do E9.
- As seções 5 (P8 e P11) e 9.1 do brief mudam junto com este ADR.

## Alternativas consideradas

- **Manter a escala fina na saída do modelo:** reprova toda saída medida no E9 e gasta a cota sem resultado.
- **Baixar os limiares da escala fina até caber o E9 (por exemplo, SSIM ≥ 0,1):** deixa passar objeto novo e rosto mudado, porque a textura redesenhada esconde a diferença de forma.
- **Checar só o enquadramento e os rostos:** não vê objeto novo, roupa nem cabelo, que o brief exige.
