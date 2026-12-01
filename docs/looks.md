# Looks

O catálogo do Glowly. Cada look tem um codinome que descreve a luz e a cor, nunca o nome de uma pessoa ([ADR 0004](adr/0004-name-looks-by-codename-never-by-artist.md)). Os parâmetros abaixo são o ponto de partida da fase 1; na fase 4 cada look é medido pela análise de referências, roda no conjunto de avaliação e só vira `core` com aprovação visual. Quando os arquivos de `data/looks/` existirem, esta página passa a ser gerada por `glowly data docs`.

- **Transferível:** quanto do look uma edição só de luz e cor consegue levar sem mudar a cena. `total`; `parcial` quando parte do look depende de flash, cenário ou figurino.
- **Procedência:** `estimated` (estimativa a calibrar), `recipe` (receita de simulação de filme publicada, com valores) ou `measured` (medido pela análise de referências).

## Núcleo da 1.0

| Codinome | Look | Cenas em que combina | Onde falha | Transferível | Procedência |
| --- | --- | --- | --- | --- | --- |
| `riviera` | Sol forte de verão, cor natural e quente, azuis de mar contidos, sombras firmes, sem grão | praia, cidade costeira, mesa ao ar livre | noite, nublado, interior com luz mista | total | estimated |
| `poolside` | Diapositivo luminoso dos anos 60, turquesa de piscina e mar, pele quente, pretos firmes; variante `poolside-faded` com pretos levantados e grão fino | piscina, resort, terraço ao sol suave | noite, meio-dia duro, cidade | total | estimated |
| `alpine` | Grade sutil e atemporal, pele fiel, verdes contidos, contraste médio, sem grão aparente | montanha, lago, neve, floresta | noite urbana, interior com luz mista | total | estimated |
| `ember` | Contraluz quente de pôr do sol, meios-tons levemente clareados, altas luzes limpas, sombras profundas no contraluz; variante `fjord` com os tons frios do crepúsculo | contraluz, pôr do sol, paisagem fria, crepúsculo | meio-dia duro, interior | total | estimated |
| `neon` | Noite levantada, sombras ciano e azuis, luzes magenta e laranja saturadas, ruído limpo | rua à noite com letreiros, chuva, reflexos | dia, praia, luz de janela | total | estimated |
| `umbrella` | Dia nublado, saturação geral baixa com vermelhos e laranjas preservados, sombras levemente magenta, curva suave, bruma nas altas luzes, grão médio | nublado, chuvisco, um ponto de cor | sol duro, cena colorida em tudo | total | estimated |
| `prism` | Blocos de cor puros e saturados, contraste entre complementares, pretos densos com cor, altas luzes limpas, grão moderado | muros, vitrines, interiores de cor forte | cenas cinzentas, cores sujas | total | estimated |
| `asphalt` | Preto e branco de contraste extremo, pretos cortados, altas luzes estouradas, grão grosso | rua, noite, flash, cena urbana crua | retrato de pele delicada | total | estimated |
| `petal` | Alto-key, exposição acima, pretos levantados, pastéis com saturação baixa, ciano suave nas altas luzes, grão leve | manhã, janela, cenas calmas | noite urbana | total | estimated |
| `linen` | Luz natural, cor suave de médio formato, neutra a levemente quente, contraste baixo, grão visível, pele sem brilho | viagem, interior com janela, retrato ao ar livre | noite urbana | total | estimated |
| `honey` | Negativo colorido ISO 400: sombras abertas, contraste baixo, saturação um pouco acima, balanço quente-amarelado, pele suave, grão fino, exposição um pouco acima | retrato e viagem de dia, luz suave | noite com luz mista | total | recipe |
| `tungsten` | Filme de cinema balanceado para tungstênio: balanço frio, saturação alta, altas luzes fortes, grão forte e halation vermelha só em volta das fontes de luz | neon, rua à noite, interior de bar | sol de meio-dia | total | recipe |

## Beta

| Codinome | Look | Cenas | Transferível |
| --- | --- | --- | --- |
| `boulevard` | Diapositivo vivo de rua, saturação média-alta, sombras densas e quentes, pretos levemente levantados, grão fino | rua de dia ao sol baixo | total |
| `sunlit` | Quente e saturado, pele luminosa e rica, céu e grama vivos, contraste médio | retrato ao ar livre de dia | total |
| `fern` | Cromo clássico contido, verdes dessaturados, pele quente suave, contraste baixo-médio | retrato ao ar livre, floresta | total |
| `windowsill` | Luz de janela quente e macia, sombras abertas, grão fino | selfie e retrato interno | total |
| `marigold` | Quente e "punchy", amarelos e laranjas vivos, altas luzes amareladas, grão médio | verão, fim de tarde | total |
| `flashbulb` | Pele com brilho de flash, fundo 1 a 1,5 ponto mais escuro, cor levemente lavada, contraste médio-alto no rosto | festa, noite, interior | parcial |
| `pocketcam` | Câmera compacta dos anos 2000: altas luzes estouradas na pele, vinheta forte, sombras esmagadas, desvio leve de magenta ou verde, ruído | festa, noite | parcial |
| `rosewater` | Rosado e onírico, bruma nas altas luzes, pastéis com toques de neon, grão visível | retrato, interior | parcial |
| `fairylight` | Rosa e azul, pretos esmagados, contraste e sombras suaves, saturação controlada na pele | retrato noturno com luzes ao fundo | parcial |
| `timber` | Meios-tons quentes, sombras frias, cores profundas, verdes baixos, grão de filme | outono, rua, retrato | total |
| `velvet` | Saturação alta, pretos profundos, sombras azul-petróleo e altas luzes laranja | retrato com fundo liso | parcial |
| `canvas` | Pictórico: pretos profundos, meios-tons dessaturados e frios, vinheta | retrato | parcial |
| `heirloom` | Luxo silencioso: contraste baixo, realces contidos, sombras e pretos levantados, vibrance baixa, verdes e azuis dessaturados, sombras cinza-frio, realces marfim, grão leve | viagem, interiores clássicos | total |
| `matte` | Desbotado: balanço levemente quente e magenta, pretos levantados, topo da curva baixado, saturação baixa, grão | lifestyle, interior | total |
| `slate` | Escuro e moody: curva em S, verdes e azuis dessaturados, laranjas luminosos, grão | rua, outono, dia nublado | total |
| `airy` | Claro e leve: balanço levemente quente, pretos pouco levantados, verdes baixos, laranjas luminosos, grão mínimo | casamento, lifestyle, interior claro | total |
| `glacier` | Frio, escuro e cinematográfico, azuis dominantes | paisagem, cidade | total |
| `violet` | Violeta e retrô, com a pele preservada | retrato, lifestyle | total |
