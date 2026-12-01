# 0005. Python com uv, Apache-2.0 no código e CC BY 4.0 nos dados

- **Estado:** Proposto
- **Data:** 2026-12-01
- **Mudança:** nenhuma (aplicada a partir de `GLW-001`)

## Contexto

O trabalho pesado do Glowly é visão computacional e cor (alinhamento, segmentação, landmarks, grade bilateral, LUT), onde numpy, OpenCV e MediaPipe têm as bibliotecas de referência em Python. O SDK oficial de MCP em Python é MIT, e o `uvx` instala e roda um servidor sem configuração. As dependências principais são Apache-2.0 ou MIT. Os looks e as regras são dados que outras pessoas devem poder reaproveitar.

## Decisão

- Use Python 3.12 ou mais novo, com `uv` e o SDK oficial de MCP em Python. Na F1, confirme que o SDK cobre a versão da spec MCP de que o Glowly precisa (tarefas longas, `outputSchema`).
- Licencie o código em Apache-2.0 e o conteúdo de `data/` em CC BY 4.0.
- Antes de cada dependência nova, confira a licença do código e a dos pesos; pesos não comerciais ficam de fora.

## Consequências

- Concessão explícita de patentes para quem usa e contribui, e compatibilidade com MediaPipe, OpenCV e o empacotamento MCPB.
- Os looks podem ser reusados em qualquer lugar, com crédito.
- O app de Mac (opcional) fala com o núcleo pela CLI, sem um segundo pipeline em Swift.

## Alternativas consideradas

- **TypeScript com o SDK v2:** SDK de referência e estável, mas sem as bibliotecas de visão maduras; fica como alternativa se o SDK Python não cobrir a spec.
- **MIT no código:** mais simples, sem concessão de patentes.
- **CC0 nos dados:** reuso máximo, mas sem crédito ao projeto.
