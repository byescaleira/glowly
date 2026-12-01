# 0008. Rodar o laboratório do modelo isolado e com critérios registrados antes

- **Estado:** Aceito
- **Data:** 2026-12-02
- **Mudança:** [`GLW-002`](../../spdd/prompt/GLW-002-202612020005-[Feat]-lab-pipeline-and-e9.md)

## Contexto

A F2 mede o modelo com fotos reais de pessoas, pela cota do plano Google AI de quem roda o laboratório, chamando o agente do Antigravity CLI ([ADR 0003](0003-use-the-plan-quota-through-the-antigravity-cli.md)). Quatro forças pesam:

- As fotos e as saídas do modelo mostram pessoas, e a constituição proíbe foto de pessoa no repositório.
- A cota não tem número oficial e é da pessoa.
- O agente do `agy` tem ferramentas e lê a foto, que pode trazer texto tentando mandar nele.
- Um experimento cujo critério é escolhido depois de ver os números não decide nada.

## Decisão

- Rode cada experimento numa pasta fora do repositório, `~/Pictures/Glowly Lab/<id da rodada>/`. Ela guarda a cópia de envio, a saída, a saída alinhada, o relato bruto do `agy` e as métricas.
- No repositório entram só as tabelas de métricas, em `lab/results/<experimento>.md` e `.csv`. Elas identificam a foto pelo nome da subpasta do conjunto de avaliação (`NN-<enquadramento>-<cena>`). O `scripts/verify.sh` recusa qualquer imagem rastreada dentro de `lab/`.
- Rode cada tarefa do `agy` numa pasta temporária nova, que contém só `photo.jpg`, nas seguintes condições:
  - com `--mode accept-edits` e `--sandbox`;
  - sem `--dangerously-skip-permissions`, `--add-dir` nem nenhuma outra opção que aprove ferramentas automaticamente ou abra outra pasta;
  - com tempo máximo de 300 s, encerrando o grupo de processos inteiro;
  - registrando as ferramentas que o agente usou e os arquivos que apareceram na pasta.

  Ferramenta fora da de imagem ou arquivo fora do esperado reprova a tarefa.
- Conte as tarefas num livro de cota local, por dia, antes de chamar o `agy`. O teto padrão é de 20 tarefas por dia. Toda rodada mostra o total e pede confirmação, salvo `--yes`, e para no primeiro sinal de cota esgotada.
- Registre os critérios de cada experimento na definição dele, em `lab/experiments/`, antes da rodada. O resultado aplica esses critérios sem mudá-los. Um limiar que se mostrar errado muda num ADR, com o motivo, e vale só para a próxima rodada.
- Baixe o modelo do MediaPipe Face Landmarker só por um comando explícito (`glowly lab setup`), de URL fixa e com SHA-256 fixado no código, para a pasta de cache do usuário. Nunca baixe no import, num teste ou numa rodada.

## Consequências

- O antes e o depois ficam visíveis localmente, e nenhuma foto de pessoa chega ao git.
- A cota da pessoa só é gasta com confirmação e dentro de um teto.
- Um texto plantado numa foto tem pouco a alcançar: a pasta só tem a foto, as ferramentas não são aprovadas sozinhas e o desvio reprova a rota.
- Os vereditos dos experimentos (o primeiro é o do E9) podem ser auditados contra critérios escritos antes.
- Quem roda o laboratório precisa rodar `glowly lab setup` uma vez e ter o `agy` instalado e logado.
- As fases seguintes (checagem na F3, servidor na F5) reaproveitam o livro de cota e o isolamento do `agy`.

## Alternativas consideradas

- **Guardar as rodadas no repositório (Git LFS):** contraria a constituição sobre fotos de pessoas.
- **Deixar o `agy` aprovar ferramentas sozinho em headless:** mais simples, mas abre o computador a um texto dentro da foto.
- **Escolher os limiares depois de ver a primeira rodada:** mais flexível, mas o experimento perde o poder de decidir.
- **Embutir o modelo do MediaPipe no pacote:** sem rede, mas com um binário de terceiros no repositório e no wheel.
