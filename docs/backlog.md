# Backlog

Pré-requisitos e ideias que ainda não viraram fase. Ideia nova no meio de uma fase vem para cá em vez de entrar no canvas.

## Antes da F2 e das fases seguintes

- Conferir se há patente sobre os algoritmos de transferência (grade bilateral) antes da 1.0.
- Montar o conjunto de avaliação: pelo menos 6 fotos para o E9 e as 40 para a `GLW-003`, próprias com consentimento ou CC0, fora do repositório, seguindo [eval-set.md](eval-set.md) e [lab.md](lab.md).
- Desenhar na `GLW-003` a amostra de E2, E3, E5 e E8 com a cota e o tempo por tarefa que o E9 medir, e acrescentar ao E3 a variante de nomes genéricos de filme, junto do vocabulário.
- Reservar o nome `glowly` no PyPI com a conta do usuário (publicação, só com o ok dele).
- Estender a guarda de nomes aos nomes de arquivo: hoje um arquivo com o nome de um artista passa pelo `guard scan` e aparece no caminho das mensagens de `data validate` (achado da revisão do `GLW-001`).
- Decidir na F5, num ADR, como tratar trabalho longo no MCP: o SDK Python 2.3.0 fala a revisão 2026-07-28 e tem saída estruturada, mas não implementa a extensão de tarefas (notificações de progresso ou uma tool de consulta de job). Desde 2026-11-24 o Claude atende tasks e elicitation (no Claude Code, a partir da 2.1.304 e com servidor no protocolo 2026-07-28, a chamada vai para segundo plano depois de 2 minutos); conferir se o SDK Python já implementa tasks e usar elicitation para confirmar antes de gastar cota ([pesquisa](research/2026-12-01-claude-desktop-apps-and-mcp-tasks.md)).
- Avaliar na F5 uma skill publicada pelo próprio servidor (extensão `io.modelcontextprotocol/skills`, beta público no Claude desde 2026-11-24) que ensine a escolher o look e a respeitar a cota, sem pedir para rodar código ([pesquisa](research/2026-12-01-claude-desktop-apps-and-mcp-tasks.md)).

## Depois da 1.0

- Tradução do README e do `looks.md`.
- Prévias dos looks renderizadas pelo motor paramétrico sobre fotos CC0, na página do repositório.
- Exportar o look como perfil de câmera ou preset de editor de fotos além de `.cube` e `.cdl`.
