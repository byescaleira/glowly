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
  - o termo de contraste e estrutura do SSIM sobre a luminância, por pixel, depois de uma suavização de σ 1 px, com janela gaussiana de σ 1,5 e piso de ruído de 0,02, para a composição, as manchas novas e a estrutura do rosto, do cabelo e da roupa. O termo ignora a média local, que a grade muda, e o piso faz a textura fraca redesenhada nas áreas lisas valer como igual;
  - mais o enquadramento, os landmarks, a expressão e a sobreposição (IoU) das máscaras de cabelo, roupa e corpo.

  Os números iniciais são os do brief: 0,80, 0,90, 0,85, 0,92, 0,95, 0,97, manchas de até 0,5% da área e 60% de pixels válidos. Eles vivem em `data/rules/qc.yaml`.
- Meça a imagem final (etapa P11) contra o original no detalhe, em até 2048 px no lado maior, depois de uma suavização do tamanho do grão do look, pela correlação local da luminância (o termo de estrutura do SSIM, com piso de 0,01). Ela não muda com uma curva tonal nem com uma grade local, e cai onde algo mudou de lugar. A imagem reprova com média global abaixo de 0,80, com uma mancha de correlação abaixo de 0,5 maior que 0,5% da foto ou que 5% do rosto, do cabelo ou da roupa, ou com landmarks fora do limite. A expressão (blendshapes) fica só no relatório: na imagem final a geometria vem do original, e no QA com fotos reais só recolorir movia os blendshapes de 0,17 a 0,42 com os landmarks parados. Uma reprovação aqui é bug: nenhuma imagem editada é gravada. Na geração, o SSIM de gradiente dava cerca de 0,6 só pela curva de um look sobre textura fina e reprovava os 32 looks; com a correlação, os 32 passam e um bloco deslocado cai para 0,14.
- Meça o look contra o modelo (o ΔE2000 de no máximo 4 do critério 3 da 1.0) também na escala da transferência, com as duas imagens em 256 px e suavizadas em 1 px: pixel a pixel, a textura redesenhada dá 6,5 até numa transferência perfeita, e na escala grossa o resultado sintético fica em 1,96.
- Os limiares das duas escalas são iniciais. A F8 os corrige pela taxa de aprovação do usuário (constituição, regra 8).

Na geração, o SSIM de gradiente que este ADR previa para a escala grossa reprovou a saída sintética no formato do E9, mesmo suavizado: composição 0,84, três manchas falsas e roupa 0,56. O termo de contraste e estrutura passou nela, com composição 0,89 e roupa 0,97, e reprovou o disco novo, a metade trocada e o rosto deslocado. Numa textura redesenhada com SSIM de gradiente fino de 0,30, a composição ficava em 0,82, rente ao limiar, e foi a 0,95 com a suavização de σ 1 px. A troca e a suavização entraram por `spdd-prompt-update` antes do merge da `GLW-003`, com o ok do usuário.

## Consequências

- O modelo volta a ensinar a luz nas saídas como as do E9, e a nova tentativa fica para o que muda a cena de verdade: enquadramento, objetos e forma das pessoas.
- A regra 3 da constituição continua valendo, agora na P11, entre o que se entrega e o original.
- Não há saída real do modelo para calibrar a escala grossa antes da F8, porque as imagens do E9 não estão mais na máquina. Os testes usam imagens sintéticas no formato do E9.
- As seções 5 (P8 e P11) e 9.1 do brief mudam junto com este ADR.

## Alternativas consideradas

- **Manter a escala fina na saída do modelo:** reprova toda saída medida no E9 e gasta a cota sem resultado.
- **Baixar os limiares da escala fina até caber o E9 (por exemplo, SSIM ≥ 0,1):** deixa passar objeto novo e rosto mudado, porque a textura redesenhada esconde a diferença de forma.
- **Checar só o enquadramento e os rostos:** não vê objeto novo, roupa nem cabelo, que o brief exige.
