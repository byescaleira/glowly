# 0003. Gerar sempre pela cota do plano, com o Antigravity CLI oficial

- **Estado:** Aceito
- **Data:** 2026-12-01
- **Mudança:** [`GLW-002`](../../spdd/prompt/GLW-002-202612020005-[Feat]-lab-pipeline-and-e9.md): o E9 de 2026-12-02 saiu `inconclusive` pela cota de imagens (7 de 12 tarefas, as 7 alinháveis), e a decisão continua; o E9 termina na validação com o modelo, `GLW-008` ([ADR 0009](0009-record-the-e9-run-as-inconclusive-by-image-quota.md))

## Contexto

O Glowly quer usar a assinatura Google AI da pessoa, não a API paga ([pesquisa](../research/2026-12-01-google-plan-routes.md)). Em 2026-12-01: o app Gemini não tem API; o Gemini CLI deixou de atender contas pessoais em 2026-06-18; reaproveitar o OAuth do Gemini CLI ou do Antigravity em software de terceiros viola os termos e já desativou contas; o FAQ do Antigravity permite rodar o CLI oficial, sem modificação, em modo headless e chamá-lo como ferramenta de outro programa, e proíbe usá-lo como proxy de modelo. A ferramenta de imagem do Antigravity usa o Nano Banana 2, e a edição de uma foto de entrada não está documentada. A pesquisa recomendava pagar a Gemini API com o crédito mensal que a assinatura inclui; por decisão do usuário em 2026-12-01, a geração usa sempre a cota do plano.

## Decisão

- Gere sempre pelo `agy` oficial, sem modificação, em modo headless, como subprocesso numa pasta temporária: uma tarefa de edição por foto, nunca uma interface genérica de modelo.
- Nunca leia, copie ou reaproveite a credencial do `agy`, do Gemini CLI ou do app Gemini; nunca automatize gemini.google.com; nunca ligue o uso de créditos pagos do Antigravity.
- Conte as tarefas por janela e por dia com um teto local; ao primeiro sinal de cota esgotada, pare e use o modo `parametric`.
- Mantenha os provedores `gemini-api` e `vertex` só para quem não tem plano, desligados e nunca escolhidos automaticamente.
- Rode o experimento E9 antes de qualquer outro na fase 2. Se a rota não entregar uma edição alinhável, este ADR volta ao usuário antes de seguir.

## Consequências

- Nenhum custo além do plano; a pessoa entra com a conta dela no próprio `agy`, e o Glowly nunca vê a credencial.
- O modelo é o que a ferramenta de imagem do Antigravity usa (hoje, segundo a documentação, o Nano Banana 2), sem escolha de modelo nem de parâmetros finos; a transferência fiel compensa, porque o detalhe vem do original.
- O agente do Antigravity pode reescrever o prompt: a tarefa pede repasse literal e a checagem pega o que escapar.
- A cota não tem número oficial; o teto local e o modo `parametric` evitam travar a pessoa.
- No `agy` 1.5.21, a edição passa pelo subagente embutido `image-generator`, e a ferramenta de imagem grava a saída na pasta de conversas do `agy`. O Glowly lê só essa imagem, a da própria tarefa, e apaga as conversas da tarefa com `agy conversations clean` ([ADR 0008](0008-run-the-model-lab-isolated-with-pre-registered-criteria.md)); a credencial e a configuração continuam intocadas.

## Alternativas consideradas

- **Gemini API paga com o crédito mensal da assinatura:** Pro garantido e controle total, mas exige conta de faturamento e não é a cota do plano; fica como provedor opcional.
- **Automatizar o app Gemini:** contra os Termos do Google.
- **Reaproveitar o OAuth do Gemini CLI ou do Antigravity:** proibido, com banimentos relatados em 2026.
