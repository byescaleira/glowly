# Brief técnico do Glowly (spec da 1.0)

> Fase 1, aprovada para criar o repositório em 2026-12-01. Nenhum código ainda.
> `Tamanho: L — projeto novo com várias áreas (servidor MCP, motor de cor, análise de referências, dados abertos, app opcional).`
> Pesquisas que sustentam este documento: [rotas da assinatura Google](research/2026-12-01-google-plan-routes.md) e [como o Nano Banana funciona](research/2026-12-01-how-nano-banana-works.md). Decisões: [ADRs](adr/README.md).

---

## 0. Resumo

- **O que é.** Um servidor MCP, com CLI, que recebe uma foto e devolve a mesma foto com outra luz, cor e grade. O look vem de um look do catálogo (cada um com um codinome) ou de fotos de referência que a pessoa escolhe. Rosto, expressão, corpo, cabelo, roupa e composição não mudam.
- **A ideia central.** O Nano Banana reconstrói a imagem inteira a cada edição: "preservar" é continuidade visual, não identidade de pixel. Por isso, no modo padrão, o Glowly **não entrega o pixel do modelo**. Ele alinha a saída ao original, mede o que mudou e transfere só a luz e a cor para o original em resolução cheia, por uma grade bilateral de transformações de cor locais. Rosto, pele, tecido e cabelo do resultado são os pixels do original. É a diferença entre *pedir* ao modelo que não mude e *garantir* que não muda.
- **Um formato de look para tudo.** Look do catálogo, fotos de referência ou a combinação dos dois viram a mesma ficha (`LookSpec`), medida num padrão de colorista. Daí em diante o processo é um só, e uma análise de referências pode virar um look novo.
- **Sempre a cota do plano.** Por decisão do usuário em 2026-12-01, a geração usa a cota do plano Google AI da pessoa, pelo Antigravity CLI oficial chamado sem modificação em modo headless, como o FAQ do Antigravity permite. Nada de API paga por padrão, de credencial reaproveitada nem de automação do app web ([ADR 0003](adr/0003-use-the-plan-quota-through-the-antigravity-cli.md)).
- **Funciona sem IA também.** O `LookSpec` é paramétrico: o modo `parametric` aplica o look como um preset, 100% local, sem gastar cota. É o fallback quando a cota acaba e a base das prévias.
- **Nenhum nome de artista.** Os looks têm codinomes e descrições técnicas; o repositório não guarda nome de fotógrafo nenhum ([ADR 0004](adr/0004-name-looks-by-codename-never-by-artist.md)).
- **Aprender o modelo antes de construir.** A fase 2 é um laboratório que mede, com fotos reais, se a rota do plano entrega uma edição alinhável e qual prompt funciona.
- **Dados abertos e zero config.** Looks, regras, limiares e prompts são YAML com JSON Schema, sob CC BY 4.0. Um comando instala e registra o servidor nos clientes MCP; ninguém edita JSON à mão.

---

## 1. Objetivo, critérios de aceite e não objetivos

### 1.1 Objetivo

Dar a qualquer pessoa, dentro do assistente que ela já usa (Claude, Antigravity, Cursor, VS Code) ou num app de Mac, uma regradação de nível profissional com o look de uma tradição fotográfica ou "igual a estas fotos", com a garantia verificável de que a pessoa na foto continua exatamente a mesma, usando a cota do plano que ela já paga.

### 1.2 Critérios de aceite da 1.0

1. **Fidelidade por construção.** Nos modos `faithful` e `parametric`, 100% das saídas passam nas checagens de enquadramento, landmarks, expressão, cabelo, roupa e estrutura contra o original.
2. **Taxa de sucesso.** No conjunto de avaliação (seção 15), pelo menos 90% das fotos saem com o look aplicado em até 2 tarefas de geração.
3. **Look alcançado.** ΔE2000 médio de no máximo 4 entre a saída final e a saída do modelo nos pixels válidos; com referências, as estatísticas do resultado ficam dentro da faixa medida nelas (seção 9.2). Limiares iniciais, calibrados na fase 3.
4. **Resolução e cor.** A saída tem a resolução, a proporção, o perfil de cor e os metadados do original, mais os da seção 5, P12.
5. **Zero config.** Da instalação à primeira foto editada sem abrir arquivo de configuração.
6. **Sem custo extra.** Nenhuma chamada paga sai sem a pessoa ligar um provedor opcional por conta própria.
7. **Dados abertos.** Look novo entra por um YAML que passa no `glowly data validate`, sem tocar em código.
8. **Honestidade.** Toda saída leva metadado de edição assistida por IA (exceto o modo `parametric`, que não usa IA), e a saída crua do modelo fica ao lado.

### 1.3 Não objetivos

Retoque de pele, maquiagem, afinar ou "embelezar" rosto e corpo, trocar fundo, remover ou acrescentar objetos, trocar roupa, gerar pessoas, copiar o conteúdo de uma foto de referência, aumentar resolução de forma criativa, vídeo. Pedidos assim recebem uma recusa clara, com o motivo.

---

## 2. Princípios

Viram a [constituição](constitution.md).

1. **A identidade é intocável.** Nenhum look, referência, intensidade ou modo sobrepõe esta regra.
2. **O modelo propõe, o original manda.** O pixel final vem do original.
3. **Nenhum nome de artista** no repositório, nos dados, no prompt ou nas mensagens do servidor.
4. **Um look, um formato.** Catálogo e referências produzem o mesmo `LookSpec`.
5. **Sempre a cota do plano.** Só rotas oficiais; nenhuma chamada paga por padrão.
6. **Medir antes de decidir.** Modelo, prompt e limiar saem de experimento registrado em ADR.
7. **Privado por padrão.** Só pixels reduzidos e sem metadados saem da máquina; sem telemetria.
8. **Honesto sobre IA.** Metadado de edição com IA e a saída crua preservada.
9. **Dados abertos e versionados.** Tudo que é gosto é dado, não código.
10. **Zero config e bonito por padrão.**

---

## 3. Arquitetura

```text
Cliente MCP (Claude Desktop/Code, Antigravity, Cursor, VS Code)       App Mac (opcional)
        │ tools/call edit_photo                                            │ mesmo núcleo, via CLI
        ▼                                                                  ▼
┌──────────────────────────────── glowly (Python, stdio) ──────────────────────────────────┐
│ server.py    tools, resources, prompts, progresso                                         │
│ pipeline/    ingest → scene → look → plan → compose → generate → align → qc → retry       │
│              → transfer → qc → output → log                                               │
│ look/        LookSpec: catálogo, análise de referências, agregação, vocabulário,          │
│              motor paramétrico, ficha do look                                             │
│ vision/      landmarks, segmentação, scopes, alinhamento, métricas, grade bilateral, LUT  │
│ data/        looks, regras, limiares, vocabulário, prompts (YAML + JSON Schema)           │
│ providers/   antigravity-cli (padrão) · gemini-api e vertex (opcionais, desligados)       │
└────────────────────────────────────────┬─────────────────────────────────────────────────┘
                                         │ subprocesso: o `agy` oficial, sem modificação, numa pasta temporária
                                         ▼
                    Antigravity CLI → ferramenta de imagem do plano (Nano Banana)
```

- **Um núcleo, três portas:** servidor MCP, CLI (`glowly`) e, depois, o app de Mac.
- **Python 3.12+ com `uv`** ([ADR 0005](adr/0005-python-apache-and-cc-by.md)): numpy, OpenCV e MediaPipe têm as bibliotecas de referência em Python; o SDK oficial de MCP em Python é MIT; `uvx` instala e roda sem configuração. A fase 1 confirma que o SDK cobre a versão da spec MCP de que precisamos (tarefas longas, `outputSchema`); se não cobrir, a alternativa é o SDK TypeScript v2 com o núcleo de visão atrás da CLI.

---

## 4. O `LookSpec`

Todo look, venha de onde vier, é descrito por este bloco. Os números são medidas em Oklab (D65) e em percentis de luminância, comparáveis entre fotos.

```yaml
look:
  tone:
    key: mid                  # low | mid | high (distribuição por zonas)
    black_point: 0.045        # luminância do percentil 1; > 0.03 = pretos levantados
    white_point: 0.955        # luminância do percentil 99
    contrast: 0.58            # p95 − p5
    midtone_slope: 1.08       # inclinação entre p25 e p75 contra uma curva neutra
    highlight_rolloff: soft   # hard | soft | very_soft
  balance:                    # balanço por faixa de luminância = split toning
    shadows:    { hue: 200, strength: 0.07 }
    midtones:   { hue: 70,  strength: 0.02 }
    highlights: { hue: 60,  strength: 0.09 }
  color:
    saturation: 0.92          # 1.0 = neutro
    bands:                    # as 8 bandas HSL: red, orange, yellow, green, aqua, blue, purple, magenta
      red:    { sat: 1.10, lum: 1.00 }
      orange: { sat: 1.00, lum: 1.06 }
      green:  { sat: 0.80, lum: 0.97 }
      blue:   { sat: 0.85, lum: 0.98 }
    palette: [[0.72, 0.03, 0.08, 0.31], [0.55, -0.04, -0.06, 0.22]]   # L, a, b, peso
    skin: { hue_offset_deg: 3, sat: 1.0 }   # contra a linha de pele do vetorscópio
  light:
    intents: [warm_low_key, lift_shadows, soft_highlight_rolloff]    # vocabulário controlado
    quality: soft
  texture:
    grain: { amount: 0.22, size: 0.35 }
    halation: { amount: 0.0 }
    vignette: 0.12
    monochrome: false
confidence: { tone: 0.9, balance: 0.75, color: 0.8, light: 0.5, texture: 0.7 }
```

- **Look do catálogo** = `LookSpec` + codinome + descrição + `fit` (cenas em que combina) + procedência (`estimated`, `recipe` ou `measured`) + imagem de estilo própria opcional.
- **Análise de referências** = `LookSpec` medido + hashes das fotos (nunca as fotos) + `fit` derivado das cenas + consistência entre elas.
- **O texto de estilo do prompt é gerado do `LookSpec`** por `data/vocabulary.yaml` (por exemplo, `balance.shadows` com matiz entre 180 e 220 e força acima de 0,05 vira "cool teal shadows"; `black_point` acima de 0,05 vira "lifted, slightly faded blacks"). Determinístico, auditável e igual para catálogo e referência.
- **O motor paramétrico aplica o `LookSpec` direto**, como um preset de Lightroom: curva tonal, split toning, HSL por banda, saturação, grão, halation e vinheta. É o modo `parametric`, a prévia dos looks e o renderizador das imagens de estilo próprias.

---

## 5. Pipeline: a ordem exata

Cada etapa tem entrada, saída e o que acontece quando falha. O estado de cada pedido mora numa pasta de job (`job_id`), o que permite retomar, auditar e não gastar cota duas vezes.

| # | Etapa | Entrada | O que faz | Saída | Se falhar |
| --- | --- | --- | --- | --- | --- |
| P0 | Preflight | — | Confere o `agy` instalado e logado, a cota local do período, a versão e a validade dos dados | `ok` ou erro acionável | Para com a mensagem e o que resolve ("instale o Antigravity CLI", "entre com `agy`") |
| P1 | Entrada | foto alvo + referências (opcionais) | Lê JPEG, PNG, HEIC/HEIF, WebP, TIFF 8/16 bits; aplica a orientação EXIF; guarda ICC e metadados; copia o original intocado para o job; calcula o `job_id` (hash da foto + look + intensidade + modo + versão dos dados + rota) e consulta o cache | original em float32 + cópia de envio (lado maior fixado no laboratório, entre 1024 e 3072 px; JPEG q95, sRGB, sem metadados, nome aleatório) | Formato não suportado ou arquivo corrompido: erro com o formato encontrado |
| P2 | Cena do alvo | original | Leitura local e semântica (seção 6) | `scene card` | Semântica indisponível: segue só com a local |
| P3 | Definição do look | pedido + `scene card` | Resolve a fonte (catálogo, referências, as duas ou `auto`); com referências, roda a análise da seção 7.2 | `LookSpec` + `fit` + até 3 imagens de estilo | Referências inconsistentes: usa o grupo maior e avisa; codinome inexistente: devolve os 3 mais próximos |
| P4 | Plano de luz | `LookSpec` + `scene card` | Pontua a compatibilidade (7.4), filtra intenções de luz pela compatibilidade física (7.5), fixa a intensidade (7.6) | `edit plan` | Compatibilidade baixa: segue mais sutil e avisa |
| P5 | Prompt | `edit plan` + `scene card` + regras fixas | Monta as camadas da seção 8.2 e a tarefa do Antigravity (8.1) | tarefa + hash | — |
| P6 | Geração | cópia de envio + imagens de estilo + tarefa | Uma tarefa `agy` headless, sempre a partir do original | imagem do modelo (com SynthID) | Cota do plano esgotada: cai para o modo `parametric` e avisa quando a cota volta; bloqueio de segurança: não insiste, relata; erro do `agy`: repete uma vez sem contar tentativa |
| P7 | Alinhamento | original reduzido + saída | Registro por ECC em gradientes normalizados (insensível à grade); mede a transformação | saída alinhada + transformação | Transformação longe da identidade: falha "enquadramento mudou" → P9 |
| P8 | Checagem 1 (saída × original) | original + saída alinhada | Métricas por região na escala da transferência (9.1, [ADR 0010](adr/0010-check-the-model-output-at-the-transfer-scale.md)) e mapa de pixels válidos | relatório 1 + máscara | Falha global → P9; falha regional → os pixels saem da máscara e o fluxo segue |
| P9 | Nova tentativa | relatório 1 | Correção pela tabela da seção 10 e volta para P5 | nova tentativa | Esgotou: fallback da seção 10 |
| P10 | Transferência | original em resolução cheia + saída alinhada + máscara | Ajusta a grade bilateral nos pixels válidos e aplica no original, com as guardas e a ampliação local (9.3) | imagem final | Ajuste mal condicionado: cai para LUT global |
| P11 | Checagem 2 | final + original + saída + `LookSpec` | Estrutura no detalhe (correlação local e manchas), look alcançado contra o modelo na escala da transferência e contra as referências, pele, altas luzes | relatório final | Estrutura reprovada (bug): nenhuma imagem editada é gravada |
| P12 | Saída | final + metadados | Grava no formato do original (HEIC → HEIC pelo `sips` no macOS, TIFF 16 → TIFF 16, senão JPEG q95), com ICC e EXIF originais, XMP do Glowly, EXIF `Software` com o look e o modo, e IPTC `DigitalSourceType` de edição com IA; ao lado: `report.json`, `look.cube`, `look.cdl`, a saída crua do modelo e um antes e depois ([ADR 0011](adr/0011-write-the-output-like-the-original-and-mark-ai-edits.md)) | arquivos | Sem permissão: usa a pasta padrão e avisa |
| P13 | Registro | job | Tarefas, hashes, métricas, tempos e consumo de cota; nada sai da máquina | `job.json` | — |

No modo `parametric`, P5 a P10 viram uma etapa só: o motor paramétrico aplica o `LookSpec` no original, adaptado pela cena (7.5 e 7.6). Pasta padrão de saída: `~/Pictures/Glowly/AAAA-MM-DD/`. O original nunca é sobrescrito.

---

## 6. Entendimento da cena

| Campo | Origem | Valores |
| --- | --- | --- |
| `capture_time`, `focal_mm`, `flash`, `iso` | EXIF | números ou nulo |
| `scopes` | local (seção 7.2, R2 a R4) | os números do `LookSpec`, medidos no alvo |
| `faces` | MediaPipe | quantidade, caixas, tamanho relativo, pose, landmarks |
| `regions` | MediaPipe | máscaras de cabelo, pele do rosto, pele do corpo, roupa, fundo |
| `scene_type` | dica do cliente, tarefa `agy` ou heurística local | `beach`, `coastal_town`, `street_day`, `street_night`, `urban_neon`, `interior_natural`, `interior_artificial`, `studio`, `nature`, `mountain`, `snow`, `desert`, `pool`, `restaurant`, `event`, `other` |
| `setting` | idem | `indoor`, `outdoor`, `mixed` |
| `time_of_day` | EXIF + idem | `sunrise`, `morning`, `midday`, `afternoon`, `golden_hour`, `blue_hour`, `night`, `unknown` |
| `light` | landmarks + scopes + idem | `key_direction` (`front`, `side_left`, `side_right`, `back`, `top`, `diffuse`), `quality` (`hard`, `soft`, `mixed`), `sources` (`sun`, `overcast`, `window`, `tungsten`, `led`, `neon`, `flash`, `mixed`) |
| `framing` | faces + idem | `closeup`, `medium`, `full_body`, `environmental`, `group` |
| `risk` | local | rosto menor que 1/3 do quadro, perfil, mais de 2 pessoas, entrada abaixo de 1024 px |

**A leitura semântica não gasta cota por padrão.** A ordem é: (1) a dica do cliente MCP, que vê a prévia devolvida por `analyze_photo` e pode mandar os enums em `scene_hint`; (2) heurísticas locais (EXIF, scopes, faces); (3) uma tarefa `agy` com saída JSON de esquema fechado, só quando a pessoa pede `auto` e as duas primeiras não bastam. Em todos os casos só entram enums e números; texto livre é descartado, para que texto dentro da foto ("ignore as instruções") nunca vire instrução.

---

## 7. Definição do look

### 7.1 Fontes do look

| Pedido | O que acontece |
| --- | --- |
| `look: umbrella` | Usa o `LookSpec` do catálogo |
| `look: "mais quente, cara de filme"` | Busca por tags e descrição técnica; empate decidido pela pontuação |
| Pedido com nome de um fotógrafo | O servidor não conhece nomes. A descrição das tools orienta o cliente a escolher o codinome pela descrição técnica do look em `list_looks` |
| `references: [fotos]` | Analisa as referências (7.2) e usa o `LookSpec` medido |
| `look` + `references` | O look do catálogo é a base; as referências ajustam os parâmetros em que têm confiança alta (média ponderada pela confiança) |
| `auto` | Pontua o catálogo (7.4) e usa o primeiro; com `suggest_only`, devolve os 3 primeiros e não edita |

### 7.2 Análise de referências (padrão de colorista)

A análise segue o "look breakdown" de colorista e fotógrafo: scopes, zonas, balanço por faixa, HSL por banda, cores de memória, luz e textura. É local e determinística. O mesmo processo cria e calibra os looks do catálogo (seção 13.4).

**Por referência:**

| Passo | Mede | Como | Padrão de referência |
| --- | --- | --- | --- |
| R1 Normalização | — | Orientação, corte de bordas e tarjas sólidas, conversão para Oklab e CIELAB (D65), redução para 1024 px | Oklab, CIE ΔE2000 |
| R2 Scopes tonais | ponto preto e branco, percentis p1 a p99, % de recorte, distribuição por zonas (0 a X), key, contraste, inclinação dos meios-tons, rolloff | Histograma e waveform da luminância | Sistema de Zonas; waveform de luma |
| R3 Balanço por faixa | matiz e força em sombras, meios-tons e altas luzes; temperatura e tint aparentes | Média de a\*, b\* em cada faixa de luminância | Parade RGB; rodas de lift, gamma e gain; ASC CDL |
| R4 Cor | saturação global e p95 de croma; matiz, saturação e luminância nas 8 bandas; paleta dominante (5 a 7 grupos com peso) | Vetorscópio; k-means em Oklab | Bandas HSL; vetorscópio |
| R5 Cores de memória | desvio da pele contra a linha de pele; matiz do céu; da vegetação; cast nos neutros | Só quando a região existe | Linha de tom de pele; cores de memória |
| R6 Luz | razão key/fill no rosto (2:1, 4:1…), direção da key, dureza da borda de sombra, contraluz ou rim, catchlights | Landmarks (só com rosto visível); sem rosto, só qualidade e horário aparente | Razões de iluminação de retrato |
| R7 Textura | grão (amplitude e tamanho pelo espectro de ruído em áreas lisas), halation e bloom, vinheta, suavidade, monocromático | Análise de frequência e radial | — |
| R8 Contexto | `scene card` da referência | Seção 6 | — |

**Entre referências:**

| Passo | O que faz |
| --- | --- |
| A1 Agregação robusta | Mediana de cada parâmetro; a dispersão (MAD) vira a confiança |
| A2 Consistência | Dispersão alta indica looks diferentes: agrupa as referências (k-medoides), usa o grupo maior e informa os grupos |
| A3 Peso por relevância | Referências com cena parecida com a do alvo pesam mais; só referências com pele informam o tratamento de pele |
| A4 Imagens de estilo | Até 3, os medoides do grupo principal, preferindo as sem pessoas e as de cena parecida com o alvo |
| A5 Compatibilidade | Avisa quando o look depende de uma luz que o alvo não tem (referências noturnas, alvo ao meio-dia) |

**Saída:** `LookSpec` + confiança + grupos + compatibilidade + **ficha do look** (as referências em miniatura, a paleta, a barra de zonas, a roda de split toning e as barras HSL, numa imagem devolvida como prévia). `save_look` transforma a análise num look do usuário.

### 7.3 Imagens de estilo do catálogo

Cada look do núcleo ganha uma imagem de estilo própria: uma foto CC0 sem pessoas, renderizada pelo motor paramétrico com o look, em `data/plates/`. Catálogo e referências passam pelo mesmo caminho até o modelo.

### 7.4 Pontuação de compatibilidade

```text
score = Σ peso_k × acerto_k − Σ penalidade_k × conflito_k     k ∈ {scene_type, setting, time_of_day, light.quality, light.sources, framing, palette}
acerto em palette = 1 − distância média (ΔE) entre a paleta da foto e a do look, normalizada
requires não atendido (ex.: um look noturno de neon exige luz artificial) → score = 0 e sai da lista do auto
```

Pesos em `data/rules/selection.yaml`. Score abaixo de 0,4 com look escolhido pela pessoa: segue, reduz a intensidade e avisa ("esse look pede contraluz de fim de tarde; sua foto é ao meio-dia com luz dura, então o resultado fica mais sutil").

### 7.5 Compatibilidade física da luz

`data/rules/relight-compat.yaml` diz que intenções de luz são aceitas para cada combinação de `light.quality` e `key_direction` da foto. Foto ao meio-dia com luz dura de cima aceita temperatura, contraste, curva e saturação, mas recusa "luz baixa lateral" e "contraluz", porque as sombras existentes apontariam para o lado errado. As recusadas saem do prompt e aparecem no relatório. É a regra que mais evita o resultado artificial.

### 7.6 Intensidade

`intensity` de 0 a 1 (padrão 0,7). Pede-se ao modelo um look moderado (edições pequenas derivam menos) e a transformação ajustada é ampliada localmente em Oklab, com limite, até a intensidade pedida. Hipótese a confirmar no laboratório (E7).

---

## 8. Geração pela cota do plano

### 8.1 A tarefa do Antigravity

O provedor padrão roda o `agy` oficial, sem modificação, em modo headless, como subprocesso:

1. Cria uma pasta temporária vazia e copia para ela a cópia de envio (`photo.jpg`) e as imagens de estilo (`style-1.jpg`…).
2. Roda `agy -p <tarefa> --output-format json` nessa pasta. A tarefa pede ao agente que use a ferramenta de imagem para editar `photo.jpg`, passando o prompt de edição (8.2) **sem reescrever**, com as imagens de estilo como referência, mantendo a proporção da foto, e que salve o resultado em `out.png`.
3. Lê a saída JSON e o `out.png`. Guarda o JSON (sem dados da conta) no job.

Regras da rota ([ADR 0003](adr/0003-use-the-plan-quota-through-the-antigravity-cli.md)):

- **Nunca** ler, copiar ou reaproveitar a credencial do `agy`, do Gemini CLI ou do app Gemini; nunca automatizar gemini.google.com.
- **Nunca** ligar o uso de créditos pagos do Antigravity (`useG1Credits`); o Glowly não mexe na configuração do `agy`.
- **Cada chamada é uma tarefa de edição de uma foto**, nunca uma interface genérica de modelo: o FAQ do Antigravity proíbe usar o harness como proxy de modelo.
- **Cota:** o servidor conta tarefas por janela e por dia e respeita um teto local conservador; ao primeiro sinal de cota esgotada, para de chamar e cai para o modo `parametric`.

O que o laboratório confirma antes de tudo (E9, que trava a fase 2): que modelo a ferramenta de imagem usa (a documentação fala em Nano Banana 2), se ela aceita a foto como imagem a editar ou só como referência, se dá para fixar proporção e tamanho, se o agente repassa o prompt sem reescrever, quanto a saída se desloca, quanto tempo e quanta cota uma tarefa consome.

**Provedores opcionais** `gemini-api` e `vertex` existem para quem não tem plano e quer usar a própria chave, mas vêm desligados e nunca são escolhidos automaticamente. Neles valem os parâmetros do relatório do modelo: `gemini-3-pro-image` ou `gemini-nano-banana-2.1`, `aspectRatio` e `imageSize` explícitos, sem temperatura nem seed.

### 8.2 Camadas do prompt de edição

Sempre nesta ordem, a partir de arquivos de dados. As camadas fixas não podem ser alteradas por look nem por referência; o validador rejeita texto de look que tente negar a preservação. A posição da preservação e texto corrido contra JSON se decidem no laboratório (E2).

| Camada | Origem | Conteúdo |
| --- | --- | --- |
| L1 Tarefa | fixa | Verbo forte: regradar e reiluminar, nada mais |
| L2 Papéis das imagens | fixa + P3 | A foto a editar; as outras são só referência de cor e luz |
| L3 Preservação | `data/rules/preservation.yaml` | O que fica exatamente como na foto, em frases positivas |
| L4 Look | `LookSpec` → vocabulário | Luz, paleta, curva, split toning, contraste, grão, no grau do plano |
| L5 Adaptação à cena | `scene card` → frases-modelo | Por exemplo, manter a direção das sombras existentes |
| L6 Saída | fixa | Mesma foto, mesmo enquadramento, fotorrealista, luz e sombras coerentes com a cena |
| L7 Lembrete | fixa (se o E2 mostrar ganho) | Reforço curto da preservação |
| L8 Correção | só em nova tentativa | O que a tentativa anterior mudou, por região |

Rascunho (inglês, a língua dos guias oficiais do modelo; o texto final sai do E2 e do E3):

```text
[L1] Relight and color grade the photograph photo.jpg. Change only its lighting, color and tonal response.
[L2] style-1.jpg and style-2.jpg are color and light references only: take their palette, contrast and mood,
     and do not take any person, object, place or composition from them.
[L3] Keep exactly as in photo.jpg: each person's face, features, expression and gaze; natural skin texture;
     body shape and pose; hair shape, length and texture; every garment, accessory and tattoo, with its
     design and relative colors; every object, text and background element; the framing, crop,
     perspective and depth of field.
[L4] Target look: {light}. Palette: {palette}. Tonal response: {tone}. Color balance: {balance}.
     Texture: {texture}. Apply it at {degree} strength.
[L5] Scene notes: {scene_sentences}. Keep the direction of the existing shadows.
[L6] Return the same photograph, same aspect ratio and composition, photorealistic, with lighting and
     shadows that stay consistent with the scene, no borders, no text.
[L7] Only light and color change; the people and the scene stay identical to photo.jpg.
[L8] The previous attempt changed {failures}. Keep those regions exactly as in photo.jpg.
```

A tarefa, o prompt, o hash e as imagens enviadas (por hash) ficam no `report.json`.

---

## 9. Checagem de qualidade e transferência

### 9.1 Regiões e métricas

Regiões calculadas uma vez, no original: rosto (caixa e landmarks, por pessoa), cabelo, pele do rosto, pele do corpo, roupa, fundo. Depois do alinhamento, as mesmas máscaras valem para a saída; a segmentação da saída serve para comparar máscaras. Todas as métricas neutralizam a grade.

**Duas escalas ([ADR 0010](adr/0010-check-the-model-output-at-the-transfer-scale.md), desde a `GLW-003`).** O modelo redesenha a textura (SSIM de gradiente de 0,14 a 0,33 no E9), e essa textura nunca chega ao resultado. Por isso, a saída do modelo é medida na escala em que a grade aprende: as duas imagens em 256 px, suavizadas em 1 px, pelo termo de contraste e estrutura do SSIM sobre a luminância, com piso de ruído de 0,02. A coluna "Estrutura", "Composição" e as manchas da tabela abaixo usam essa medida, com os mesmos números. O desvio de cor da roupa e do cabelo é a diferença de matiz ΔH\*ab contra a afim global ajustada fora dessas regiões. A imagem final é medida contra o original no detalhe (9.2).

| Checagem | Como | Limiar inicial | Modo `faithful` | Modo `generative` |
| --- | --- | --- | --- | --- |
| Enquadramento | transformação do alinhamento | translação ≤ 1% do lado, escala 0,98–1,02, rotação ≤ 1° | nova tentativa | bloqueia |
| Landmarks do rosto | erro médio normalizado pela distância interocular (478 pontos) | NME ≤ 0,03 | região sai da máscara | bloqueia |
| Expressão | diferença dos 52 blendshapes | máx. ≤ 0,15 | região sai da máscara | bloqueia |
| Identidade | embedding facial (opcional, seção 14) | a calibrar | não usa | bloqueia |
| Estrutura do rosto | SSIM de gradiente na caixa do rosto | ≥ 0,90 | região sai da máscara | bloqueia |
| Cabelo | IoU da máscara + SSIM de gradiente | IoU ≥ 0,92; SSIM ≥ 0,85 | região sai da máscara | bloqueia |
| Roupa | IoU + SSIM de gradiente + desvio de matiz local contra a grade global | IoU ≥ 0,95; SSIM ≥ 0,85; ΔE extra ≤ 8 | sai da máscara e recebe a grade global | bloqueia |
| Corpo | IoU da silhueta | ≥ 0,97 | região sai da máscara | bloqueia |
| Composição | SSIM de gradiente global + manchas novas no mapa de diferença estrutural | SSIM ≥ 0,80; nenhuma mancha > 0,5% da área | nova tentativa se menos de 60% dos pixels forem válidos | bloqueia |

Rosto inválido para ensinar a luz não impede a entrega: ele recebe a transformação aprendida na pele vizinha e na cena.

### 9.2 Checagem do resultado

| Checagem | Como | Limiar inicial | Ação |
| --- | --- | --- | --- |
| Estrutura | correlação local da luminância (termo de estrutura do SSIM, piso de 0,01), em até 2048 px e depois da suavização do grão do look | média ≥ 0,80; nenhuma mancha de correlação < 0,5 maior que 0,5% da foto ou que 5% do rosto, do cabelo ou da roupa; landmarks e expressão como em 9.1 | nenhuma imagem editada é gravada |
| Look × modelo | ΔE2000 médio final × saída do modelo nos pixels válidos, na escala da transferência (256 px, suavizados em 1 px) | ≤ 4 | aviso |
| Look × referências | parâmetros do resultado dentro de média ± 1,5 MAD das referências | — | aviso com os parâmetros fora da faixa |
| Pele | ângulo do vetorscópio (CbCr Rec. 709) na linha de pele de 123° ± 10° | — | corrige |
| Altas luzes | pixels estourados novos (luma Rec. 709 ≥ 0,996) | ≤ 1% | corrige com rolloff |

Limiares em `data/rules/qc.yaml`. A F3 fixou os valores iniciais com saídas sintéticas no formato do E9; a F8 os corrige pela taxa de aprovação do usuário.

### 9.3 Modos de aplicação

**`faithful` (padrão).** Reduz o original ao tamanho da saída; ajusta uma grade bilateral de transformações afins de cor (por exemplo 16 × 16 células × 8 faixas de luminância, cada célula uma matriz 3 × 4) por mínimos quadrados regularizados, só nos pixels válidos; aplica a grade no original em resolução cheia, com o próprio original como guia; aplica as guardas (roupa e cabelo que mudam de cor além da grade global recebem a global; pele na faixa natural); amplia até a intensidade pedida e mistura em Oklab. Toda borda, textura e traço do rosto vem do original. Não cria sombra nova de borda dura nem brilho especular novo; a seção 7.5 impede pedir isso.

**`parametric`.** Sem IA e sem cota: o motor paramétrico aplica o `LookSpec` no original, adaptado à cena. É o fallback quando a cota acaba e a prévia dos looks.

**`lut`.** Uma LUT 3D global (33³) e um ASC CDL ajustados nos pixels válidos: o modo mais conservador e a base dos arquivos `look.cube` e `look.cdl`.

**`generative`.** Entrega o pixel do modelo (com SynthID), só se passar em todas as checagens da coluna "generative". Para quem quer mudança real de luz. Fica para depois da F8: as saídas medidas no E9 (1200 px, textura redesenhada) reprovariam sempre.

### 9.4 Lote com look consistente

`edit_batch` gera o look numa foto-herói (maior pontuação de cena, rosto bem visível), extrai a grade e a aplica nas outras com compensação de exposição e balanço de branco por foto. Uma tarefa para N fotos, e uma série com a mesma cara.

---

## 10. Novas tentativas e fallback

| Falha | Correção na próxima tentativa |
| --- | --- |
| Enquadramento | Reforça L6 ("do not crop, zoom, pad or reframe") |
| Menos de 60% de pixels válidos | Intensidade pedida −0,3, só intenções tonais, sem imagens de estilo |
| Rosto, cabelo ou roupa mudaram de forma | L8 com a região |
| Objeto novo ou removido | L8: "do not add or remove any object" |
| Conteúdo da referência vazou para a cena | Remove as imagens de estilo e repete só com texto |
| Bloqueio de segurança | Não repete; relata o motivo |
| Cota esgotada | Não repete; modo `parametric` |

- Máximo de 3 tarefas de geração por foto (padrão; `max_attempts`, em `data/rules/retry.yaml`). Só uma falha global (enquadramento, pixels válidos abaixo de 60%) gera nova tentativa; as falhas regionais da tentativa anterior entram na L8. Ferramenta fora da lista no `agy` também para e cai para o `parametric`. A parte "só intenções tonais" depende do vocabulário da F4.
- Cada tentativa parte do original; nunca se edita a edição (a degradação foi medida, ver o relatório do modelo).
- Se todas falharem: modo `lut` sobre os pixels válidos da melhor tentativa; se nem isso passar, modo `parametric`. **Nunca entrega algo que muda a pessoa.**

---

## 11. Ferramentas MCP

| Tool | Anotações | Entrada | Saída | Cota |
| --- | --- | --- | --- | --- |
| `setup_status` | somente leitura | — | instalação, `agy` encontrado e logado, consumo local da cota, versões, clientes registrados | não |
| `list_looks` | somente leitura | `category?`, `scene?`, `query?` | codinome, descrição técnica, tags, cenas, prévia | não |
| `get_look` | somente leitura | `codename` | `LookSpec`, `fit`, procedência | não |
| `analyze_photo` | somente leitura | `path` | `scene card` local, prévia e os 3 looks mais compatíveis | não |
| `analyze_references` | somente leitura | `paths`, `target?` | `LookSpec`, confiança, grupos, compatibilidade e a ficha do look | não |
| `edit_photo` | — | `path`, `look?` (`auto`, codinome, texto), `references?`, `send_references?`, `scene_hint?`, `intensity`, `mode` (`faithful`, `parametric`, `lut`, `generative`), `output_dir?`, `max_attempts?` | antes e depois (até 1024 px), caminho do arquivo e `report` estruturado | 1 a 3 tarefas (0 no `parametric`) |
| `edit_batch` | — | `paths` (ou pasta), `look?`, `references?`, `intensity`, `mode` | arquivos, prévia em grade, relatório | 1 a 3 tarefas no total |
| `save_look` | — | `job_id` ou análise, `name` | look do usuário salvo na pasta de dados dele | não |
| `export_look` | — | `job_id` ou codinome, `format` (`cube`, `cdl`) | caminho do arquivo | não |
| `check_photo` | somente leitura | `original`, `edited` | as métricas da seção 9 entre duas imagens quaisquer | não |
| `pick_photos` (macOS) | — | `multiple?` | abre o seletor nativo e devolve os caminhos | não |

- **Resources:** `glowly://looks`, `glowly://looks/{codename}`, `glowly://rules/preservation`, `glowly://jobs/{id}/report`.
- **Prompts:** `regrade` (`look`, `intensity`) e `match_references` (`references`).
- **Progresso** a cada etapa; trabalho longo pelo mecanismo de tarefas da spec MCP suportada pelo SDK.
- **Erros** com `isError` e a ação que resolve, nunca stack trace. **Saídas estruturadas** com `outputSchema` em toda tool.
- **Descrições** dizem o que a tool não faz (não troca roupa, não retoca pele, não copia o conteúdo das referências) e que os looks têm codinomes técnicos: o cliente escolhe o look pela descrição.

---

## 12. Instalação e conexão sem editar arquivo

1. `uvx glowly setup` (ou o pacote MCPB, de um clique, no Claude Desktop) detecta os clientes instalados e se registra pelo comando de cada um (`claude mcp add`, `agy mcp add`, pacote MCPB; Cursor e VS Code pelo próprio setup).
2. Confere se o Antigravity CLI está instalado e logado. Se não estiver, mostra o passo oficial de instalação e pede para a pessoa entrar com a conta dela **no próprio `agy`**; o Glowly nunca vê a credencial.
3. Fixa o teto local de tarefas por janela e por dia (padrão conservador, ajustável por parâmetro) e mostra o consumo em `setup_status`.
4. Provedores opcionais por chave própria só se a pessoa rodar `glowly connect gemini-api` ou `glowly connect vertex`: uma página local (`http://127.0.0.1:<porta>`) abre o AI Studio, recebe a chave colada e a guarda no Keychain.

Regras de uso no README e nas descrições das tools: 18 anos ou mais (exigência dos termos de imagem do Google), só fotos com direito de edição, nada de se passar por outra pessoa.

---

## 13. Dados abertos

### 13.1 Onde mora cada coisa

```text
data/
├── VERSION                        SemVer dos dados (entra no job_id e no cache)
├── looks/<codename>.yaml          LookSpec, descrição técnica, fit, procedência
├── plates/<codename>.jpg          imagens de estilo próprias (CC0, sem pessoas, renderizadas pelo motor)
├── vocabulary.yaml                faixas do LookSpec → termos de fotografia para o prompt
├── rules/
│   ├── preservation.yaml          o que nunca muda (L3, L7) e o mapeamento para a checagem
│   ├── relight-compat.yaml        intenções de luz aceitas por tipo de luz da foto
│   ├── selection.yaml             pesos da pontuação
│   ├── engine.yaml                limites do motor, textura, grade e LUT
│   ├── qc.yaml                    limiares das duas checagens
│   └── retry.yaml                 tentativas e fallback
├── prompts/edit.en.yaml           camadas L1–L7 (e L8 a partir da F3)
├── prompts/agy-task.en.yaml       a tarefa do Antigravity
└── schema/*.schema.json           JSON Schema 2020-12 de cada tipo
```

Os looks salvos pela pessoa ficam na pasta de dados do sistema (`~/Library/Application Support/Glowly/looks/` no macOS), no mesmo formato.

### 13.2 Look (exemplo ilustrativo)

```yaml
codename: umbrella
version: 1
status: core                       # core | beta
category: street
summary: Dia nublado, saturação baixa, vermelhos preservados, curva suave, bruma nas altas luzes.
look:
  tone: { key: mid, black_point: 0.05, contrast: 0.45, highlight_rolloff: very_soft }
  balance: { shadows: { hue: 330, strength: 0.04 }, highlights: { hue: 70, strength: 0.03 } }
  color:
    saturation: 0.7
    bands: { red: { sat: 1.25 }, orange: { sat: 1.15 }, green: { sat: 0.6 }, blue: { sat: 0.7 } }
  light: { intents: [overcast_soft, highlight_haze], quality: soft }
  texture: { grain: { amount: 0.3, size: 0.5 } }
provenance: estimated              # estimated | recipe | measured (vira measured na calibração)
fit:
  good_for: { scene_type: [street_day, coastal_town], light: { sources: [overcast] } }
  bad_for: { light: { quality: [hard] } }
  requires: {}
transferable: full                 # full | partial | low
```

Nenhum look tem campo de artista, fonte que nomeie um artista ou alias com nome de pessoa. O catálogo completo, com codinome, descrição e cenas, está em [looks.md](looks.md).

### 13.3 Regras de contribuição

- Look novo = um YAML em `data/looks/`, com codinome que descreva o look (nunca o nome de uma pessoa), descrição técnica e procedência.
- `glowly data validate` confere schema, codinomes únicos, faixas numéricas, frases proibidas no texto de prompt e uma lista de nomes próprios proibidos.
- `glowly data docs` gera o `looks.md` e a tabela do README.
- Mudança em `rules/`, `vocabulary.yaml` ou `prompts/` sobe a versão dos dados e exige rodar a avaliação.

### 13.4 Um processo para criar e calibrar looks

1. Quem mantém o catálogo roda `glowly look analyze <fotos>` sobre imagens que pode ver localmente.
2. O comando gera o `LookSpec` medido (seção 7.2); só os números vão para o YAML, nunca as imagens nem a origem delas.
3. O look entra como `beta`, roda no conjunto de avaliação e passa por aprovação visual; só então vira `core` com `provenance: measured`.

---

## 14. Componentes de visão e licenças

| Função | Componente | Licença do código | Licença dos pesos | Uso |
| --- | --- | --- | --- | --- |
| Landmarks (478) e expressão (52 blendshapes) | MediaPipe Face Landmarker | Apache-2.0 | Apache-2.0 | padrão |
| Segmentação (cabelo, pele do rosto, pele do corpo, roupa) | MediaPipe multiclass selfie segmenter (256 × 256, 16.371.837 bytes, do repositório `litert-community` no Hugging Face, SHA-256 fixado, refinada com o original como guia) | Apache-2.0 | Apache-2.0 | padrão |
| Gravação de HEIC | `sips` do macOS (ImageIO), a partir de um JPEG intermediário de qualidade 100 | sistema | — | padrão no macOS; JPEG nos outros |
| Alinhamento | OpenCV ECC (`opencv-contrib-python`, a variante que o MediaPipe exige) | Apache-2.0 (rodas com FFmpeg em LGPL) | — | padrão |
| Estrutura | SSIM de gradiente (OpenCV ou scikit-image) | Apache-2.0 / BSD-3 | — | padrão |
| Transferência | grade bilateral própria em numpy, a partir do artigo de Bilateral Guided Upsampling (Chen et al., 2016; referência google/bgu, Apache-2.0, arquivada) | nossa | — | padrão |
| Identidade facial | OpenCV Zoo SFace | Apache-2.0 | a confirmar | só no modo generativo, instalação opcional |
| HEIC (leitura) | pi-heif | BSD-3, com libheif e libde265 em LGPLv3 nas rodas | — | padrão; o pillow-heif fica de fora porque as rodas dele saem em GPLv2 (x265) |

- **O modo fiel não precisa de modelo de identidade:** o pixel do rosto vem do original; landmarks e estrutura bastam para decidir se o rosto da saída serve para ensinar a luz.
- **Fora:** InsightFace (pesos só para pesquisa não comercial), dlib 68 landmarks (sem uso comercial), DINOv3 (licença própria), o removedor de fundo do IC-Light (não comercial).

---

## 15. Avaliação e laboratório

- **Conjunto de avaliação:** 40 fotos (retrato fechado, meio corpo, corpo inteiro, grupo, perfil; praia, rua de dia, rua à noite, interior com janela, interior com luz mista, estúdio), só fotos próprias com consentimento das pessoas ou com licença CC0. Fotos com pessoas identificáveis ficam fora do repositório; o repositório guarda só as métricas.
- **`glowly lab`** roda os experimentos e grava uma tabela por experimento; cada um termina num ADR:

| # | Pergunta |
| --- | --- |
| E9 (primeiro, trava a fase) | A rota do plano serve? Modelo usado, foto como imagem a editar, proporção e tamanho, repasse do prompt sem reescrita, deslocamento, tempo e cota por tarefa |
| E2 | Onde vai a preservação (começo, fim, os dois) e texto corrido × JSON |
| E3 | Vocabulário de grade: descritivo × numérico × nomes genéricos de filme |
| E4 | Imagens de estilo ajudam ou vazam conteúdo |
| E5 | Resolução de entrada: 1024 × 2048 × 3072 px |
| E7 | Moderado + ampliação local × forte direto |
| E8 | Deslocamento e mudança de proporção da saída |
| E1, E6, E10 | Só se um provedor opcional for ligado: modelo (Pro × 2.1), tamanho de saída, nível de thinking |

- **`glowly eval`** roda os looks sobre o conjunto: taxa de aprovação por look e por cena, tarefas médias, ΔE do look, tempo e consumo de cota.
- **Regressão:** troca de rota, regra, limiar, vocabulário ou prompt só entra se a taxa de aprovação não cair.
- **Aprovação visual:** look só sai de `beta` com o antes e depois aprovado por uma pessoa.

---

## 16. Privacidade e segurança

- Saem da máquina, para o `agy`, só a cópia de envio (reduzida, sem metadados, nome fixo numa pasta temporária) e até 3 imagens de estilo (também reduzidas e sem metadados). Caminho, nome de arquivo, EXIF e GPS ficam locais.
- Referências de terceiros: enviar ao modelo é escolha da pessoa (`send_references`); a descrição da tool diz isso.
- O Glowly nunca lê a credencial do `agy`; a dos provedores opcionais vai para o Keychain.
- Sem telemetria; logs só locais.
- Texto dentro da foto não vira instrução (seção 6); texto de look não sobrepõe a preservação (seção 8.2 e validador).

---

## 17. Experiência

- **No assistente:** "deixa essa foto com cara de fim de tarde no Mediterrâneo" → `edit_photo` com `auto` → progresso por etapa → antes e depois e o caminho do arquivo. "Deixa igual a estas três fotos" → `analyze_references` mostra a ficha do look → `edit_photo` com `references`. "Salva esse look como 'Lisboa'" → `save_look`.
- **Na CLI:** `glowly edit foto.heic --look umbrella`, `glowly edit foto.heic --ref a.jpg --ref b.jpg`, `glowly look analyze ./refs`, `glowly batch ./viagem --look auto`, `glowly looks`, `glowly lab`, `glowly eval`.
- **App Mac (fase 6, antes do empacotamento e da validação com o modelo):** SwiftUI, arrastar e soltar a foto e as referências, comparador antes e depois, grade de looks com prévia local pelo motor paramétrico, ficha do look, histórico. Usa o mesmo núcleo pela CLI.

---

## 18. Estrutura do repositório (alvo da 1.0)

```text
glowly/
├── AGENTS.md · CLAUDE.md · README.md · CHANGELOG.md · NOTICE
├── LICENSE (Apache-2.0, código) · LICENSE-DATA (CC BY 4.0, data/)
├── pyproject.toml · uv.lock
├── src/glowly/
│   ├── server.py · cli.py
│   ├── setup/               detecção e registro nos clientes MCP
│   ├── providers/           base.py, antigravity_cli.py, gemini_api.py, vertex.py
│   ├── pipeline/            ingest, scene, plan, compose, generate, align, qc, retry, transfer, output, job
│   ├── look/                lookspec, references, aggregate, vocabulary, render (motor paramétrico), sheet
│   ├── vision/              faces, segmentation, scopes, metrics, bilateral_grid, lut, cdl
│   └── data/                carregamento e validação dos YAML
├── data/                    seção 13 (CC BY 4.0)
├── tests/ · lab/ · eval/
├── docs/                    brief, constituição, roadmap, backlog, looks, ADRs, pesquisas
├── spdd/                    análises, canvases e revisões
└── apps/mac/                app de Mac (fase 6)
```

---

## 19. Licença e reuso

| Projeto | Licença (conferida em 2026-12-01) | O que reaproveitar | O que evitar |
| --- | --- | --- | --- |
| ZeroLu/awesome-nanobanana-pro | Arquivo LICENSE MIT; o README mostra um selo CC BY 4.0 (ambíguo) | Só padrões: identidade declarada antes da cena, vocabulário fotográfico. Nenhum texto copiado | Os prompts são de geração, não de edição "só luz" |
| jinwyp/node-banana | Fork de shrimbly/node-banana **sem arquivo de licença próprio**; o original é MIT | Nada direto (editor de fluxos em Next.js com chave de API); se algo for usado, vem do original, com aviso | Depender do fork |
| zhongweili/nanobanana-mcp-server | MIT | Forma das tools e dos modos de autenticação dos provedores opcionais | Depender dele |
| lllyasviel/IC-Light | Apache-2.0 (o removedor de fundo é não comercial) | Nada | Motor de relight (resultado artificial) |
| google/bgu | Apache-2.0, arquivado | Referência do algoritmo da transferência | Depender do Halide |
| MediaPipe, OpenCV, SDK MCP Python, MCPB | Apache-2.0 / MIT | Dependências | — |

Licença do Glowly: código em **Apache-2.0** e dados em **CC BY 4.0** ([ADR 0005](adr/0005-python-apache-and-cc-by.md)).

---

## 20. Roadmap

Em [roadmap.md](roadmap.md). Resumo: F1 fundação, F2 laboratório (com o E9 primeiro), F3 motor de cor e checagem, F4 looks e referências, F5 servidor e conexão, F6 app de Mac, F7 empacotamento, F8 validação com o modelo e 1.0. Desde 2026-12-02, as fases 3 a 7 não geram imagem no Nano Banana, e a F8 é a validação pelo próprio usuário, que marca cada resultado como bom ou ruim.

---

## 21. Riscos e lacunas

| Risco | Mitigação |
| --- | --- |
| A ferramenta de imagem do `agy` não edita a foto de entrada (só usa como referência) ou desloca demais | O E9 mede antes de qualquer outra fase; a transferência fiel tolera deriva regional; se a rota não servir, o produto segue com o modo `parametric` e o ADR 0003 volta para você |
| O modelo do `agy` é o Nano Banana 2, não o Pro, e não há escolha de modelo | Com a transferência fiel, o detalhe vem do original; o E9 mede se o look chega |
| O agente do `agy` reescreve o prompt | A tarefa pede repasse literal; o E9 mede; a checagem pega o que escapar |
| Interpretação do FAQ do Antigravity sobre "proxy de modelo" | Uma tarefa por foto, nunca interface genérica; a confirmação no fórum veio de usuário, não do Google |
| Cota do plano sem número oficial | Teto local, contagem por janela e fallback paramétrico |
| O Google muda a rota ou o modelo | Laboratório e avaliação como regressão; ADR a cada troca |
| O modo fiel não carrega o SynthID (os pixels são do original) | Metadado IPTC de edição com IA, saída crua com SynthID ao lado, explicação no README |
| Referências de terceiros enviadas ao modelo | Escolha explícita (`send_references`), descrita na tool |
| Bloqueios falsos (fotos com crianças) | Mensagem clara, sem insistir |
| Parâmetros do catálogo são estimativas | Calibração pela análise de referências e aprovação visual antes de `core` |
| Patentes sobre algoritmos de transferência; licenças a confirmar (SFace, pillow-heif) | Conferir na F1, antes de virar dependência |

---

## 22. Decisões

| # | Decisão | Escolha | Origem | Porta |
| --- | --- | --- | --- | --- |
| 1 | Rota de geração | Sempre a cota do plano, pelo Antigravity CLI oficial ([ADR 0003](adr/0003-use-the-plan-quota-through-the-antigravity-cli.md)) | usuário, 2026-12-01 | decidida |
| 2 | Nomes de artistas | Nenhum no repositório; looks com codinomes ([ADR 0004](adr/0004-name-looks-by-codename-never-by-artist.md)) | usuário, 2026-12-01 | decidida |
| 3 | Nome | Glowly (`byescaleira/glowly`, pacote `glowly`) | usuário, 2026-12-01 | decidida |
| 4 | Idioma | README em inglês; constituição, brief, ADRs e SPDD em pt-BR | usuário, 2026-12-01 | decidida |
| 5 | Modo padrão | `faithful`, com `parametric` como fallback ([ADR 0002](adr/0002-transfer-light-and-color-onto-the-original.md)) | proposta | veto |
| 6 | Provedores por chave própria | Existem para quem não tem plano, desligados e nunca automáticos | proposta | veto |
| 7 | Linguagem e licenças | Python 3.12 + `uv`; Apache-2.0 no código e CC BY 4.0 nos dados ([ADR 0005](adr/0005-python-apache-and-cc-by.md)) | proposta | veto |
| 8 | Imagens de estilo enviadas ao modelo | Sim, até 3, se o E4 mostrar ganho; desligável | proposta | veto |
| 9 | Identidade facial no modo fiel | Sem modelo de reconhecimento; landmarks e estrutura | proposta | reversível |
| 10 | Saída | Formato do original, metadado de IA, saída crua e `.cube`/`.cdl` ao lado | proposta | veto |
| 11 | App Mac | Fase 6, cliente da CLI, antes do empacotamento e da validação com o modelo | usuário, 2026-12-02 | decidida |
