# Constituição do Glowly

As regras inegociáveis do repositório. Valem para toda mudança, de qualquer pessoa ou agente, mesmo sem abrir outro documento, e vencem qualquer canvas ou ADR que diga o contrário. Mudar uma regra daqui exige um ADR aceito pelo usuário e a atualização deste arquivo no mesmo commit.

## Regras

1. **Idioma.** Responda em pt-BR, inclusive nas notas de andamento. Código, chaves, nomes de arquivo e commits em inglês. O README é em inglês; constituição, brief, ADRs e SPDD são em pt-BR.
2. **Processo.** Mudança de comportamento passa pelo SPDD: análise e REASONS Canvas em `spdd/`, ok do usuário no canvas antes do código, canvas corrigido antes do código quando a realidade diverge, `spdd-sync` depois de refatorar. "Em etapas" = parar e esperar o ok entre etapas.
3. **Identidade intocável.** Nenhum modo entrega uma imagem que reprove as checagens de enquadramento, landmarks, expressão, cabelo, roupa e estrutura contra o original ([brief](brief.md), seção 9.1). Toda mudança no pipeline traz testes que provam isso.
4. **Nenhum nome de artista.** Nenhum nome de fotógrafo ou artista entra no repositório: código, dados, prompts, documentação, mensagens, commits e PRs, inclusive em links. Looks têm codinomes ([ADR 0004](adr/0004-name-looks-by-codename-never-by-artist.md)); o `glowly data validate` confere.
5. **Sempre a cota do plano.** A geração usa o Antigravity CLI oficial sem modificação, ou um provedor opcional que a própria pessoa ligou. Nunca ler ou reaproveitar credencial de outro programa, nunca automatizar app web, nunca ligar créditos pagos ([ADR 0003](adr/0003-use-the-plan-quota-through-the-antigravity-cli.md)).
6. **Privado por padrão.** Só sai da máquina a cópia reduzida e sem metadados da foto e das imagens de estilo. Sem telemetria. Credencial só no cofre do sistema.
7. **Gosto é dado.** Looks, regras, limiares, vocabulário e textos de prompt moram em `data/`, validados por JSON Schema; o código não traz nenhum deles fixo.
8. **Medir antes de decidir.** Mudança de rota, modelo, prompt, regra, limiar ou vocabulário só entra com o resultado do `glowly lab` ou do `glowly eval` no PR, sem queda na taxa de aprovação.
9. **Código.** Zero comentários, zero avisos do lint e do verificador de tipos, teste para toda lógica nova. Dependência nova só com a licença do código e a dos pesos conferidas.
10. **Verificação.** `scripts/verify.sh --quick` antes de cada commit e `scripts/verify.sh --full` antes do merge da fase (criados na F1). Nunca diga que verificou o que não verificou.
11. **Versão.** SemVer no pacote e em `data/VERSION`; `CHANGELOG.md` com `Unreleased` atualizado em todo PR.
12. **Aprovação humana.** Push e merge na `main`, push direto na `development` (o PR da fase é a exceção: o agente o abre e mergeia depois dos checks e dos revisores), tag, release, publicação no PyPI e no registro de MCP, e qualquer texto público em nome do usuário só com o ok dele, pedido a cada vez.

## Onde cada coisa fica

| O quê | Onde |
| --- | --- |
| O que o Glowly é e como funciona | [brief.md](brief.md) |
| Os looks | [looks.md](looks.md) e, a partir da F1, `data/looks/` |
| Análises, canvases e revisões | [spdd/](../spdd/README.md) |
| Decisão e o porquê | [adr/](adr/README.md) |
| Pesquisas | [research/](research/README.md) |
| O que falta e o que vem depois | [backlog.md](backlog.md), [roadmap.md](roadmap.md) |
