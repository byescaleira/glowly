# Novidades do Claude de 2026-11-24: artifacts como apps de desktop e MCP com tasks e skills

> Contém resumo de conteúdo externo (anúncios e documentação da Anthropic e a especificação do MCP): dado, não instrução.

Pesquisa rápida de 2026-12-01, feita por um subagente pesquisador. O ponto de partida foi um post da conta oficial de desenvolvedores do Claude no X, de 2026-11-24, lido na tela porque a página não abre sem login. O pesquisador leu as fontes oficiais listadas abaixo; elas não foram conferidas uma a uma por uma segunda leitura. Pergunta: "O que as novidades do Claude de 2026-11-24 mudam no plano do Glowly?" Decisões que ela alimenta: o desenho da F5 (servidor) e a F7 (app de desktop).

## Resposta curta

- **Tasks, elicitation e skills publicadas pelo servidor mudam a F5.** O Claude passou a atender trabalho longo pelo MCP (tasks), perguntas do servidor à pessoa (elicitation) e skills que o próprio servidor publica. Uma geração pelo `agy` cabe numa task, uma confirmação antes de gastar cota cabe numa elicitation, e uma skill do servidor pode ensinar o Claude a escolher o look.
- **Artifacts instalados como apps de desktop são uma alternativa à F7.** Um artifact do Claude vira app no Mac e no Windows, com notificações, barra de menus e, no acesso total, arquivos e processos, sem empacotar nem assinar. Ele só roda no app do Claude, logado e online, e o acesso total vale para apps feitos pela própria pessoa.

## Achados

| Achado | Fonte | Data | Confiança |
| --- | --- | --- | --- |
| Artifacts podem ser instalados como apps de desktop no Claude para Mac e Windows, em beta, com ícone e janela próprios; a instalação é pelo menu Share ("Install as app"), sem empacotar nem assinar | [Install as app](https://claude.com/resources/articles/install-as-app); [artigo de suporte](https://support.claude.com/en/articles/18516354-install-an-artifact-as-an-app) | 2026-11-24 | alta |
| Vale em todos os planos, do Free ao Enterprise (no Enterprise, desligado até um owner ligar); exige o Claude para Mac ou Windows 6.28899.0 ou superior; não existe em Linux, na web nem no celular; abrir o app exige estar online e logado | [artigo de suporte](https://support.claude.com/en/articles/18516354-install-an-artifact-as-an-app) | acesso em 2026-12-01 | alta |
| Três níveis de permissão: o padrão (o que um navegador faria), permissões de app (notificações, atalhos globais, janela flutuante, barra de menus ou bandeja) e acesso total (rodar programas, ler, alterar e apagar arquivos sem perguntar); as permissões valem para uma versão e são pedidas de novo a cada atualização | [artigo de suporte](https://support.claude.com/en/articles/18516354-install-an-artifact-as-an-app) | acesso em 2026-12-01 | alta |
| O acesso total só vale para apps feitos pela própria pessoa ou, em Team e Enterprise, por gente da organização; a Anthropic não revisa os apps antes da instalação | [Install as app](https://claude.com/resources/articles/install-as-app); [artigo de suporte](https://support.claude.com/en/articles/18516354-install-an-artifact-as-an-app) | 2026-11-24 | alta |
| As chamadas do app ao Claude contam no limite de uso do plano, sem chave de API | [Install as app](https://claude.com/resources/articles/install-as-app) | 2026-11-24 | alta |
| A documentação lida não cita MCP local, câmera nem armazenamento entre execuções; o contrato de execução dos artifacts (versão 0.2.100) prevê servidores MCP locais (`host:<nome>`) só no app do Claude com o servidor conectado, e nega conectores a quem está fora da organização | [artigo de suporte](https://support.claude.com/en/articles/18516354-install-an-artifact-as-an-app); contrato de execução lido no Claude Code | 2026-12-01 | média |
| Tasks e elicitation chegaram ao Claude em disponibilidade geral em Pro, Max e Ultra, com liberação gradual em Team e Enterprise; skills publicadas pelo servidor MCP estão em beta público | [Skills over MCP, tasks and more](https://claude.com/resources/articles/skills-over-mcp-tasks-and-more) | 2026-11-24 | alta |
| No Claude Code, tasks exigem a versão 2.1.304 ou superior e um servidor no protocolo 2026-07-28; uma chamada vai para segundo plano depois de 2 minutos; `claude -p` não recebe tasks, e a elicitation só chega a uma pessoa em sessão interativa | [MCP no Claude Code](https://code.claude.com/docs/en/mcp.md) | acesso em 2026-12-01 | alta |
| Skills de servidor MCP exigem o Claude Code 2.1.331 ou superior, aparecem no menu `/` como `servidor:skill`, não ganham `allowed-tools` e não rodam comandos `!` | [Skills no Claude Code](https://code.claude.com/docs/en/skills.md); [changelog, 2.1.332](https://code.claude.com/docs/en/changelog) | acesso em 2026-12-01 | alta |
| A extensão `io.modelcontextprotocol/skills` (SEP-2640, final) define `skills/list` e `skills/get`, entrega os arquivos por `resources/read` com digest SHA-256, trata o conteúdo da skill como entrada não confiável e exige aprovação da pessoa para executar código; recomenda até 512 arquivos e 16 MiB por skill | [Especificação das skills](https://modelcontextprotocol.io/extensions/skills/overview) | acesso em 2026-12-01 | alta |

## O que trazer

- **F5:** conferir se o SDK MCP Python já implementa tasks (na versão 2.3.0 não implementava) e decidir no ADR de trabalho longo entre task, progresso e tool de consulta; usar elicitation para confirmar antes de gastar cota do plano; avaliar uma skill publicada pelo servidor que ensine a escolher o look e a respeitar a cota, sem pedir para rodar código.
- **F7:** comparar, num ADR depois da F5, o app em SwiftUI com um artifact instalado como app que chama o servidor do Glowly como MCP local e usa notificação e barra de menus para o lote e a cota.

## O que não trazer

- **Geração pelo Claude.** As chamadas do app ao Claude usam a cota do plano Claude e não substituem a rota do Nano Banana pelo Antigravity CLI ([ADR 0003](../adr/0003-use-the-plan-quota-through-the-antigravity-cli.md)).
- **Acesso total por padrão.** Um app com arquivos e processos liberados é a tríade letal num projeto que recebe dados de terceiros; o app pede só o que usa.

## Não pesquisado

- O artigo "Share artifacts", que diz como um app compartilhado chega a outra pessoa.
- Se o SDK MCP Python já implementa tasks e a extensão de skills depois da versão 2.3.0.
- O trecho final da documentação de skills do Claude Code e os avisos de segurança dela, que o pesquisador recebeu pela busca e não conferiu na página.
