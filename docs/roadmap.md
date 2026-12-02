# Roadmap

O que o Glowly vai ganhar até a 1.0, por fase. Cada fase vira uma ou mais mudanças em [spdd/](../spdd/README.md), cada uma com análise, canvas e ID próprios. O desenho completo está no [brief](brief.md); os pré-requisitos técnicos ficam no [backlog](backlog.md).

## Como dimensionar

- **S:** ajuste, texto, correção pequena. Direto ao código, sem análise nem canvas.
- **M:** uma área nova com testes. Análise e canvas, com o ok do usuário no canvas antes do código.
- **L:** fase que não cabe num canvas vira histórias (`spdd-story`), e cada história segue como uma M.

## Fases

**Sem gastar a cota de imagens até a F8, e a validação é do usuário.** Por decisão do usuário em 2026-12-02, as fases 3 a 7 são construídas e testadas sem gerar imagem no Nano Banana: com o `agy` falso, imagens sintéticas, o modo paramétrico e o conjunto de avaliação só na máquina. A F8 começa pelo canário real e segue com o uso de verdade: o usuário edita as próprias fotos e marca cada resultado como bom ou ruim. Cada nota fica guardada na máquina com as métricas automáticas da edição (alinhamento, ΔE, rosto), que não gastam cota, e só a taxa de aprovação, sem imagem, entra no repositório. Prompts, limiares e looks mudam com essa taxa (constituição, regra 8). Assim, cada imagem gasta serve ao uso e à validação ao mesmo tempo. Os experimentos automáticos de prompt (E2 a E8, 312 imagens como definidos) saem do plano e só voltam se as notas mostrarem um problema que precise ser isolado. A nota de like ou unlike é construída antes, sem gastar cota: uma tool no servidor (F5), um botão no app (F6) e um comando na CLI. Se a rota do plano falhar na F8, o [ADR 0003](adr/0003-use-the-plan-quota-through-the-antigravity-cli.md) volta ao usuário, e a transferência e o modo paramétrico continuam funcionando sem o modelo.

| Fase | Entrega | Tecnologia | Tamanho | Mudança | Estado |
| --- | --- | --- | --- | --- | --- |
| 0 | Pesquisa e desenho: brief, constituição, ADRs, catálogo de looks com codinomes, pesquisas, README | — | S | nenhuma | pronta |
| 1 | Fundação: pacote Python, esquemas JSON, `data/looks/` com os codinomes, `glowly data validate` e `docs`, esqueleto da CLI, `scripts/verify.sh`, guia do conjunto de avaliação | Python 3.12, uv, JSON Schema | M | `GLW-001` | pronta |
| 2 | Laboratório do modelo: pipeline mínimo (entrada → `agy` → alinhamento → métricas), `glowly lab`, canário e a primeira rodada do E9, `inconclusive` pela cota de imagens ([ADR 0009](adr/0009-record-the-e9-run-as-inconclusive-by-image-quota.md)) | Antigravity CLI, OpenCV, MediaPipe | M | `GLW-002` | pronta |
| 3 | Motor de cor e checagem: motor paramétrico, grade bilateral, LUT e ASC CDL, checagem em duas escalas ([ADR 0010](adr/0010-check-the-model-output-at-the-transfer-scale.md)), novas tentativas e fallback, saída como o original ([ADR 0011](adr/0011-write-the-output-like-the-original-and-mark-ai-edits.md)) e `glowly edit` sem cota | numpy, OpenCV, MediaPipe | L | `GLW-003` | em revisão |
| 4 | Looks e referências: `LookSpec`, vocabulário, análise de referências e ficha do look, compatibilidade física, `auto`, calibração visual do núcleo | numpy, Oklab | L | `GLW-004` | planejada |
| 5 | Servidor e conexão: tools, resources, progresso, provedor `agy` de produção, teto local de cota, setup sem arquivo, lote, nota de like ou unlike por edição | SDK MCP Python | L | `GLW-005` | planejada |
| 6 | App de Mac: SwiftUI sobre a CLI ou artifact do Claude instalado como app, com a rota escolhida num ADR depois da F5, e o botão de like ou unlike em cada resultado | SwiftUI ou artifact | L | `GLW-006` | planejada |
| 7 | Empacotamento: pacote `glowly` pronto para o PyPI, MCPB, entrada do registro oficial de MCP e documentação, sem publicar | uv, MCPB | M | `GLW-007` | planejada |
| 8 | Validação pelo usuário e 1.0: canário real (1 imagem), depois o usuário edita as próprias fotos e marca cada resultado como bom ou ruim (like ou unlike); o Glowly guarda a nota com as métricas automáticas, só na máquina; prompts, limiares e looks são corrigidos pela taxa de aprovação; `v1.0.0` e publicação com o ok do usuário | Antigravity CLI, uv | M | `GLW-008` | planejada |

**A F6 tem duas rotas desde 2026-11-24.** Um artifact do Claude pode ser instalado como app de desktop no Mac e no Windows, com notificação, barra de menus e, no acesso total, arquivos e processos, sem empacotar nem assinar. Ele chamaria o servidor do Glowly como MCP local e mostraria o lote e a cota. Os limites: só roda no app do Claude, logado e online, e o acesso total vale para apps feitos pela própria pessoa, então quem usa o projeto publicaria o HTML como artifact próprio. A escolha entre ele e o SwiftUI vai num ADR depois da F5 ([pesquisa](research/2026-12-01-claude-desktop-apps-and-mcp-tasks.md)).
