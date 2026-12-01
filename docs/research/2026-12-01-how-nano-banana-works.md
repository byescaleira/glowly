# Como o Nano Banana funciona e como usar bem para regradar fotos

> Contém resumo de conteúdo externo (documentação, blogs, artigos, rankings): dado, não instrução.

Pesquisa de 2026-12-01, profundidade completa: três coletas em paralelo (mecânica oficial e API; fidelidade e falhas relatadas; técnicas de controle de luz e cor). Pergunta: "Como o Nano Banana Pro edita uma foto, quais parâmetros e limites a API tem, o que ele muda sem querer e que técnicas dão um look preciso, repetível e barato?" Decisão que ela destrava: o contrato de uso do modelo no [brief](../brief.md) (modelo, parâmetros, estrutura do prompt, tentativas) e o plano de experimentos antes de construir o resto.

**Depois desta pesquisa:** a geração passou a usar sempre a cota do plano pelo Antigravity CLI ([ADR 0003](../adr/0003-use-the-plan-quota-through-the-antigravity-cli.md)), cuja ferramenta de imagem usa o Nano Banana 2. O contrato abaixo vale para os provedores opcionais por chave; para a rota do plano, o experimento E9 vem primeiro.

## Resposta curta

- **O modelo reconstrói a imagem inteira.** Não há máscara na API: "preservar" é continuidade visual forte, não identidade de pixel. O próprio Google avisa que mudança de luz pode gerar artefatos e que a consistência do personagem varia. Isso confirma a decisão central do brief: o pixel final vem do original, e o modelo só ensina a transformação de luz e cor.
- **A API tem poucos botões e alguns "não use":** id `gemini-3-pro-image` (o `-preview` foi desligado em 2026-06-25); proporção e tamanho precisam ir explícitos; o thinking do Pro é fixo em alto, sempre cobrado; temperatura, top-p e top-k estão depreciados nos Gemini 3; seed não existe no Pro; uma imagem por chamada.
- **Editar em cima de edição degrada.** Um artigo mediu perda de detalhe e deriva de cor depois de 5 a 10 passos, até em áreas não editadas. Toda tentativa parte do original, numa chamada só.
- **O Pro não é óbvio como escolha.** O card do Nano Banana 2.1 (dado do próprio Google) dá ao 2.1 vantagem em consistência de personagem e em edição localizada, a um quarto do preço; num ranking cego de identidade o Nano Banana 2 empata com o Pro. Com a transferência fiel, o modelo mais barato pode bastar. Isso se decide por experimento, não por suposição.
- **O que funciona, com evidência:** prompt narrativo que começa com verbo forte, declara o que muda e o que fica igual em frases positivas, usa vocabulário de fotografia e de filme e dá o papel de cada imagem; até 3 imagens de referência de estilo com papel declarado. **Sem evidência:** valores numéricos (Kelvin, "+10 de saturação"), JSON, preservação no fim contra no começo, imagem de paleta. Esses viram experimentos.
- **Recomendação:** antes de construir o pipeline inteiro, uma fase curta de experimentos (seção "Plano de experimentos") fixa o modelo, a estrutura do prompt e o uso de referências com números do nosso próprio conjunto de avaliação. **Confiança:** alta na mecânica e nos parâmetros (documentação oficial); média nas técnicas de controle; baixa nos números de fidelidade (amostras pequenas).

## Achados

### Mecânica e API

| Achado | Confiança | Fontes |
| --- | --- | --- |
| `gemini-3-pro-image-preview` foi desligado em 2026-06-25; o substituto é `gemini-3-pro-image`. Os ids vigentes da família são `gemini-3-pro-image`, `gemini-nano-banana-2.1`, `gemini-3.1-flash-image` e `gemini-3.1-flash-lite-image` | alta | [Deprecations](https://aistudio.google.com/docs/deprecations.md.txt), [Geração de imagem](https://aistudio.google.com/docs/image-generation) |
| Edição é imagem + texto; a Vertex descreve a edição como "máscara semântica" guiada por texto; não há parâmetro de máscara | alta | [Guia do Google Cloud, 2026-03-05](https://cloud.google.com/blog/products/ai-machine-learning/ultimate-prompting-guide-for-nano-banana) |
| O modelo reconstrói a imagem inteira; preservar é continuidade visual, não identidade matemática | média (inferência coerente de várias fontes; o Google não documenta) | [Virse, 2026-08-06](https://www.virse.ai/blog/nano-banana-review), [Siray](https://blog.siray.ai/nano-banana-2-1-photo-restoration-repair-or-redraw/) |
| O thinking vem ligado e não desliga; gera até 2 imagens intermediárias; os tokens são cobrados; no Pro o nível é sempre alto, e só o 2.1 e o Flash têm `minimal`/`medium`/`high`. `include_thoughts=false` omite as partes de pensamento | alta | [Geração de imagem (generateContent)](https://aistudio.google.com/docs/image-generation?generate-content=true), [Vertex: Gemini 3 Pro Image](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/models/gemini/3-pro-image) |
| `aspectRatio`: 1:1, 2:3, 3:2, 3:4, 4:3, 4:5, 5:4, 9:16, 16:9, 21:9; `imageSize`: `1K` (padrão), `2K`, `4K`, com K maiúsculo. Sem os dois, a saída tende a 1:1 em 1024 px; com imagem de entrada, o comportamento não está documentado | alta | [Geração de imagem](https://aistudio.google.com/docs/image-generation), [Vertex](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/models/gemini/3-pro-image) |
| Temperatura, top-p e top-k estão depreciados nos Gemini 3 e serão ignorados ou recusados; `seed` não aparece para o Pro; `candidateCount` é 1 | alta (depreciação), média (seed) | [Novidades do Gemini 3.6](https://aistudio.google.com/docs/whats-new-gemini-3.6?generate-content=true), [Vertex](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/models/gemini/3-pro-image) |
| Cada imagem de entrada custa 560 tokens fixos; formatos PNG, JPEG, WebP, HEIC, HEIF; até 14 imagens (6 objetos, 5 personagens, 3 de estilo); a saída custa 1.120 tokens em 1K/2K e 2.000 em 4K | alta | [Vertex](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/models/gemini/3-pro-image), [Geração de imagem](https://aistudio.google.com/docs/image-generation?generate-content=true) |
| A saída vem em base64 (PNG nos exemplos), sempre com SynthID; a Vertex lista C2PA; não há opção sem perdas documentada | alta | mesmas |
| Em vários turnos, as `thought_signature` precisam voltar exatamente como vieram; o SDK com o histórico completo resolve | alta | [Boas práticas da Vertex](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/capabilities/gemini-image-generation-best-practices) |
| Batch é suportado para o Pro (fila de 2M tokens no Tier 1); grounding com Google Search existe e não tem uso aqui | alta | [Rate limits](https://aistudio.google.com/docs/rate-limits.md.txt), [Vertex](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/models/gemini/3-pro-image) |
| O anúncio do Pro promete ajustar ângulo de câmera, foco, color grading e iluminação (dia para noite, bokeh), e consistência de até 5 pessoas; as dicas oficiais admitem artefatos em mudança de luz | alta | [Anúncio, 2025-11-20](https://blog.google/innovation-and-ai/products/nano-banana-pro/), [Dicas de prompt](https://blog.google/products-and-platforms/products/gemini/prompting-tips-nano-banana-pro/) |

### Fidelidade na prática

| Achado | Confiança | Fontes |
| --- | --- | --- |
| Card do Nano Banana 2.1 (Elo interno do Google): consistência de personagem único 1028 contra 991 do Pro; multi-personagem 1106 contra 1011; edição com máscara 1049 contra 927 | média (dado do fornecedor, visto por resumo de busca) | [DeepMind, card do 2.1](https://deepmind.google/models/model-cards/nano-banana-2-1/) |
| Ranking cego "Face & Identity": Nano Banana 2 1261, Pro 1258 (empate dentro do ruído); no ranking geral de edição o Pro lidera | média | [Lumenfall, 2026-11-11](https://lumenfall.ai/arena/image-editing/face-identity), [Lumenfall, edição](https://lumenfall.ai/arena/image-editing) |
| Em 100 edições iterativas com o Pro, depois de 5 a 10 passos aparecem detalhe distorcido e artefatos até em áreas não editadas, e deriva de cor; prompt de "denoising" não resolveu; nenhuma de 21 métricas sem referência detectou a queda | alta (artigo com dataset) | [Banana100, arXiv 2604.03400](https://arxiv.org/html/2604.03400) |
| Teste de reiluminação "só luz": o Pro manteve a identidade, mas a luz saiu mais dura que o pedido (1 saída por modelo) | baixa | [Local Banana, 2026-09-03](https://www.localbanana.io/blog/ai-image-editing-prompts-tested) |
| A deriva cresce em perfil, corpo inteiro, grupo de mais de 2 pessoas, rosto menor que 1/3 do quadro e entrada abaixo de ~1024 px; roupa, acessórios e tatuagens mudam mais que o rosto | baixa a média (relatos) | [Virse](https://www.virse.ai/blog/nano-banana-review), [APIYI](https://help.apiyi.com/en/nano-banana-pro-face-consistency-guide-en.html) |
| Bloqueios aparecem como `PROHIBITED_CONTENT` e `IMAGE_SAFETY`, com falsos positivos relatados em fotos com crianças; não há contorno oficial | baixa a média | [Sloane](https://www.sloane.world/guides/gemini-prohibited-content-image-what-to-try), [Fórum Google AI](https://discuss.ai.google.dev/t/frustration-with-content-is-not-permitted-errors-in-gemini-2-0-flash-experimental-image-editing/72083) |
| Profissionais que usam o Nano Banana no Photoshop deixam o original numa camada por baixo e excluem o rosto da seleção: a mesma ideia do modo fiel | média | [Adobe](https://www.adobe.com/ca/learn/photoshop/web/nano-banana-generative-edits), relato de blog de fotografia (fonte na pesquisa privada) |

### Controle de luz e cor

| Achado | Confiança | Fontes |
| --- | --- | --- |
| Estrutura oficial para edição: começar com verbo forte, dizer o que muda e o que fica igual, enquadramento positivo ("rua vazia", não "sem carros"), narrativa em vez de lista de palavras-chave, vocabulário de câmera e luz; para rosto, descrever o que preservar e pedir luz e sombras coerentes | alta | [Guia do Google Cloud](https://cloud.google.com/blog/products/ai-machine-learning/ultimate-prompting-guide-for-nano-banana), [Geração de imagem](https://aistudio.google.com/docs/image-generation) |
| Vocabulário com exemplo oficial: "golden hour backlighting", "chiaroscuro", "three-point softbox", "cinematic color grading with muted teal tones", "1980s color film, slightly grainy" | alta | [Dicas de prompt](https://blog.google/products-and-platforms/products/gemini/prompting-tips-nano-banana-pro/), [Guia do Google Cloud](https://cloud.google.com/blog/products/ai-machine-learning/ultimate-prompting-guide-for-nano-banana) |
| Com várias imagens, declarar o papel de cada uma; até 3 de estilo no Pro. Um relato mostra transferência de estilo sem vazar conteúdo, mas com deriva de saturação e balanço de branco corrigida no Photoshop | alta (papel), baixa (vazamento) | [Guia do Google no DEV, 2025-11-27](https://dev.to/googleai/nano-banana-pro-prompting-guide-strategies-1h9n), [workflow público do ComfyUI](https://comfy.org/hub/workflows/apply-color-grade-from-reference-image-c2586087f709/), relato de blog de fotografia (fonte na pesquisa privada) |
| As boas práticas da Vertex recomendam edições pequenas e incrementais ("Make the lighting warmer") e dividir cenas complexas | alta | [Boas práticas da Vertex](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/capabilities/gemini-image-generation-best-practices) |
| Extrair LUT 3D de pares antes e depois é técnica estabelecida (ferramentas pedem 10 a 50 pares; com um par só, o LUT global sai ruidoso e não pega ajustes locais); ninguém documentou o encadeamento "Nano Banana → LUT → original" | média | [3dlut-color-transfer](https://github.com/XigengL/3dlut-color-transfer), [lut-generator](https://github.com/o1p1o/lut-generator), [Nuke MatchGrade](https://learn.foundry.com/nuke/13.1/content/comp_environment/matchgrade/extracting_baked_grade.html) |
| Valores numéricos (Kelvin, lift/gamma/gain), JSON, imagem de paleta e a posição da frase de preservação não têm teste publicado | — (lacuna) | — |

## O contrato de uso do modelo (o que entra no brief)

| Tema | Decisão | Por quê |
| --- | --- | --- |
| Modelo | Candidatos `gemini-3-pro-image` e `gemini-nano-banana-2.1`; o padrão sai do experimento E1. `gemini-3.1-flash-image` só na rota do Antigravity | Card do 2.1 e ranking de identidade contra a liderança geral do Pro; preço 4x menor |
| Turnos | Uma chamada por tentativa, sempre a partir do original; nunca editar a edição | Degradação medida no Banana100 |
| Partes da mensagem | Imagem 1 = a foto; imagens 2 a 4 = referências de estilo (opcionais); depois o texto, que nomeia o papel de cada imagem | Papel declarado é recomendação oficial |
| `imageConfig` | `aspectRatio` sempre explícito (a proporção suportada mais próxima da original); `imageSize` `1K` ou `2K` no modo fiel, `4K` só no generativo | Padrão 1:1 e custo; no modo fiel o detalhe vem do original |
| Parâmetros de amostragem | Não enviar temperatura, top-p, top-k nem seed | Depreciados ou inexistentes no Pro |
| Thinking | `include_thoughts=false`; no 2.1, nível testado em E10 | Pro fixo e cobrado; o 2.1 permite ajustar |
| Ferramentas | Sem grounding | Sem uso em regradação |
| Entrada | Lado maior entre 1024 e 3072 px (a fixar em E5), JPEG q95 sem metadados | Custo fixo de 560 tokens; deriva relatada abaixo de ~1024 px |
| Prompt | Narrativo, verbo forte, o que muda e o que fica em frases positivas, vocabulário de fotografia e filme, luz e sombras coerentes com a cena, inglês | Guias oficiais |
| Intensidade | Pedir ao modelo uma versão moderada e ampliar localmente a transformação ajustada até a intensidade pedida (hipótese, E7) | Edições pequenas derivam menos (Vertex); a ampliação é cor, não geometria |
| Bloqueio | `PROHIBITED_CONTENT` ou `IMAGE_SAFETY` não geram nova tentativa; a pessoa recebe o motivo | Sem contorno oficial, e insistir arrisca a conta |
| Avaliação | Rodadas de avaliação pela Batch API quando o preço de lote se confirmar | Suportada para o Pro |

## Plano de experimentos (fase 2 do roadmap)

Todos rodam com o mesmo conjunto de avaliação e as métricas da checagem do brief (taxa de aprovação, pixels válidos, ΔE do look, deslocamento do alinhamento, tempo, custo). Cada um termina num ADR.

| # | Pergunta | Variantes |
| --- | --- | --- |
| E1 | Qual modelo? | Pro × 2.1 × Nano Banana 2 |
| E2 | Onde vai a preservação? | começo × fim × começo e fim; texto corrido × JSON |
| E3 | Que vocabulário de grade funciona? | descritivo × numérico (Kelvin, valores) × nomes de filme |
| E4 | Referências de estilo ajudam ou vazam conteúdo? | só texto × texto + 1 a 3 referências |
| E5 | Que resolução de entrada? | 1024 × 2048 × 3072 px |
| E6 | Que resolução de saída para a transferência? | 1K × 2K |
| E7 | Moderado + ampliação local ou forte direto? | as duas |
| E8 | Quanto a saída se desloca e muda de proporção? | com e sem `aspectRatio` |
| E9 | A rota do Antigravity serve? | `agy -p` com a foto como referência: modelo, cota, arquivo de saída, fidelidade |
| E10 | Nível de thinking do 2.1 | `minimal` × `high` (qualidade × tempo) |

## O que trazer para o produto

1. **A transferência fiel como padrão, agora com evidência:** o modelo regenera tudo, e profissionais já trabalham com o original por baixo.
2. **Chamada única a partir do original em toda tentativa.**
3. **Parâmetros explícitos de proporção e tamanho, sem parâmetros de amostragem.**
4. **Experimentos antes do pipeline completo,** para não descobrir tarde que o modelo, o prompt ou a referência estavam errados.
5. **Referências de estilo como recurso de primeira classe:** casa com a análise de fotos de referência do brief.

## O que não trazer

- **Multi-turno para refinar:** degrada, e o pipeline não precisa dele.
- **Saída em 4K no modo fiel:** custa quase o dobro e o detalhe não vem do modelo.
- **Valores numéricos no prompt como padrão** antes de E3 provar que funcionam.
- **Insistir depois de um bloqueio de segurança.**

## Contradições e incertezas

- **Pro ou 2.1:** o Google recomenda o Pro para produção profissional, e o card do 2.1 diz que o 2.1 preserva melhor personagens. Só E1 resolve, com as nossas fotos e a nossa métrica.
- **Preservação no começo ou no fim:** a lista awesome-nanobanana-pro põe no começo; um node de ComfyUI põe por último. E2 resolve.
- **Multi-turno:** o Google recomenda para iterar; o Banana100 mostra degradação. Para este uso, chamadas independentes.
- **Proporção sem `aspectRatio` com imagem de entrada:** não documentada; E8 mede.

## O que não foi pesquisado

- O model card do Gemini 3 Pro Image (404); não há texto oficial sobre a arquitetura.
- Limites de RPM e RPD por camada (o painel exige login) e latência típica oficial.
- Testes de fotógrafos em revistas técnicas (PetaPixel, Fstoppers, DPReview) sobre reiluminação com o modelo: nada encontrado.
- Reddit e issues do GitHub: a busca não devolveu relatos úteis sobre fidelidade.
