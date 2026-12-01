# SPDD Analysis: Fundação do Glowly (pacote, looks como dados, validação e CLI)

## Original Requirement

Pedido do usuário em 2026-12-01: "Sim, faz a F1".

A F1 do [roadmap](../../docs/roadmap.md): "Fundação: pacote Python, esquemas JSON, `data/looks/` com os codinomes, `glowly data validate` e `docs`, esqueleto da CLI, `scripts/verify.sh`, guia do conjunto de avaliação". Entram também os itens do [backlog](../../docs/backlog.md) marcados "antes ou durante a F1".

Critérios de aceite (derivados do roadmap, do [brief](../../docs/brief.md), seções 4 e 13, e da [constituição](../../docs/constitution.md)):

1. Numa máquina com Python 3.12 ou mais novo e `uv`, o pacote instala e o comando `glowly` responde com a versão.
2. `data/looks/` tem um arquivo por look do [catálogo](../../docs/looks.md): os 12 do núcleo, os 18 em beta e as 2 variantes, cada um com codinome, descrição, `LookSpec`, `fit`, procedência e grau de transferência.
3. Cada look valida contra um JSON Schema publicado em `data/schema/`.
4. `glowly data validate` passa no repositório e falha, com mensagem que diz arquivo, campo e correção, em: esquema inválido, codinome repetido ou fora do formato, número fora da faixa, variante que aponta para look inexistente, texto de prompt que nega a preservação e nome de artista.
5. `glowly data docs` gera o `docs/looks.md` a partir dos arquivos, sempre igual para a mesma entrada; com `--check`, falha se o arquivo estiver desatualizado.
6. `glowly looks` lista os looks com filtros, e `glowly look <codinome>` mostra um look.
7. `scripts/verify.sh --quick` e `--full` existem e passam, com zero avisos do lint e do verificador de tipos.
8. Existe um guia para montar o conjunto de avaliação, com consentimento e fora do repositório.
9. `CHANGELOG.md` (`Unreleased`), a versão do pacote e `data/VERSION` estão em dia.

## Domain Concept Identification

### Existing Concepts

- **`LookSpec`** ([brief](../../docs/brief.md), seção 4): o bloco que descreve um look em números (tom, balanço por faixa, cor por banda, luz, textura, confiança). Hoje só existe como exemplo em YAML no brief.
- **Look do catálogo** ([brief](../../docs/brief.md), seção 13.2; [looks.md](../../docs/looks.md)): codinome, versão, estado `core` ou `beta`, categoria, resumo, `LookSpec`, procedência, `fit` e grau de transferência. Hoje são 30 looks e 2 variantes descritos em prosa e tabela.
- **Enums de cena** ([brief](../../docs/brief.md), seção 6): `scene_type`, `setting`, `time_of_day`, `light.quality`, `light.sources`, `framing`. O `fit` de cada look usa esses valores.
- **Regras da constituição que esta mudança toca:** 4 (nenhum nome de artista, conferido pelo `glowly data validate`), 7 (gosto é dado, validado por JSON Schema), 9 (zero comentários, zero avisos, teste para toda lógica nova, licenças conferidas), 10 (`scripts/verify.sh`), 11 (SemVer no pacote e em `data/VERSION`).
- **ADRs:** [0004](../../docs/adr/0004-name-looks-by-codename-never-by-artist.md) (codinomes; o validador recusa nomes) e [0005](../../docs/adr/0005-python-apache-and-cc-by.md) (Python com `uv`, licenças).
- **Código:** nenhum. O repositório só tem documentação (commit `0fc54de`).

### New Concepts Required

- **Pacote `glowly`:** o núcleo que o servidor MCP, a CLI e o app de Mac vão usar. Nesta fase só traz o modelo dos dados, o carregamento, a validação, a geração da documentação e a CLI.
- **Modelo tipado do look:** a fonte única da verdade para o `LookSpec` e para o documento do look. Dele saem a validação e o JSON Schema publicado.
- **JSON Schema público** (`data/schema/look.schema.json`): o contrato para quem quiser ler ou criar looks fora do Glowly.
- **Vocabulário fechado de intenções de luz:** a lista de valores aceitos em `light.intents`. As fases 2 e 4 vão traduzi-los em termos de prompt e filtrá-los pela compatibilidade física.
- **Variante:** um look que deriva de outro (`poolside-faded` de `poolside`, `fjord` de `ember`), com a referência validada.
- **Guarda de nomes:** a checagem que impede nome de artista no repositório sem que a própria lista de nomes vire um texto público.
- **Validador de dados:** as regras do critério 4, com mensagens acionáveis.
- **Gerador do catálogo:** o `docs/looks.md` passa a ser gerado, não escrito à mão.
- **Script de verificação:** a escada da constituição (`--quick` antes de cada commit, `--full` antes do merge).
- **Guia do conjunto de avaliação:** como juntar 40 fotos com consentimento, onde guardar fora do repositório e como rotular as cenas.

### Key Business Rules

- **Codinome:** minúsculas, letras, dígitos e hífen, começando por letra, de 3 a 24 caracteres; único no catálogo; nunca o nome de uma pessoa.
- **Catálogo inicial:** 32 arquivos: 12 `core`, 18 `beta` e 2 variantes (`poolside-faded`, `fjord`), com os mesmos codinomes do `docs/looks.md` de 2026-12-01.
- **Faixas do `LookSpec`:** matiz de 0 a 360; força, contraste, grão, vinheta, halation e confiança de 0 a 1; `black_point` de 0 a 0,25; `white_point` de 0,75 a 1; `midtone_slope` de 0,5 a 2; saturação global e de cada banda de 0 a 2.
- **Enums fechados:** estado (`core`, `beta`), procedência (`estimated`, `recipe`, `measured`), transferência (`full`, `partial`, `low`), `key` (`low`, `mid`, `high`), `highlight_rolloff` (`hard`, `soft`, `very_soft`), as 8 bandas de cor e os enums de cena do brief.
- **Campos extras são recusados:** nenhum campo fora do esquema, o que impede, por exemplo, um campo de "inspirado em".
- **Números iniciais:** estimativas tiradas das descrições do catálogo, com `provenance: estimated`, exceto `honey` e `tungsten`, com `provenance: recipe` (receitas de simulação de filme com valores). A calibração é da fase 4.
- **Versões:** pacote `0.1.0` e `data/VERSION` `0.1.0`.

## Strategic Approach

### Solution Direction

A fase cria o núcleo mínimo que todas as outras vão importar: um pacote Python em `src/glowly`, instalado e rodado por `uv`, com o modelo tipado do look como fonte única da verdade. Desse modelo saem a validação dos YAML e o JSON Schema publicado, conferido por teste para nunca ficar fora de sincronia. Os 32 looks viram arquivos em `data/looks/`, e o `docs/looks.md` passa a ser gerado deles. A CLI expõe só o que esta fase entrega (versão, looks, validação, geração de documentação e de esquema), com saída limpa e legível. A guarda de nomes e o `scripts/verify.sh` fecham a fase com as regras da constituição verificáveis por comando.

### Experience Map

Não se aplica: a mudança não tem interface de usuário; a CLI desta fase é ferramenta de quem mantém o catálogo.

### Key Design Decisions

| Decisão | Escolha | Trade-off | Porta |
| --- | --- | --- | --- |
| Fonte da verdade dos dados | Modelo tipado em pydantic; o JSON Schema em `data/schema/` é gerado dele e conferido por teste | Um só lugar para mudar e tipos no código; o esquema público depende do gerador do pydantic (2020-12) | veto |
| Guarda de nomes de artistas | Hashes SHA-256 de nomes normalizados (sem acento, minúsculas, 1 a 3 palavras) em `data/guards/`, conferidos em todo arquivo de texto do repositório; a lista em claro fica só no workspace privado | A checagem vale para qualquer pessoa que contribuir, sem nenhum nome em texto; quem testar nomes um a um contra os hashes descobre quais estão na lista | pergunta |
| CLI | Typer com Rich: comandos tipados, ajuda gerada e tabelas legíveis no terminal | Duas dependências a mais, ambas MIT, em troca de uma CLI limpa | veto |
| Ferramentas de qualidade | ruff (lint e formatação), pyright estrito, pytest | Padrão do ecossistema; o pyright estrito pede tipos em tudo | veto |
| Backend de build | `uv_build`, layout `src/` | Sem configuração extra; amarrado ao `uv` | reversível |
| Leitura de YAML | PyYAML, só `safe_load` | Biblioteca padrão, sem execução de código | reversível |
| Variantes | Um arquivo por variante, com `variant_of` apontando para o look de origem | Cada variante tem `LookSpec` próprio; não há herança de campos | reversível |
| Intenções de luz | Enum fechado no esquema, com os valores que o catálogo usa hoje | Validação forte; incluir uma intenção nova exige mudar o esquema e a versão dos dados | veto |
| `docs/looks.md` | Gerado por `glowly data docs`, com o mesmo conteúdo de hoje em tabelas; o texto de abertura vem de um modelo | O arquivo passa a não ser editado à mão | veto |
| Números iniciais dos looks | Estimativas tiradas das descrições, com `provenance: estimated` (ou `recipe` em `honey` e `tungsten`) | Os números entram antes de serem medidos; a fase 4 calibra | veto |
| Fotos do conjunto de avaliação | Fora do repositório, em `~/Pictures/Glowly Eval/`, com um arquivo de rótulos por foto; o repositório guarda só o guia | Nenhuma foto de pessoa no git; quem roda a avaliação precisa do conjunto local | veto |
| Verificação | `scripts/verify.sh --quick` (formatação, lint, tipos, testes rápidos, dados) e `--full` (tudo, mais build do pacote, documentação e esquema em dia, guarda de nomes no repositório inteiro) | Um comando para cada degrau da escada | reversível |
| Versões | Pacote `0.1.0`, `data/VERSION` `0.1.0` | Pré-1.0 sem promessa de compatibilidade, como o SemVer prevê | reversível |

### Alternatives Considered

- **JSON Schema escrito à mão como fonte da verdade, validado com `jsonschema`:** o esquema e os tipos do código ficariam em dois lugares e iriam divergir.
- **argparse da biblioteca padrão:** sem dependências, mas a ajuda, as tabelas e as mensagens ficariam mais pobres, contra a preferência por uma ferramenta limpa e bonita.
- **Lista de nomes em claro no repositório:** contraria o ADR 0004.
- **Lista de nomes só na máquina do mantenedor:** nenhum nome nem hash público, mas a checagem não roda para quem contribuir; é a alternativa da pergunta 1.
- **Já incluir o servidor MCP com `list_looks`:** daria uma prévia no Claude, mas é escopo da F5 e abriria a fase.

## Risk & Gap Analysis

| Critério de aceite | Coberto pela direção? | Lacuna ou risco |
| --- | --- | --- |
| 1. Instala e responde a versão | sim | O Python padrão desta máquina é 3.9; o `uv` usa o 3.12 instalado |
| 2. 32 looks em arquivos | sim | Os números são estimativas; a fase 4 calibra |
| 3. JSON Schema publicado | sim | — |
| 4. Validação com mensagens acionáveis | sim | A guarda de nomes só pega nomes que estão na lista |
| 5. `looks.md` gerado e conferido | sim | O texto de abertura muda de lugar (vai para um modelo) |
| 6. `glowly looks` e `glowly look` | sim | — |
| 7. `verify.sh` com zero avisos | sim | — |
| 8. Guia do conjunto de avaliação | sim | O conjunto em si depende de fotos que só você pode juntar |
| 9. CHANGELOG e versões | sim | — |

- **Riscos:**
  - Nome no PyPI: `glowly` está livre hoje, mas pode ser ocupado até a F6 → reservar exige publicar um pacote com a sua conta, e isso é com você.
  - A lista de nomes da guarda nasce da pesquisa privada; nome que não estiver nela passa → o revisor de PR confere a regra 4 da constituição em toda mudança em `data/` e `docs/`.
  - O SDK oficial de MCP em Python (2.3.0, de 2026-10-02) fala a revisão 2026-07-28 do protocolo e tem saída estruturada, mas não implementa a extensão de tarefas longas → não afeta a F1; a F5 decide entre notificações de progresso e uma tool de consulta de job, num ADR.
  - Branch: na proposta de branch você manteve a `main`; o `git-guard` recusa commit direto na `main` quando o repositório tem `development` → o primeiro commit de código precisa de uma `feature/*` saída da `development` (parada do canvas).
- **Lacunas resolvidas nesta análise (itens do backlog):** a licença dos pesos do SFace é Apache-2.0 (arquivo LICENSE na pasta do modelo, no repositório opencv_zoo); o pillow-heif é BSD-3-Clause; o MediaPipe 1.2.3 tem rodas `py3-none` para macOS arm64, Linux e Windows; o SDK Python cobre o que a F1 a F4 precisam. A conferência de patentes da transferência continua no backlog, antes da 1.0.
- **Quebra:** nenhuma. O `docs/looks.md` muda de forma (gerado), sem mudar o conteúdo publicado.
