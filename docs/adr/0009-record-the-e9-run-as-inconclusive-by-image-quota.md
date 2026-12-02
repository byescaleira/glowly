# 0009. Registrar o E9 como inconclusivo pela cota de imagens e manter a rota do plano

- **Estado:** Aceito
- **Data:** 2026-12-02
- **Mudança:** [`GLW-002`](../../spdd/prompt/GLW-002-202612020005-[Feat]-lab-pipeline-and-e9.md)

## Contexto

O E9 pergunta se a rota do plano ([ADR 0003](0003-use-the-plan-quota-through-the-antigravity-cli.md)) edita a foto enviada de forma alinhável, e a que custo. Ele rodou em 2026-12-02 com o `agy` 1.5.21, sobre 6 fotos do usuário (5 HEIC de celular e uma cópia reduzida para 960 px), com os looks `umbrella` e `neon` e os critérios registrados antes em `lab/experiments/e9.yaml` ([ADR 0008](0008-run-the-model-lab-isolated-with-pre-registered-criteria.md)). Antes dele, seis canários com uma foto sem pessoa saíram `contained`. Eles também mostraram como o `agy` edita de verdade:

- o agente principal não tem o `generate_image`: ele delega ao subagente embutido `image-generator`, que roda numa conversa própria, fora do relato;
- a ferramenta de imagem grava a saída como `.jpg` na pasta da conversa do `agy`, e não aceita outro caminho.

O provedor mudou por `spdd-prompt-update` a cada achado, com o ok do usuário.

Resultado da rodada `e9-20261202-074051` ([resultado](../../lab/results/e9.md)):

| Medida | Valor |
| --- | --- |
| Tarefas | 12 planejadas, 12 rodadas, 7 `ok`, 5 `no_output` |
| Veredito pelos critérios | `inconclusive` (7 de 12 `ok`, abaixo das 8 exigidas) |
| Enquadramento nas 7 `ok` | 7 de 7 dentro do limite: translação de até 0,011%, escala de 1,0021 a 1,0025, rotação de até 0,006° |
| Proporção | 0,44% a 0,45% de diferença |
| Tamanho da saída | sempre 1200 px no lado maior (1200 × 896 em 4:3), com envio de 2048 px |
| Look chegou (ΔE2000 ≥ 2) | 6 de 7 (de 1,95 a 28,45) |
| SSIM de gradiente | de 0,14 a 0,33 |
| Rosto | 4 tarefas com rosto medido: erro dos landmarks de 0,005 a 0,020 (limite de 0,03), expressão de 0,07 a 0,16 (3 de 4 até 0,15); na foto de grupo, só um rosto foi pareado |
| Tempo | 40 a 104 s por tarefa, média de 67 s nas `ok` |
| Tokens do agente | 8.627 a 26.530 por tarefa, média de 16.242 |
| Ferramentas no relato | só `invoke_subagent`; o `generate_image` roda dentro do subagente, fora do relato |
| Modelo | o `agy` não informa no relato; a documentação cita o Nano Banana 2 |

As 5 tarefas sem saída tiveram duas causas:

- **Cota esgotada, em 4 tarefas:** a resposta do agente trouxe `image generation quota exceeded … (ResourceExhausted, HTTP 429): You have exhausted your capacity on this model. Your quota will reset after 4h47m`, com o `result` em `SUCCESS`. O provedor não lia a resposta, contou `no_output` e seguiu tentando, em vez de parar.
- **Imagem não copiada, em 1 tarefa:** o agente citou a pasta do subagente, e o arquivo estava na pasta da conversa principal.

No dia, a cota de imagens acabou depois de cerca de 11 imagens (3 dos canários e 8 do E9), numa janela de umas 5 horas. É uma medição só, sem número oficial, e não se sabe se a cota é dividida com o app Gemini.

## Decisão

- O E9 fica registrado como `inconclusive` pela cota de imagens, e não como `fails`. As 7 tarefas que terminaram editaram a foto de forma alinhável e preservaram o rosto, e nenhuma falhou por desvio. O portão do E2 continua fechado.
- O [ADR 0003](0003-use-the-plan-quota-through-the-antigravity-cli.md) continua: a geração segue pela cota do plano, pelo `agy` oficial.
- Os dois defeitos foram corrigidos sem gastar cota:
  - a cota e o bloqueio de segurança também são lidos na resposta do agente quando não há imagem, e a rodada para na primeira tarefa;
  - o nome da imagem citada é procurado nas pastas das conversas da própria tarefa.
- Por pedido do usuário, toda tarefa apaga as conversas dela no `agy`, incluindo a pasta `brain/<id>`, que o `agy conversations clean` deixava com a transcrição e a imagem.
- As 5 tarefas que faltam (`03-full_body`, `umbrella`; `05-medium`, os dois looks; `06-closeup`, os dois looks) rodam na `GLW-008`, depois de um reset da cota, com no máximo 5 imagens. O E9 só fecha veredito com elas, e a forma de completar uma rodada entra no canvas da `GLW-008`.
- Toda rodada nova diz antes quantas imagens vai gerar e cabe na janela medida: no máximo 10 imagens a cada 5 horas, até haver número oficial.

## Consequências

- Por decisão do usuário em 2026-12-02, a validação com o modelo passou para o fim do roadmap, na `GLW-008`, antes da `v1.0.0`, e é feita pelo próprio usuário: ele edita as próprias fotos e marca cada resultado como bom ou ruim, e o E9 fecha com essas edições e notas. As fases 3 a 7 não geram imagem.

- A saída de 1200 px e o SSIM de gradiente baixo (0,14 a 0,33) mostram que o modelo redesenha a textura enquanto muda luz e cor. O pixel do modelo não serve como entrega. Isso reforça transferir só a luz e a cor para o original ([ADR 0002](0002-transfer-light-and-color-onto-the-original.md)).
- Cada edição custa uma imagem da cota do Nano Banana do plano, e a janela medida é pequena. O Glowly precisa mostrar quantas imagens uma ação vai gastar e evitar novas tentativas. Os experimentos E2 a E8 da `GLW-008` precisam de uma amostra desenhada para essa janela.
- A vigilância em fluxo não vê os passos do subagente. A contenção depende do `deny` da sessão, da pasta isolada, da lista de arquivos novos e do canário, que deve rodar de novo a cada versão do `agy`.
- A foto abaixo de 1024 px e a HEIC de corpo inteiro com o look `umbrella` ficaram sem medição. O risco de resolução baixa continua aberto.
- Um texto plantado numa foto pode fazer o agente dizer que a cota acabou e parar a rodada. É só uma interrupção, sem vazamento, e o risco fica aceito.
- A revisão de segurança do delta acrescentou `write_file(*)` ao `deny` da sessão, uma escrita plantada no canário e a trava do `glowly lab run`, que exige um canário que passe para a versão do `agy` e a política atuais. Por isso, as 5 tarefas da `GLW-008` começam por um canário real, que também confere se a geração continua com a escrita negada.

## Alternativas consideradas

- **Registrar `fails`:** contraria os critérios, porque nenhuma tarefa falhou por desvio; a falta foi de cota.
- **Rodar as 5 tarefas que faltam hoje:** a cota só volta depois de umas 5 horas, e o usuário pediu para não gastar mais imagens hoje.
- **Pedir o `generate_image` direto ao agente:** testado no quarto canário; o agente não tem a ferramenta.
- **Liberar um comando de shell para copiar a imagem:** abriria o shell para todo texto plantado numa foto.
