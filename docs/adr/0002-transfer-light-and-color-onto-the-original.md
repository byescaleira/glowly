# 0002. Transferir luz e cor para o original em vez de entregar o pixel do modelo

- **Estado:** Aceito
- **Data:** 2026-12-01
- **Mudança:** [`GLW-003`](../../spdd/prompt/GLW-003-202612020907-[Feat]-color-engine-and-checks.md)

## Contexto

O Nano Banana reconstrói a imagem inteira a cada edição; a API não tem máscara, e "preservar" é continuidade visual, não identidade de pixel. O Google admite artefatos em mudança de luz e consistência variável de personagem, e um artigo de 2026 mediu perda de detalhe e deriva de cor em edições repetidas ([pesquisa](../research/2026-12-01-how-nano-banana-works.md)). Uma abordagem anterior de reiluminação por difusão ficou artificial porque inventa sombras e textura. A regra do produto é que rosto, expressão, corpo, cabelo, roupa e composição não mudam.

## Decisão

- Use o modo `faithful` como padrão: alinhe a saída do modelo ao original, meça o que mudou, ajuste uma grade bilateral de transformações afins de cor só nos pixels válidos e aplique-a no original em resolução cheia, com guardas para roupa, cabelo e pele.
- Ofereça `parametric` (o `LookSpec` aplicado sem IA), `lut` (LUT 3D e ASC CDL globais) e `generative` (o pixel do modelo, só se passar em todas as checagens).
- Nunca entregue uma imagem que reprove as checagens de identidade do [brief](../brief.md), seção 9.1.

## Consequências

- A identidade fica garantida por construção, não por pedido ao modelo; o modelo pode sair em 1K ou 2K, porque o detalhe vem do original.
- O modo padrão não cria sombra nova de borda dura nem brilho especular novo; a regra de compatibilidade física da luz impede pedir isso.
- Os pixels finais não carregam o SynthID do modelo: o arquivo leva metadado IPTC de edição com IA, e a saída crua com SynthID fica ao lado.
- Obrigação: alinhamento, checagem por região, grade bilateral e testes de propriedade da transferência antes de qualquer entrega.

## Alternativas consideradas

- **Entregar o pixel do modelo e confiar no prompt:** a preservação vira probabilidade, e a deriva de roupa, acessórios e rosto já foi relatada.
- **Só uma LUT global:** segura, mas perde ajustes locais de luz; fica como modo `lut` e como fallback.
- **Reiluminação por difusão local:** resultado artificial e pesos com restrição de uso comercial em parte da cadeia.
