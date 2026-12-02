# SPDD Analysis: Laboratório do modelo (pipeline mínimo, `glowly lab` e o experimento E9)

## Original Requirement

Pedido do usuário em 2026-12-01: "Sim, começa a F2".

A F2 do [roadmap](../../docs/roadmap.md): "Laboratório do modelo: pipeline mínimo (entrada → `agy` → alinhamento → métricas), `glowly lab`, experimento E9 primeiro, depois E2 a E5, E7 e E8, com um ADR por resultado". Tecnologia prevista: Antigravity CLI, OpenCV e MediaPipe; tamanho M.

Critérios de aceite, derivados do roadmap, do [brief](../../docs/brief.md) (seções 5, 8.1, 8.2, 9.1 e 15), do [ADR 0003](../../docs/adr/0003-use-the-plan-quota-through-the-antigravity-cli.md) e da [constituição](../../docs/constitution.md):

1. `glowly lab preflight` diz, com o que resolve, se o `agy` está instalado e logado, se o conjunto de avaliação tem fotos válidas e se os modelos de visão estão prontos.
2. A cópia de envio segue a etapa P1: orientação EXIF aplicada, sRGB, lado maior fixado, JPEG q95, sem metadados, nome fixo numa pasta temporária.
3. A geração roda o `agy` oficial, sem modificação, em headless, uma tarefa de edição por foto, sem nunca ler a credencial nem mexer na configuração dele, e reconhece cota esgotada e bloqueio de segurança.
4. O alinhamento registra a saída no original por ECC em gradientes normalizados e mede a transformação.
5. As métricas medem enquadramento, estrutura, mudança de cor e rosto (landmarks e expressão).
6. `glowly lab run e9` mostra quantas tarefas vai gastar, pede confirmação, respeita um teto local e grava uma tabela só de métricas em `lab/results/`.
7. Os experimentos E2 a E5, E7 e E8 ficam definidos e rodam pelo mesmo executor.
8. O E9 termina num ADR. Se a rota não entregar uma edição alinhável, o ADR 0003 volta ao usuário antes de seguir.
9. `scripts/verify.sh --full` passa, e os testes rodam sem rede, sem `agy` e sem fotos de pessoas.
10. Nenhuma foto, recorte ou saída de modelo entra no repositório.

## Domain Concept Identification

### Existing Concepts

- **Look do catálogo** (`Look` e `LookSpec` em `src/glowly/models/look.py`; `Catalog` em `src/glowly/catalog/loader.py`): os 32 looks validados. O campo `prompt_style` já traz um texto de look em inglês para o prompt, o que permite testar a rota antes do vocabulário da F4.
- **Frases proibidas** (`ForbiddenPhrases` em `src/glowly/catalog/rules.py`): texto de look que nega a preservação é recusado. Ele vale também para os textos de prompt novos.
- **Enums de cena** (`src/glowly/models/enums.py`): `SceneType`, `Framing`, `LightSource` e os outros. O `labels.yaml` do conjunto usa os mesmos valores.
- **Leitura segura de dados** (`read_yaml` em `src/glowly/catalog/loader.py`): `safe_load` com limite de 64 KiB. Ela serve para os rótulos e as definições dos experimentos.
- **Guarda de nomes** (`src/glowly/guard/names.py`): vale para os textos de prompt e para os resultados gravados em `lab/`.
- **Saída da CLI** (`src/glowly/cli.py`): Typer com Rich, códigos 0, 1 e 2, texto de dados sem caracteres de controle, nenhum stack trace sem `--debug`.
- **Guia do conjunto de avaliação** (`docs/eval-set.md`): define a pasta `~/Pictures/Glowly Eval/`, uma subpasta por foto (`NN-<enquadramento>-<cena>`) e o `labels.yaml`.
- **Decisões que esta fase executa:** [ADR 0002](../../docs/adr/0002-transfer-light-and-color-onto-the-original.md) (o pixel final vem do original, proposto) e [ADR 0003](../../docs/adr/0003-use-the-plan-quota-through-the-antigravity-cli.md) (o `agy` oficial e o E9 antes de tudo, aceito).
- **Pesquisas:** [como o Nano Banana funciona](../../docs/research/2026-12-01-how-nano-banana-works.md) (plano dos experimentos, degradação em várias edições) e [rotas do plano](../../docs/research/2026-12-01-google-plan-routes.md) (o que o FAQ do Antigravity permite e proíbe).

### New Concepts Required

- **Pré-checagem:** confere o `agy` (instalado e logado, sem ler credencial), o conjunto de avaliação (fotos e rótulos válidos) e os modelos de visão, e diz o que resolve cada falta.
- **Cópia de envio:** a versão da foto que sai da máquina (etapa P1), reduzida e sem metadados.
- **Provedor `antigravity-cli`:** roda uma tarefa de edição do `agy` numa pasta temporária isolada, com tempo máximo, e devolve a imagem, o tempo e o que o `agy` relatou. Ele separa sucesso, cota esgotada, bloqueio de segurança e erro.
- **Prompt de edição como dado:** as camadas fixas (L1, L2, L3, L6 e L7) e o texto da tarefa do Antigravity em `data/prompts/` e `data/rules/preservation.yaml`, como manda a seção 13.1 do brief. A camada L4 vem do `prompt_style` do look até a F4.
- **Alinhamento:** o registro da saída no original e a transformação medida (translação, escala e rotação).
- **Métricas do laboratório:** enquadramento, SSIM de gradiente global, ΔE2000 médio entre a saída alinhada e o original, e, nos rostos, o erro dos landmarks normalizado pela distância interocular e a diferença dos blendshapes.
- **Experimento:** uma pergunta, as variantes, as fotos, os looks, as repetições e os critérios, definidos como dado.
- **Rodada:** a execução de um experimento, com um id. Fotos, cópias, saídas e o relato bruto do `agy` ficam numa pasta fora do repositório; só a tabela de métricas entra em `lab/results/`.
- **Livro de cota local:** conta as tarefas por dia e para no teto, antes de chamar o `agy`.
- **ADR do E9:** o veredito da rota, com os números.

### Key Business Rules

- **E9 primeiro:** nenhum outro experimento roda antes do ADR do E9. Se o E9 reprovar a rota, o ADR 0003 volta ao usuário, e o produto segue com o modo `parametric`.
- **Critérios do E9, fixados antes de rodar.** Valem para as tarefas que não forem barradas por segurança:
  - **Edição alinhável:** o alinhamento converge com translação de até 1% do lado, escala entre 0,98 e 1,02 e rotação de até 1°, em pelo menos 80% das tarefas. São os limiares de enquadramento da seção 9.1 do brief.
  - **Proporção:** a da saída fica a até 2% da proporção da cópia de envio, em pelo menos 80% das tarefas.
  - **Tamanho:** o lado maior da saída tem pelo menos 1024 px.
  - **O look chega:** o ΔE2000 médio entre a saída alinhada e o original é de pelo menos 2, ou seja, a mudança é perceptível, em pelo menos 80% das tarefas.
  - **Só a ferramenta de imagem:** o agente não roda comando nem toca arquivo fora da pasta da tarefa, em 100% das tarefas.
  - **Só informam, sem reprovar a rota:** o modelo usado, o repasse do prompt sem reescrita, o rosto (erro dos landmarks de até 0,03 e diferença máxima dos blendshapes de até 0,15), o tempo e a cota por tarefa. O modo fiel tolera rosto falho, porque o pixel do rosto vem do original.
- **Uma tarefa por foto,** sempre a partir do original, nunca uma interface genérica de modelo nem edição em cima de edição.
- **Cópia de envio:** lado maior de 2048 px no E9 (o E5 decide o valor final entre 1024, 2048 e 3072), JPEG q95, sRGB, sem EXIF, ICC nem GPS, com o nome `photo.jpg`.
- **Teto local:** padrão de 20 tarefas por dia no laboratório. Toda rodada mostra o total antes e pede confirmação, salvo `--yes`.
- **Nada de pessoas no repositório:** os resultados identificam cada foto só pelo nome da subpasta (`NN-<enquadramento>-<cena>`). Nome de subpasta fora desse padrão é recusado.
- **Bloqueio de segurança e cota esgotada** não geram nova tentativa: são registrados e contam no resultado.

## Strategic Approach

### Solution Direction

A fase constrói o caminho mínimo de uma foto até um número: a cópia de envio, uma tarefa do `agy` isolada, o alinhamento da saída ao original e as métricas. O `glowly lab` amarra esse caminho e roda experimentos definidos como dado. Ele grava os detalhes de cada rodada fora do repositório e publica só tabelas de métricas.

O primeiro uso real é o E9, com poucas fotos do conjunto e um orçamento de cota pequeno, para decidir se a rota do plano serve antes de investir no resto. Os experimentos E2 a E5, E7 e E8 ficam prontos no mesmo executor. As corridas deles dependem do resultado do E9, do conjunto completo e de um desenho de amostra que caiba na cota medida.

Os testes usam um `agy` falso e imagens sintéticas, para que a verificação nunca dependa de rede, de cota ou de fotos de pessoas.

### Experience Map

Não se aplica: a mudança não tem interface gráfica. O `glowly lab` é uma ferramenta de terminal para quem mantém o projeto.

### Key Design Decisions

| Decisão | Escolha | Trade-off | Porta |
| --- | --- | --- | --- |
| Escopo da `GLW-002` | O pipeline mínimo, o `glowly lab`, os sete experimentos definidos e a rodada do E9 com o ADR. As corridas de E2 a E5, E7 e E8 viram uma mudança seguinte, desenhada com a cota que o E9 medir | A fase fecha com uma decisão real e sem gastar cota às cegas; a F2 passa a ter duas mudanças, e os IDs das fases seguintes andam uma casa | pergunta |
| Orçamento de cota do E9 | 12 tarefas: 6 fotos (retrato fechado, meio corpo, corpo inteiro, grupo, perfil e uma abaixo de 1024 px) × 2 looks (`umbrella` e `neon`), com o teto de 20 por dia | Pouca cota para uma decisão de rota; a amostra é pequena para estatística e serve para um veredito de sim ou não | pergunta |
| Critérios do E9 | Fixados antes da rodada, com os limiares da seção 9.1 do brief; o rosto, o tempo e a cota só informam | Evita mover o alvo depois de ver os números; um limiar mal calibrado se corrige no ADR, com o motivo | veto |
| Isolamento do `agy` | Pasta temporária só com a cópia de envio e o texto da tarefa, sem nenhuma opção de aprovação automática de ferramentas, com tempo máximo e encerramento do processo inteiro. O E9 registra as ferramentas que o agente usou; se ele rodar comando fora da ferramenta de imagem, a rota volta ao usuário | Um texto dentro da foto pode tentar mandar no agente, e o isolamento reduz o estrago; restringir as ferramentas depende do que o `agy` oferece, e o E9 descobre | veto |
| Onde ficam fotos e saídas | Rodadas em `~/Pictures/Glowly Lab/<id da rodada>/`, fora do repositório, com cópia, saída, alinhada e o relato bruto do `agy`; no repositório só `lab/results/<experimento>.md` e `.csv` | Dá para ver o antes e o depois localmente; nada de pessoa no git | veto |
| Métricas | Alinhamento ECC, SSIM de gradiente global, ΔE2000 e landmarks e blendshapes do MediaPipe Face Landmarker; a segmentação (cabelo, pele, roupa) fica para a F3 | Cobre o que decide a rota e a identidade; a checagem por região completa é da F3 | veto |
| Prompts como dado | Camadas fixas e a tarefa do Antigravity em `data/prompts/` e `data/rules/preservation.yaml`, com o rascunho da seção 8.2 do brief; L4 vem do `prompt_style` do look; o validador de frases proibidas e a guarda de nomes valem para eles | Segue a regra 7 da constituição; o texto final sai de E2 e E3 | veto |
| Modelo do MediaPipe | Baixado uma vez por um comando explícito do laboratório, com o SHA-256 fixado, para a pasta de cache do usuário; nunca no import nem em teste | A única chamada de rede do Glowly fica visível e conferida; quem roda o laboratório precisa rodar o comando uma vez | veto |
| Dependências novas | numpy, opencv-python-headless, mediapipe, pillow e pillow-heif, com as licenças do código e dos pesos conferidas no canvas | São as bibliotecas de referência da seção 14 do brief; o MediaPipe traz dependências pesadas | veto |
| Testes | Um `agy` falso (script que grava uma saída controlada), imagens sintéticas e landmarks em matriz; a detecção de rosto real só no QA, com fotos locais | Nenhuma foto de pessoa no repositório e nenhuma rede; a integração do MediaPipe com rosto real fica sem teste automático | veto |
| Estrutura do código | `providers/`, `pipeline/` (entrada e geração), `vision/` (alinhamento, métricas, rostos) e `lab/`, como a seção 18 do brief | Os nomes já apontam para o pipeline completo | reversível |
| Formato dos resultados | Uma tabela Markdown e um CSV por experimento, com uma linha por tarefa e um resumo | Fácil de ler no PR e de comparar entre rodadas | reversível |
| Versões | Pacote `0.2.0`; `data/VERSION` `0.2.0`, porque entram arquivos de dados novos | Pré-1.0, como o SemVer prevê | reversível |

### Alternatives Considered

- **Rodar todos os experimentos nesta mudança:** cerca de 800 tarefas com as 40 fotos e todas as variantes, sem saber quanto a cota rende e com o E9 podendo invalidar a rota. É a alternativa da pergunta 1.
- **Testar a rota com a Gemini API paga:** controle total e modelo Pro, mas contraria o ADR 0003. Fica para quem ligar um provedor opcional, nos experimentos E1, E6 e E10.
- **Medir o rosto com um modelo de identidade (SFace):** a seção 14 do brief o reserva ao modo generativo; landmarks e expressão bastam para dizer se o rosto da saída serve.
- **Guardar as saídas no repositório com Git LFS:** contraria a regra de privacidade e a da constituição sobre fotos de pessoas.
- **Embutir o modelo do MediaPipe no pacote:** evita a rede, mas põe um binário de terceiros no repositório e no wheel; o download conferido por hash resolve com menos peso.

## Risk & Gap Analysis

| Critério de aceite | Coberto pela direção? | Lacuna ou risco |
| --- | --- | --- |
| 1. Pré-checagem | sim | O `agy` não está instalado nesta máquina; instalar e entrar com a conta é com você |
| 2. Cópia de envio | sim | HEIC depende do pillow-heif; a licença da libheif (LGPL) fica conferida no canvas |
| 3. Geração pelo `agy` | parcial | O formato da saída JSON do `agy` e o sinal de cota esgotada não estão documentados; o provedor guarda o relato bruto e o E9 documenta |
| 4. Alinhamento | sim | — |
| 5. Métricas | sim | A segmentação por região é da F3 |
| 6. `glowly lab run e9` | sim | — |
| 7. E2 a E5, E7 e E8 definidos | parcial | Definidos e testados com o `agy` falso; as corridas dependem da pergunta 1 |
| 8. ADR do E9 | parcial | Depende do `agy` logado e de pelo menos 6 fotos suas em `~/Pictures/Glowly Eval/`, que ainda não existe |
| 9. Verificação sem rede, `agy` ou fotos | sim | — |
| 10. Nada de pessoas no repositório | sim | — |

- **Riscos:**
  - A ferramenta de imagem do `agy` pode tratar a foto só como referência e gerar outra imagem → o critério de edição alinhável reprova, e o ADR 0003 volta para você. O modo `parametric` segue como plano B.
  - O agente pode reescrever o prompt → a tarefa pede repasse literal, o E9 registra o que for visível, e a checagem pega o que escapar.
  - Texto dentro de uma foto pode tentar mandar no agente do `agy` → pasta isolada, nenhuma aprovação automática de ferramentas, tempo máximo, e o critério "só a ferramenta de imagem" com 100% exigido.
  - A cota do plano não tem número oficial → orçamento pequeno, teto local, confirmação antes de cada rodada e parada no primeiro sinal de cota esgotada.
  - O FAQ do Antigravity proíbe usar o `agy` como proxy de modelo → toda chamada é a edição de uma foto, inclusive nas variantes dos experimentos.
  - O MediaPipe pode puxar dependências pesadas ou conflitantes com o OpenCV → o canvas confere as rodas para Python 3.12 e macOS arm64 e escolhe a variante do OpenCV compatível.
  - As saídas do modelo trazem pessoas → ficam só na pasta da rodada, fora do repositório; o `scripts/verify.sh` passa a recusar imagem dentro de `lab/`.
- **Lacunas:**
  - **O que só você pode fazer:** instalar o Antigravity CLI, entrar com a sua conta e juntar pelo menos 6 fotos com consentimento para o E9. O conjunto completo, de 40 fotos, só é necessário para os outros experimentos.
  - O desenho da amostra de E2 a E8 depende da cota medida no E9.
- **Quebra:** nenhuma. Os comandos são novos, o esquema dos looks não muda, e `data/VERSION` sobe para `0.2.0` pelos arquivos de prompt novos.
