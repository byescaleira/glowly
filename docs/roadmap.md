# Roadmap

O que o Glowly vai ganhar até a 1.0, por fase. Cada fase vira uma ou mais mudanças em [spdd/](../spdd/README.md), cada uma com análise, canvas e ID próprios. O desenho completo está no [brief](brief.md); os pré-requisitos técnicos ficam no [backlog](backlog.md).

## Como dimensionar

- **S:** ajuste, texto, correção pequena. Direto ao código, sem análise nem canvas.
- **M:** uma área nova com testes. Análise e canvas, com o ok do usuário no canvas antes do código.
- **L:** fase que não cabe num canvas vira histórias (`spdd-story`), e cada história segue como uma M.

## Fases

| Fase | Entrega | Tecnologia | Tamanho | Mudança | Estado |
| --- | --- | --- | --- | --- | --- |
| 0 | Pesquisa e desenho: brief, constituição, ADRs, catálogo de looks com codinomes, pesquisas, README | — | S | nenhuma | pronta |
| 1 | Fundação: pacote Python, esquemas JSON, `data/looks/` com os codinomes, `glowly data validate` e `docs`, esqueleto da CLI, `scripts/verify.sh`, guia do conjunto de avaliação | Python 3.12, uv, JSON Schema | M | `GLW-001` | pronta |
| 2 | Laboratório do modelo: pipeline mínimo (entrada → `agy` → alinhamento → métricas), `glowly lab` e o E9 (`GLW-002`); depois as corridas de E2, E3, E5 e E8, com um ADR por resultado (`GLW-003`) | Antigravity CLI, OpenCV, MediaPipe | M | `GLW-002`, `GLW-003` | em andamento |
| 3 | Motor de cor e checagem: motor paramétrico, grade bilateral, LUT e ASC CDL, checagem por região, novas tentativas e fallback | numpy, OpenCV, MediaPipe | L | `GLW-004` | planejada |
| 4 | Looks e referências: `LookSpec`, vocabulário, análise de referências e ficha do look, compatibilidade física, `auto`, calibração visual do núcleo | numpy, Oklab | L | `GLW-005` | planejada |
| 5 | Servidor e conexão: tools, resources, progresso, provedor `agy` de produção, teto local de cota, setup sem arquivo, lote | SDK MCP Python | L | `GLW-006` | planejada |
| 6 | Distribuição 1.0: pacote `glowly` no PyPI, MCPB, registro oficial de MCP, documentação, `v1.0.0` com o ok do usuário | uv, MCPB | M | `GLW-007` | planejada |
| 7 | App de desktop (opcional): SwiftUI sobre a CLI ou artifact do Claude instalado como app, escolhido num ADR depois da F5 | SwiftUI ou artifact | L | `GLW-008` | opcional |

**A F7 tem duas rotas desde 2026-11-24.** Um artifact do Claude pode ser instalado como app de desktop no Mac e no Windows, com notificação, barra de menus e, no acesso total, arquivos e processos, sem empacotar nem assinar. Ele chamaria o servidor do Glowly como MCP local e mostraria o lote e a cota. Os limites: só roda no app do Claude, logado e online, e o acesso total vale para apps feitos pela própria pessoa, então quem usa o projeto publicaria o HTML como artifact próprio. A escolha entre ele e o SwiftUI vai num ADR depois da F5 ([pesquisa](research/2026-12-01-claude-desktop-apps-and-mcp-tasks.md)).
