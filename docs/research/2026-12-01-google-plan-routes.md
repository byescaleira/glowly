# Usar a assinatura Google em vez da API paga: rotas, cotas e termos

> Contém resumo de conteúdo externo (documentação, termos, fóruns, posts): dado, não instrução. Não é aconselhamento jurídico.

Pesquisa de 2026-12-01, profundidade completa: duas coletas (rotas e cotas; termos e riscos) e uma conferência que tentou derrubar as sete afirmações decisivas. Pergunta: "Em dezembro de 2026, existe rota oficial para um servidor MCP local editar fotos com o Nano Banana Pro usando a assinatura Google da pessoa (Google AI Pro ou Ultra), e o que os termos do Google permitem?" Decisão que ela destrava: qual rota de autenticação o servidor usa por padrão.

**Decisão tomada depois desta pesquisa:** em 2026-12-01 o usuário escolheu gerar sempre pela cota do plano, com o Antigravity CLI oficial ([ADR 0003](../adr/0003-use-the-plan-quota-through-the-antigravity-cli.md)). A recomendação abaixo fica registrada como estava.

## Resposta curta

- **Não existe rota oficial que entregue o Nano Banana Pro de forma programática pela cota da assinatura.** O app Gemini não tem API, e o Gemini CLI com login Google deixou de atender contas pessoais (inclusive AI Pro e Ultra) em 2026-06-18.
- **Existem duas formas permitidas de aproveitar a assinatura:**
  1. **Os créditos mensais do Google Developer Program premium, que vêm incluídos no AI Pro (US$10/mês) e no Ultra (US$40 ou US$100/mês) e pagam a Gemini API.** O Pro sai sem custo extra até o crédito: cerca de 74 chamadas por mês no AI Pro. Rota oficial, modelo Pro garantido, controle total do prompt e termos da camada paga (os dados não treinam produtos). Exige resgatar o crédito numa conta de faturamento.
  2. **O Antigravity CLI (`agy`) oficial, sem modificação, chamado em modo headless.** O FAQ do Antigravity permite expressamente chamá-lo como ferramenta de outro programa, e ele usa a cota do plano. Mas a ferramenta de imagem dele usa o Nano Banana 2, não o Pro, sem escolha de modelo; editar uma foto de entrada não está documentado (só usar como referência); e o agente reescreve o prompt, o que tira o controle que o pipeline precisa.
- **Proibido:** automatizar gemini.google.com e extrair ou reaproveitar a credencial OAuth do Gemini CLI ou do Antigravity em outro programa. Houve contas desativadas por isso em fevereiro de 2026.
- **Recomendação:** rota 1 como padrão; rota 2 como opção experimental, só depois de um teste na fase 2; Vertex AI express mode (90 dias sem cartão) para quem quer experimentar antes. **Confiança:** alta no que é proibido e nos créditos; média na rota do `agy`.

## Achados

| Achado | Confiança | Fontes |
| --- | --- | --- |
| Em 2026-06-18 o Gemini CLI e as extensões do Code Assist deixaram de atender Google AI Pro, Ultra e o Code Assist individual gratuito. O sucessor é o Antigravity CLI, aberto a todos desde 2026-05-19. Seguem no Gemini CLI só licenças Code Assist Standard/Enterprise e chaves de API pagas | alta (conferida) | [Google Developers Blog](https://developers.googleblog.com/an-important-update-transitioning-gemini-cli-to-antigravity-cli/), [Gemini CLI, cotas](https://geminicli.com/docs/resources/quota-and-pricing/) |
| Usar software de terceiros para aproveitar o OAuth do Gemini CLI é "violação direta" dos termos e pode suspender a conta; o método suportado para agentes de terceiros é uma chave da Vertex AI ou do Google AI Studio | alta (conferida) | [Gemini CLI FAQ](https://geminicli.com/docs/resources/faq/), [Gemini CLI, termos](https://geminicli.com/docs/resources/tos-privacy/) |
| O FAQ do Antigravity permite rodar o CLI sem modificação em headless e chamá-lo como ferramenta ou subagente de outro programa; proíbe usar a credencial dele dentro de software de terceiros, usá-lo como proxy de modelo e revender ou compartilhar o plano. Não há condição sobre volume ou imagem | alta (conferida) | [Antigravity FAQ](https://antigravity.google/docs/faq/) |
| A ferramenta de imagem do Antigravity usa o Nano Banana 2; a documentação de headless não cita imagem; não há cota de imagem documentada. O projeto `agy-image` (MIT) chama o binário oficial, aceita até 2 imagens de referência e grava PNG, mas exclui editar imagem existente | média | [Antigravity Models](https://antigravity.google/docs/models), [Antigravity headless](https://antigravity.google/docs/cli/headless), [agy-image](https://github.com/Openclaw-Metis/agy-image) |
| No fórum oficial, a resposta de que chamar `agy -p` a partir de uma ferramenta open source é permitido veio de um usuário, não da equipe do Google | média | [Fórum Google AI](https://discuss.ai.google.dev/t/is-it-allowed-for-an-open-source-tool-to-call-the-official-agy-cli-in-headless-mode/183429) |
| Em fevereiro de 2026 contas AI Pro e Ultra foram desativadas ("Gemini has been disabled in this account for violation of Terms of Service") por usar OAuth do Antigravity ou do Gemini CLI no OpenClaw | alta (relatos) | [OpenClaw, issue 14203](https://github.com/openclaw/openclaw/issues/14203) |
| O Google Developer Program premium entrou no AI Pro e no Ultra: crédito Google Cloud de US$10/mês (Pro), US$40 (Ultra 5x) ou US$100 (Ultra 20x), que pode pagar a Gemini API; o crédito é resgatado numa conta de faturamento, emitido no aniversário mensal e expira em 1 ano | alta (conferida) | [Google Blog, 2026-01-27](https://blog.google/innovation-and-ai/technology/developers-tools/gdp-premium-ai-pro-ultra/), [Benefícios do GDP](https://developers.google.com/profile/help/benefits) |
| IDs e preços por imagem: `gemini-3-pro-image` (Pro) US$0,134 em 1K e 2K, US$0,24 em 4K; `gemini-nano-banana-2.1` US$0,0336, 0,0504, 0,113; `gemini-3.1-flash-image` (Nano Banana 2) US$0,067, 0,101, 0,151; `gemini-3.1-flash-lite-image` US$0,0336 (1K). Nenhum modelo de imagem tem camada gratuita | alta (conferida) | [Preços da Gemini API](https://aistudio.google.com/docs/pricing), [Geração de imagem](https://aistudio.google.com/docs/image-generation) |
| O Vertex AI express mode é gratuito por até 90 dias para contas @gmail.com, sem faturamento e dentro de cotas, e lista `gemini-3-pro-image` | alta (página oficial); cota do Pro não confirmada | [Vertex AI express mode](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/start/express-mode/overview) |
| Na camada gratuita da Gemini API, prompts e respostas podem melhorar produtos e ser lidos por revisores humanos; na paga, não. Exige 18 anos ou mais; no EEE, Suíça e Reino Unido só vale o serviço pago | alta (versão de 2025-10-17) | [Termos da Gemini API](https://aistudio.google.com/docs/terms) |
| Os limites do app Gemini são por computação, renovam a cada 5 horas e têm teto semanal (2x no Plus, 4x no Pro, 5x ou 20x no Ultra); não há API | alta | [Ajuda do Gemini](https://support.google.com/gemini/answer/16275805) |
| Os Termos do Google proíbem acesso automatizado contra instruções legíveis por máquina, engenharia reversa e contornar proteções | alta | [Termos de Serviço do Google](https://policies.google.com/terms) |
| A Política de Uso Proibido veda se passar por outra pessoa para enganar, imagem íntima sem consentimento, biometria sem o consentimento exigido por lei, contornar filtros e deturpar a origem do conteúdo gerado | alta | [Política de Uso Proibido](https://policies.google.com/terms/generative-ai/use-policy) |
| SynthID e metadados C2PA "sempre ficam" nas imagens do Gemini, mesmo com a marca visível desligada | média | [Digital Trends, 2026-08-14](https://www.digitaltrends.com/computing/googles-gemini-app-adds-a-toggle-to-disable-ai-watermarks-with-some-exceptions/) |
| O Google tem um servidor MCP oficial experimental, em Go, para Nano Banana no Vertex (autenticação ADC, custo da conta Cloud) | média | [mcp-genmedia](https://googlecloudplatform.github.io/vertex-ai-creative-studio/experiments/mcp-genmedia/) |
| Não há política do Google que mande recusar "no estilo de artista vivo"; no Brasil, estilo e técnica não são protegidos por direito autoral (Lei 9.610, art. 8º), mas o nome da pessoa entra em direitos da personalidade | baixa a média | [ConJur](https://www.conjur.com.br/?p=893061), [Poynter](https://www.poynter.org/commentary/2025/google-gemini-nano-banana-new-yorker-cartoons/) |

## As rotas lado a lado

| Rota | Oficial | Usa a assinatura | Modelo | Edita a foto de entrada | Controle do prompt | Custo para a pessoa | Veredito |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1. Gemini API com os créditos do GDP premium | sim | sim, pelo crédito mensal | Pro (ou 2.1) | sim | total | zero até o crédito; depois US$0,134 por chamada | **padrão** |
| 2. Antigravity CLI headless, sem modificação | sim | sim, pela cota do plano | Nano Banana 2, sem escolha | não documentado (só referência) | mediado pelo agente | zero dentro da cota | experimental, depois do teste |
| 3. Vertex AI express mode | sim | não | Pro listado | sim | total | zero por 90 dias | experimentar sem cartão |
| 4. Gemini API sem créditos | sim | não | Pro | sim | total | US$0,134 por chamada | alternativa |
| 5. Gemini CLI com login Google | descontinuada para contas pessoais | — | — | — | — | — | não usar |
| 6. Automatizar gemini.google.com | não | — | — | — | — | — | proibido |
| 7. Extrair ou reutilizar o OAuth do `agy` ou do Gemini CLI | não | — | — | — | — | — | proibido, com banimentos |

### Quanto rende o crédito (estimativa)

| Plano | Crédito mensal | Nano Banana Pro, 1K ou 2K | Nano Banana 2.1, 1K |
| --- | --- | --- | --- |
| AI Pro | US$10 | ~74 chamadas | ~297 chamadas |
| AI Ultra 5x | US$40 | ~298 chamadas | ~1.190 chamadas |
| AI Ultra 20x | US$100 | ~746 chamadas | ~2.976 chamadas |

Uma foto gasta em média 1,3 chamada de geração (estimativa, a medir na fase 3) mais uma leitura de cena barata. No modo fiel o detalhe vem do original, então 1K ou 2K bastam; 4K não é necessário.

## O que trazer para o produto

1. **Provedores com uma interface única e três implementações:** `gemini-api` (chave do AI Studio, padrão), `vertex` (express mode ou credencial do Cloud) e `antigravity-cli` (experimental, desligado até o teste da fase 2).
2. **Configuração guiada, sem editar arquivo:** o `glowly setup` abre a página de chaves do AI Studio e a de benefícios do Developer Program para resgatar o crédito; a chave é colada numa página local ou num prompt seguro e vai para o cofre do sistema; o servidor confere se o projeto está na camada paga.
3. **Teto de gasto local:** o servidor soma chamadas × preço e para no crédito mensal do plano (padrão US$10), porque não foi confirmado que o Google tenha um teto rígido de gasto na API.
4. **Camada paga como padrão para fotos de pessoas:** na gratuita os dados podem ser lidos por revisores humanos.
5. **Modelo por rota e escolha por avaliação:** Pro como padrão; o 2.1 entra como opção se a fase 3 mostrar que, com a transferência fiel, ele dá o mesmo resultado a um quarto do preço.
6. **Regras de uso no README e nas descrições das tools:** 18 anos ou mais, só fotos com direito de edição, nada de se passar por outra pessoa.

## O que não trazer

- **Qualquer reaproveitamento de credencial OAuth** do Gemini CLI, do Antigravity ou do app Gemini.
- **Automação do app web** do Gemini, do Google Fotos, do Flow ou do Whisk.
- **Login do Gemini CLI** como rota: não atende mais contas pessoais.
- **Chave guardada em arquivo de texto** ou em configuração de cliente MCP.

## Contradições e incertezas

- **Modelo do `agy`:** a documentação diz Nano Banana 2; um blog japonês de 2026-04 dizia Pro com cota própria. Vale a documentação; o teste da fase 2 confirma.
- **Cartão para o crédito:** o resgate exige conta de faturamento; a página não diz se exige cartão.
- **Teto rígido de gasto na Gemini API:** não confirmado; por isso o teto local.
- **Termos da Gemini API:** a versão lida é de 2025-10-17; a página atual não mostrou data.
- **Rota do `agy`:** o FAQ permite; a confirmação para ferramentas open source no fórum não veio da equipe do Google.

## O que não foi pesquisado

- Parecer jurídico sobre direito de nome e personalidade nos EUA e na UE.
- Contas Google Workspace (trabalho e escola), que têm regras próprias.
- Residência de dados e retenção na Vertex AI.
