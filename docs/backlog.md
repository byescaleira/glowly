# Backlog

Pré-requisitos e ideias que ainda não viraram fase. Ideia nova no meio de uma fase vem para cá em vez de entrar no canvas.

## Antes da F2 e das fases seguintes

- Conferir se há patente sobre os algoritmos de transferência (grade bilateral) antes da 1.0.
- Na `GLW-008`, a validação é do usuário: depois do canário real (1 imagem), ele edita as próprias fotos e marca cada resultado como bom ou ruim. O conjunto de 40 fotos de [eval-set.md](eval-set.md) vira opcional, e as fotos usadas seguem fora do repositório ([lab.md](lab.md)).
- Construir a nota de like ou unlike sem gastar cota: uma tool no servidor (F5), um botão no app (F6) e um comando na CLI. Cada nota fica na máquina com o look, a cena, o enquadramento e as métricas automáticas da edição; o repositório recebe só a taxa de aprovação por look e por cena.
- Fechar o E9 com as edições da `GLW-008` e as notas do usuário, em vez das 5 tarefas cortadas pela cota ([ADR 0009](adr/0009-record-the-e9-run-as-inconclusive-by-image-quota.md)). Os experimentos E2, E3, E5 e E8 (312 imagens como definidos) só voltam, redesenhados para a janela de cota medida (cerca de 10 imagens a cada 5 horas), se as notas mostrarem um problema que precise ser isolado; acrescentar ao E3 a variante de nomes genéricos de filme, junto do vocabulário.
- Mostrar ao usuário, antes de toda ação que gera imagem, quantas imagens da cota do Nano Banana ela vai gastar (pedido do usuário em 2026-12-02).
- Reservar o nome `glowly` no PyPI com a conta do usuário (publicação, só com o ok dele).
- Estender a guarda de nomes aos nomes de arquivo: hoje um arquivo com o nome de um artista passa pelo `guard scan` e aparece no caminho das mensagens de `data validate` (achado da revisão do `GLW-001`).
- Decidir na F5, num ADR, como tratar trabalho longo no MCP: o SDK Python 2.3.0 fala a revisão 2026-07-28 e tem saída estruturada, mas não implementa a extensão de tarefas (notificações de progresso ou uma tool de consulta de job). Desde 2026-11-24 o Claude atende tasks e elicitation (no Claude Code, a partir da 2.1.304 e com servidor no protocolo 2026-07-28, a chamada vai para segundo plano depois de 2 minutos); conferir se o SDK Python já implementa tasks e usar elicitation para confirmar antes de gastar cota ([pesquisa](research/2026-12-01-claude-desktop-apps-and-mcp-tasks.md)).
- Avaliar na F5 uma skill publicada pelo próprio servidor (extensão `io.modelcontextprotocol/skills`, beta público no Claude desde 2026-11-24) que ensine a escolher o look e a respeitar a cota, sem pedir para rodar código ([pesquisa](research/2026-12-01-claude-desktop-apps-and-mcp-tasks.md)).

## Vindos da `GLW-003`

- O modo `generative` (o pixel do modelo) depois da F8, se as notas mostrarem procura; as saídas do E9 reprovariam sempre.
- Copiar o EXIF e o XMP para o TIFF de 16 bits, e gravar HEIC de 10 bits com o mapa de ganho HDR do iPhone; hoje a HEIC sai em 8 bits pelo `sips`.
- A correção "só intenções tonais" da seção 10 do brief, que depende do vocabulário da F4.
- Os dados de `umbrella`, `matte`, `petal` e `heirloom` pedem uma inclinação dos meios-tons que não cabe no contraste deles; o motor prioriza o contraste. Corrigir na calibração da F4.
- Calibrar os limiares das duas escalas e o borrão da grade com saídas reais, pela taxa de likes da F8.
- Silenciar as mensagens de log do TensorFlow Lite que o MediaPipe imprime no terminal.
- As imagens de estilo próprias (`data/plates/`), que o E4 pedia, só se as notas da F8 mostrarem ganho.

## Depois da 1.0

- Tradução do README e do `looks.md`.
- Prévias dos looks renderizadas pelo motor paramétrico sobre fotos CC0, na página do repositório.
- Exportar o look como perfil de câmera ou preset de editor de fotos além de `.cube` e `.cdl`.
