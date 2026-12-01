# Fundação do Glowly: pacote, looks como dados, validação e CLI

## Requirements

Quem mantém o Glowly precisa de um catálogo de looks que seja dado aberto, validado por máquina e impossível de contaminar com nome de artista, e de um pacote Python que as próximas fases importem. Hoje os 32 looks existem só como tabela no `docs/looks.md`, nada valida um look e não há pacote. Esta mudança cria o pacote `glowly`, o modelo tipado do look, os 32 looks em `data/looks/`, o JSON Schema público, a validação, a guarda de nomes, a geração do `docs/looks.md`, a CLI desta fase, o `scripts/verify.sh` e o guia do conjunto de avaliação. Ficam de fora: servidor MCP, provedores, processamento de imagem, vocabulário de prompt, regras de preservação, limiares da checagem e publicação.

Definição de pronto:

- **Given** o repositório com `uv` instalado e Python 3.12 disponível **When** se roda `uv run glowly --version` **Then** a saída é `glowly 0.1.0` e o código de saída é 0.
- **Given** os 32 arquivos de `data/looks/` **When** se carrega o catálogo **Then** há 32 looks: 12 com `status: core` (`riviera`, `poolside`, `alpine`, `ember`, `neon`, `umbrella`, `prism`, `asphalt`, `petal`, `linen`, `honey`, `tungsten`) e 20 com `status: beta`, dos quais `poolside-faded` tem `variant_of: poolside` e `fjord` tem `variant_of: ember`.
- **Given** o catálogo sem erros **When** se roda `uv run glowly data validate` **Then** a saída termina em `32 looks valid, data 0.1.0` e o código de saída é 0.
- **Given** um look com `contrast: 1.4` **When** se roda `glowly data validate` **Then** a saída cita o arquivo, o campo `look.tone.contrast`, a faixa `0..1` e o código de saída é 1.
- **Given** dois arquivos com o mesmo `codename` **When** se valida **Then** a mensagem diz `duplicate codename 'neon'` com os dois caminhos, código 1.
- **Given** um arquivo `data/looks/Neon Night.yaml` com `codename: neon` **When** se valida **Then** a mensagem diz `file name 'Neon Night.yaml' must be 'neon.yaml'` e a correção cita o padrão `^[a-z][a-z0-9-]{2,23}$`, código 1; **Given** um `codename` `Neon_Night` **Then** a mensagem diz `'Neon_Night' must match ^[a-z][a-z0-9-]{2,23}$`, código 1.
- **Given** um look com um campo `inspired_by` **When** se valida **Then** a mensagem diz `unknown field 'inspired_by'`, código 1.
- **Given** `variant_of: missing-look` **When** se valida **Then** a mensagem diz `variant_of points to unknown look 'missing-look'`, código 1.
- **Given** um `prompt_style` com "change the hair color" **When** se valida **Then** a mensagem cita a frase proibida e o campo, código 1.
- **Given** um texto em qualquer campo com um nome que está na lista de hashes **When** se valida **Then** a mensagem diz `possible artist name in look.summary (words 3-4)` sem repetir o nome, código 1, com a posição contada nas palavras como a guarda as separa (apóstrofo e hífen separam palavras; quebras de linha contam).
- **Given** um `codename` que é um nome da lista **When** se valida **Then** nenhuma mensagem, nem a do nome de arquivo nem a de `variant_of`, mostra o codinome, código 1.
- **Given** um arquivo de look com mais de 64 KiB **When** se valida **Then** a mensagem diz `file is larger than 64 KiB` sem ler o YAML, código 1.
- **Given** um `summary` ou `prompt_style` com um caractere de controle (por exemplo ESC) **When** se valida **Then** o campo é recusado, código 1, e nada do texto chega ao terminal.
- **Given** uma pasta de dados sem `data/guards/names.sha256` **When** se roda `glowly data validate` **Then** a saída de erro avisa `name guard skipped: data/guards/names.sha256 is missing` e a validação segue.
- **Given** o repositório limpo **When** se roda `uv run glowly guard scan` **Then** a saída diz `0 hits in <N> tracked text files` e o código é 0; **Given** um arquivo rastreado com um nome da lista, inteiro numa linha ou quebrado entre duas linhas **Then** a saída lista arquivo, linha e coluna da primeira palavra, sem o nome, e o código é 1; **Given** `glowly guard scan missing.md` com um caminho que não existe a partir da pasta atual **Then** a saída diz `missing.md does not exist`, código 2.
- **Given** uma lista em claro fora do repositório **When** se roda `glowly guard hash <lista> --out data/guards/names.sha256` **Then** o arquivo tem um hash SHA-256 por linha, em ordem, sem duplicatas; **Given** a lista dentro do repositório (a pasta acima de `data/` ou a raiz do git da pasta atual, mesmo com `--data-dir` apontando para fora) **Then** o comando recusa com `the plain list must live outside the repository`, código 2.
- **Given** os looks **When** se roda `glowly data docs` duas vezes **Then** o `docs/looks.md` sai idêntico byte a byte; **Given** um look alterado sem regenerar **When** se roda `glowly data docs --check` **Then** a saída diz `docs/looks.md is out of date`, código 1.
- **Given** o modelo **When** se roda `glowly data schema --check` **Then** o `data/schema/look.schema.json` confere com o modelo, código 0; desatualizado, código 1.
- **Given** o catálogo **When** se roda `glowly looks --status core` **Then** a tabela mostra 12 linhas com codinome, categoria, estado, transferência e resumo; `glowly looks --scene beach` mostra só looks com `beach` em `fit.good_for.scene_type`.
- **Given** o catálogo **When** se roda `glowly look umbrella` **Then** a saída mostra o resumo, o `LookSpec`, o `fit` e a procedência; **Given** `glowly look nope` **Then** a saída diz `unknown look 'nope'` com até 3 codinomes parecidos e o código é 1.
- **Given** o repositório **When** se roda `scripts/verify.sh --quick` e depois `scripts/verify.sh --full` **Then** os dois terminam com código 0, com zero avisos do ruff e do pyright.
- **Given** quem vai montar o conjunto de avaliação **When** lê `docs/eval-set.md` **Then** encontra as 40 fotos por tipo e cena, o consentimento exigido, a pasta `~/Pictures/Glowly Eval/` e o formato do arquivo de rótulos.

## Entities

```mermaid
classDiagram
  class Catalog {
    str data_version
    list~Look~ looks
    list~Path~ files
    by_codename(str) Look
    file_for(str) Path
  }
  class ForbiddenPhrases {
    list~str~ phrases
  }
  class Look {
    str codename
    int version
    int order
    LookStatus status
    Category category
    str summary
    str prompt_style
    str variant_of
    LookSpec look
    Provenance provenance
    Fit fit
    Transferable transferable
  }
  class LookSpec {
    Tone tone
    Balance balance
    Color color
    Light light
    Texture texture
    Confidence confidence
  }
  class Tone {
    Key key
    float black_point
    float white_point
    float contrast
    float midtone_slope
    Rolloff highlight_rolloff
  }
  class Balance {
    HueShift shadows
    HueShift midtones
    HueShift highlights
  }
  class HueShift {
    float hue
    float strength
  }
  class Color {
    float saturation
    dict~Band,BandAdjust~ bands
    list~PaletteSwatch~ palette
    SkinAdjust skin
  }
  class Light {
    list~LightIntent~ intents
    LightQuality quality
  }
  class Texture {
    Grain grain
    float halation
    float vignette
    bool monochrome
  }
  class Fit {
    SceneSet good_for
    SceneSet bad_for
    SceneSet requires
  }
  class SceneSet {
    list~SceneType~ scene_type
    list~Setting~ setting
    list~TimeOfDay~ time_of_day
    list~LightQuality~ light_quality
    list~LightSource~ light_sources
    list~Framing~ framing
  }
  class ValidationIssue {
    Path path
    str field
    str message
    str hint
  }
  class GuardHit {
    Path path
    int line
    int column
    int words
  }
  Catalog "1" --> "*" Look
  Look --> LookSpec
  Look --> Fit
  LookSpec --> Tone
  LookSpec --> Balance
  LookSpec --> Color
  LookSpec --> Light
  LookSpec --> Texture
  Balance --> HueShift
  Fit --> SceneSet
```

- **Look e LookSpec** implementam o formato das seções 4 e 13.2 do brief. Diferenças: `prompt_style` (texto opcional em inglês, somado ao prompt gerado nas fases seguintes), `order` (posição no catálogo), `variant_of` (opcional) e `palette` e `skin` opcionais (vazios até a calibração da F4). Nenhum campo de artista existe ou é aceito.
- **SceneSet** usa os enums de cena da seção 6 do brief; um campo vazio quer dizer "qualquer valor".
- **ValidationIssue** é o que todo erro de dado devolve: arquivo, campo em notação de pontos, mensagem e correção sugerida.
- **GuardHit** aponta onde há um possível nome de artista sem guardar o nome.
- **Catalog** é tudo o que as fases seguintes leem: a versão dos dados e os looks em ordem, com o arquivo de origem de cada look (`files`, `file_for`) para as mensagens.
- **ForbiddenPhrases** é o modelo do `data/rules/forbidden-phrases.yaml`, com `extra="forbid"`, como os looks.

## Approach

1. **Estratégia da solução:** um pacote Python em `src/glowly`, gerenciado por `uv`, com o modelo tipado em pydantic como fonte única da verdade. O catálogo é carregado de YAML com `safe_load`, validado pelo modelo e por regras de catálogo (codinome, unicidade, variantes, frases proibidas, guarda de nomes), e devolve todos os problemas de uma vez. O JSON Schema público e o `docs/looks.md` são gerados do modelo e dos dados, e cada um tem um `--check` que falha quando ficou para trás. A CLI é Typer com Rich e expõe só o que esta fase entrega.
2. **Decisões:**
   - Modelo em pydantic, esquema gerado — um lugar só para mudar; JSON Schema escrito à mão descartado. ADR: [`docs/adr/0006-pydantic-models-as-the-source-of-truth.md`](../../docs/adr/0006-pydantic-models-as-the-source-of-truth.md).
   - Guarda de nomes por hashes SHA-256 de 1 a 3 palavras normalizadas (NFKD sem acentos, minúsculas, só letras e dígitos), comparados com todos os trechos de 1 a 3 palavras de cada texto; a lista em claro fica no workspace privado, e o comando `guard hash` recusa uma lista dentro do repositório — por decisão do usuário em 2026-12-01; lista só local descartada. ADR: [`docs/adr/0007-guard-artist-names-with-hashes.md`](../../docs/adr/0007-guard-artist-names-with-hashes.md).
   - Typer com Rich na CLI, ruff, pyright estrito e pytest, `uv_build` com layout `src/`, PyYAML — dependências registradas no ADR 0006. `annotated-types` (MIT, já trazida pelo pydantic) é declarada porque o código a importa para ler as faixas; no desenvolvimento, `types-pyyaml` dá os tipos do PyYAML ao pyright estrito e `pyright[nodejs]` traz o Node num wheel em vez de baixá-lo na hora.
   - O executável é `glowly.cli:run`, uma função que embrulha o app Typer para cumprir "nenhum stack trace sem `--debug`".
   - Textos dos looks em inglês: `summary` e `prompt_style` são lidos pelas tools MCP e pelo modelo, para gente do mundo todo; o `docs/looks.md` gerado passa a ser em inglês. Brief, constituição, ADRs e SPDD continuam em pt-BR. ADR: não precisa (consequência do idioma do README, decidido pelo usuário em 2026-12-01).
   - Um arquivo por variante, com `variant_of`, sem herança de campos; variante de variante é recusada.
   - Intenções de luz num enum fechado de 18 valores: `warm_low_key`, `cool_ambient`, `lift_shadows`, `deepen_shadows`, `soft_highlight_rolloff`, `highlight_haze`, `backlight_rim`, `hard_sun`, `overcast_soft`, `window_soft`, `golden_hour_warmth`, `blue_hour_cool`, `neon_practicals`, `tungsten_practicals`, `flash_on_camera`, `high_key`, `low_key`, `vignette_falloff`.
   - Categorias: `travel`, `street`, `portrait`, `fashion`, `lifestyle`, `film`, `trend`.
   - Matiz em graus no espaço Oklab (vermelho ≈ 29°, laranja ≈ 60°, amarelo ≈ 110°, verde ≈ 142°, ciano ≈ 195°, azul ≈ 264°, magenta ≈ 328°), como no brief.
   - Números iniciais pelas descrições do catálogo, com esta tradução: pretos levantados 0,05 a 0,08, levemente levantados 0,03 a 0,04, desbotados 0,09 a 0,12, firmes 0,01 a 0,02, esmagados 0,0; contraste baixo 0,40 a 0,50, médio 0,55 a 0,65, médio-alto 0,66 a 0,74, alto 0,75 a 0,95; "quente" é altas luzes com matiz 55 a 75 e força 0,06 a 0,12; sombras ciano ou teal, matiz 190 a 215 e força 0,06 a 0,10; magenta 320 a 340; saturação baixa 0,6 a 0,8, natural 1,0, alta 1,2 a 1,4, preto e branco 0 com `monochrome: true`; grão nenhum 0, fino ou mínimo 0,1 a 0,2 (tamanho 0,2 a 0,3), médio 0,3 a 0,4 (0,4), grosso 0,6 a 0,8 (0,7); vinheta leve 0,1, forte 0,35; halation só em `tungsten` (0,35). Confiança 0,4 em todos os campos dos looks `estimated`; nos dois `recipe`, 0,7 em tom e balanço e 0,4 no resto.
   - Pasta de dados: `--data-dir`, depois a variável `GLOWLY_DATA_DIR`, depois o primeiro diretório acima do atual que tenha `data/VERSION`. O empacotamento dos dados no wheel é da F6.
   - Fotos do conjunto de avaliação em `~/Pictures/Glowly Eval/`, nunca no repositório.
   - Referências: JSON Schema 2020-12 (o que o pydantic 2 gera), Keep a Changelog e SemVer, documentação do `uv` para `uv_build`.
3. **Tratamento de erros:** o carregamento nunca para no primeiro erro: junta todos os `ValidationIssue`, ordenados por arquivo e campo, e a CLI os mostra numa tabela e sai com 1. YAML ilegível, no look ou nas frases proibidas, vira um problema do arquivo, com a linha. Arquivo de look acima de 64 KiB é recusado antes do parse. O valor recebido só entra na mensagem nos erros de faixa e de padrão, cortado em 80 caracteres. Texto com caractere de controle é recusado no modelo, e todo texto de dados passa pelo `escape` do Rich antes de ir ao terminal. Sem o arquivo de hashes, `data validate` avisa e segue (para pastas de teste); `guard scan` exige o arquivo. A janela da guarda atravessa quebras de linha, e a posição relatada é a da primeira palavra. Quando a guarda acusa o próprio codinome, as outras mensagens do mesmo look trocam o codinome por `<flagged codename>`. Uso errado da CLI (argumento faltando, codinome desconhecido, caminho inexistente) sai com 2 ou 1 conforme o caso, com a correção na mensagem. Nenhum stack trace chega ao terminal sem `--debug`.
4. **Riscos:** permissões largas no `.claude/settings.json` (`uv run *` aprova qualquer comando) fechariam a tríade letal num repositório que recebe YAML e PRs de terceiros → só prefixos fechados (`uv sync`, `uv run pytest`, `uv run ruff`, `uv run pyright`, `uv run glowly`, `scripts/verify.sh`), e o resto pergunta; o pyright estrito com pydantic e Typer pode exigir ajustes de tipos → tipos explícitos em toda função, sem `type: ignore` sem motivo escrito no ADR; números estimados podem parecer precisos demais → `provenance: estimated` e confiança 0,4 deixam claro; a guarda só pega nomes da lista → a revisão de PR confere a regra 4.

## Structure

- **Criados:**
  - `pyproject.toml`, `uv.lock`, `.python-version` (3.12)
  - `src/glowly/__init__.py` (versão), `src/glowly/__main__.py`, `src/glowly/cli.py`, `src/glowly/paths.py`
  - `src/glowly/models/enums.py`, `src/glowly/models/look.py`
  - `src/glowly/catalog/issues.py`, `loader.py`, `rules.py`, `validate.py`, `schema.py`, `docs.py`
  - `src/glowly/guard/names.py`
  - `data/VERSION`, `data/looks/<codename>.yaml` (32), `data/schema/look.schema.json`, `data/rules/forbidden-phrases.yaml`, `data/guards/names.sha256`
  - `docs/templates/looks-intro.md`, `docs/eval-set.md`
  - `docs/adr/0006-pydantic-models-as-the-source-of-truth.md`, `docs/adr/0007-guard-artist-names-with-hashes.md`
  - `scripts/verify.sh`
  - `tests/` (unidade por módulo, testes do catálogo real e da CLI), com `tests/factories.py` (o look válido de base e o ajuste de campo por caminho em pontos)
  - `docs/evidence/GLW-001/qa.md` e `spdd/review/GLW-001-202612012036-[Review]-foundation-package-looks-data-cli.md`
- **Alterados:** `docs/looks.md` (gerado), `docs/adr/README.md`, `docs/roadmap.md`, `docs/backlog.md`, `CHANGELOG.md`, `AGENTS.md` (comandos), `README.md` (seção para quem contribui), `.claude/settings.json` (permitir só os prefixos fechados do Approach), `spdd/README.md`.
- **Dependências:** `models` não depende de ninguém; `catalog` depende de `models` e `guard`; `cli` depende de todos; `guard` só da biblioteca padrão.

## Operations

1. **Projeto e ferramentas:** criar `pyproject.toml` com nome `glowly`, versão `0.1.0`, `requires-python >=3.12`, licença Apache-2.0, script `glowly = glowly.cli:run`, backend `uv_build`, dependências pydantic, annotated-types, PyYAML, Typer e Rich, e no grupo de desenvolvimento ruff, `pyright[nodejs]`, pytest e `types-pyyaml`; configurar ruff (linha de 100, regras E, F, I, UP, B, SIM, RUF, PL), pyright em modo estrito sobre `src` e `tests`, pytest em `tests`; `.python-version` com 3.12; `src/glowly/__init__.py` expõe `__version__ = "0.1.0"`; `__main__.py` chama `run()`. Verificação: `uv sync && uv run python -c "import glowly; print(glowly.__version__)"`.
2. **Enums:** `models/enums.py` com `LookStatus`, `Category`, `Provenance`, `Transferable`, `Key`, `Rolloff`, `Band` (8), `LightIntent` (18), `LightQuality`, `LightSource`, `SceneType`, `Setting`, `TimeOfDay`, `Framing`, todos `StrEnum` com os valores do Approach e da seção 6 do brief. Depende de: 1. Verificação: `uv run pytest tests/models/test_enums.py`.
3. **Modelo do look:** `models/look.py` com `HueShift`, `Tone`, `Balance`, `BandAdjust`, `PaletteSwatch`, `SkinAdjust`, `Color`, `Light`, `Grain`, `Texture`, `Confidence`, `LookSpec`, `SceneSet`, `Fit` e `Look`, todos com `extra="forbid"`, `frozen=True` e as faixas das Business Rules como restrições de campo; `Look.codename` com o padrão `^[a-z][a-z0-9-]{2,23}$`; `summary` de 10 a 200 caracteres; `prompt_style` até 400; os dois sem caracteres de controle (U+0000 a U+001F e U+007F). Depende de: 2. Cobre: faixa inválida, campo desconhecido, codinome fora do formato, caractere de controle.
4. **Problemas de validação:** `catalog/issues.py` com `ValidationIssue(path, field, message, hint)` e a conversão dos erros do pydantic em problemas com o caminho em pontos (`look.tone.contrast`) e a faixa esperada, lida de `Ge`, `Le`, `Gt` e `Lt`; o valor recebido só nos erros de faixa e de padrão, cortado em 80 caracteres. Depende de: 3. Verificação: `uv run pytest tests/catalog/test_issues.py`.
5. [P] **Guarda de nomes:** `guard/names.py` com `normalize(text) -> list[str]` (NFKD, sem marcas, minúsculas, separa em palavras de letras e dígitos), `term_hash(words) -> str` (SHA-256 das palavras unidas por um espaço), `load_hashes(path) -> frozenset[str]`, `scan_text(text, hashes) -> list[GuardHit]` (todos os trechos de 1 a 3 palavras seguidas, atravessando quebras de linha, com linha, coluna e tamanho a partir da primeira palavra, sem guardar o texto), `repository_root(start) -> Path | None` (`git rev-parse --show-toplevel`), `scan_repository(root, hashes) -> list[GuardHit]` (arquivos de `git ls-files`, só texto, sem `LICENSE` e `LICENSE-DATA`, sem `data/guards/`) e `build_hashes(plain_list, repo_root) -> list[str]` (recusa lista dentro do repositório, uma entrada por linha, ordena e tira duplicatas). Depende de: 1. Cobre: hit com linha e coluna, lista dentro do repositório recusada.
6. **Carregamento:** `catalog/loader.py` com `load_catalog(data_dir) -> tuple[Catalog | None, list[ValidationIssue]]`: lê `data/VERSION` (SemVer), lê cada `data/looks/*.yaml` com `safe_load` (recusando antes arquivo acima de 64 KiB), valida com o modelo, junta os problemas sem parar e ordena os looks por `order`, guardando o arquivo de cada um; `paths.py` com `resolve_data_dir(option) -> Path` na ordem do Approach. Depende de: 3, 4. Verificação: `uv run pytest tests/catalog/test_loader.py`.
7. **Regras do catálogo:** `catalog/rules.py` com `load_forbidden_phrases(data_dir) -> tuple[list[list[str]], list[ValidationIssue]]` (modelo `ForbiddenPhrases`, YAML inválido vira problema com a linha) e `catalog/validate.py` com `validate_catalog(catalog, phrases, hashes) -> list[ValidationIssue]`: nome do arquivo igual ao codinome, com o padrão na correção; codinomes e `order` únicos; `variant_of` aponta para um look existente que não é variante; frases de `data/rules/forbidden-phrases.yaml` (comparação sem acento e sem maiúsculas) ausentes de `summary` e `prompt_style`; guarda de nomes em todo campo de texto, com a posição contada pelos tokens da guarda; codinome acusado pela guarda omitido nas outras mensagens do look. Depende de: 5, 6. Cobre: codinome repetido, variante inexistente, frase proibida, nome de artista, codinome que é um nome.
8. [P] **Esquema público:** `catalog/schema.py` com `look_schema() -> dict` (do modelo, com `$schema` 2020-12, `$id` e título), `write_schema(path)` e `schema_is_current(path) -> bool` (comparação do JSON canônico, com chaves ordenadas e 2 espaços). Depende de: 3. Cobre: `glowly data schema --check`.
9. [P] **Catálogo em Markdown:** `catalog/docs.py` com `render_looks_md(catalog, intro) -> str`: o texto de `docs/templates/looks-intro.md`, a tabela do núcleo (codinome, look, combina com, falha em, transferência, procedência) e a de beta (codinome, look, cenas, transferência, variante de), em ordem de `order`, com final de linha `\n` e uma linha em branco no fim; `docs_are_current(path, catalog, intro) -> bool`. Depende de: 6. Cobre: duas gerações idênticas, `--check` desatualizado.
10. **CLI:** `cli.py` com o app Typer `glowly` e as opções globais `--version`, `--data-dir` e `--debug`; comandos `looks` (`--status`, `--category`, `--scene`), `look <codename>` (com até 3 sugestões por semelhança quando não existe), grupo `data` com `validate`, `docs [--check]` e `schema [--check]`, grupo `guard` com `hash <plain-list> --out <path>` (recusa a lista dentro da pasta acima de `data/` ou da raiz do git da pasta atual) e `scan [paths…]` (caminhos a partir da pasta atual; inexistente sai com 2); `data validate` avisa quando falta o arquivo de hashes; todo texto de dados passa pelo `escape` do Rich; saída em tabelas Rich, textos em inglês, ajuda por `help=` (sem docstrings), códigos de saída 0 (ok), 1 (problemas nos dados ou desatualizado) e 2 (uso errado). Depende de: 5, 6, 7, 8, 9. Verificação: `uv run glowly --help`.
11. **Dados do catálogo:** `data/VERSION` com `0.1.0`; os 32 `data/looks/<codename>.yaml` com `order` de 1 a 32 (de 1 a 12 o núcleo e de 13 a 30 os beta, na ordem do `docs/looks.md` de 2026-12-01; 31 `poolside-faded` e 32 `fjord`), `summary` e `prompt_style` em inglês tirados das descrições, `LookSpec` pela tradução do Approach (sem `palette` nem `skin`, que ficam para a F4), `fit` com as cenas e as falhas da tabela atual, `transferable` e `provenance`; `data/rules/forbidden-phrases.yaml` com frases que pedem mudar rosto, expressão, corpo, cabelo, roupa, objetos ou enquadramento, ou ignorar instruções; `data/guards/names.sha256` gerado com `glowly guard hash` a partir da lista em claro do workspace privado. Depende de: 10. Verificação: `uv run glowly data validate`.
12. **Esquema e catálogo gerados:** rodar `glowly data schema` e `glowly data docs`, criar `docs/templates/looks-intro.md` em inglês com a explicação de codinome, transferência e procedência. Depende de: 11. Verificação: `uv run glowly data schema --check && uv run glowly data docs --check`.
13. [P] **Guia do conjunto de avaliação:** `docs/eval-set.md` em pt-BR: as 40 fotos por enquadramento (retrato fechado, meio corpo, corpo inteiro, grupo, perfil) e cena (praia, rua de dia, rua à noite, interior com janela, interior com luz mista, estúdio), consentimento por escrito de cada pessoa ou licença CC0, a pasta `~/Pictures/Glowly Eval/`, um `labels.yaml` por foto com os enums de cena do brief, e a regra de nunca pôr foto no repositório. Depende de: 2. Cobre: guia do conjunto de avaliação.
14. **Script de verificação:** `scripts/verify.sh` em bash com `set -euo pipefail`: `--quick` roda `ruff format --check`, `ruff check`, `pyright`, `pytest -q` e `glowly data validate`; `--full` roda o `--quick` e mais `glowly data schema --check`, `glowly data docs --check`, `glowly guard scan` e `uv build`; sem argumento, mostra o uso e sai com 2. Depende de: 12. Verificação: `scripts/verify.sh --full`.
15. **Testes:** um arquivo por módulo em `tests/`, com dados temporários (`tmp_path`) para cada caso de erro da definição de pronto, mais os testes do catálogo real (32 looks, 12 `core`, 20 `beta`, as duas variantes, esquema e docs em dia, `guard scan` sem hits) e da CLI pelo `CliRunner` do Typer, sem rede. Depende de: 10, 12. Verificação: `uv run pytest`.
16. **Documentos do projeto:** ADRs 0006 e 0007 com a linha no índice; `CHANGELOG.md` (`Unreleased`: pacote, modelo, catálogo em dados, validação, guarda, CLI, verificação, guia); `AGENTS.md` com a tabela de comandos; `README.md` com uma seção "Contributing" que mostra `uv sync` e `scripts/verify.sh --quick`; `docs/roadmap.md` com a F1 em andamento e o `GLW-001`; `docs/backlog.md` sem os itens resolvidos na análise; `.claude/settings.json` permitindo só `uv sync`, `uv sync --frozen`, `uv run pytest *`, `uv run ruff *`, `uv run pyright *`, `uv run glowly *` e `scripts/verify.sh *`, sem `uv run *` nem `uv sync *`; `spdd/README.md` com o canvas. Depende de: 14. Verificação: `scripts/verify.sh --full`.

## Norms

- **Constituição, regras 1, 4, 7, 9, 10 e 11:** código, nomes, mensagens da CLI e textos dos looks em inglês; nenhum nome de artista em nenhum arquivo, nem em teste nem em mensagem de commit; looks, frases proibidas e hashes em `data/`, nada disso fixo no código; zero comentários e zero docstrings no código; zero avisos do `ruff check`, do `ruff format --check` e do `pyright` estrito; teste para toda função pública; `scripts/verify.sh --quick` antes de cada commit e `--full` antes do merge; versões em SemVer.
- **Tipos:** toda função com tipos de entrada e saída; nenhum `Any` explícito nem `type: ignore` sem motivo no ADR 0006.
- **Dados:** YAML só por `yaml.safe_load`, depois do limite de 64 KiB; todo modelo com `extra="forbid"`; enums como `StrEnum`; nenhum `Any` explícito também nos testes (os dicionários de teste são `dict[str, object]`, ajustados por caminho em pontos).
- **Saída:** todo texto vindo de dados ou de caminho passa por `rich.markup.escape`.
- **Erros:** o carregamento e a validação devolvem a lista completa de `ValidationIssue`; a CLI imprime em tabela e sai com o código certo; stack trace só com `--debug`.
- **Determinismo:** esquema com chaves ordenadas e indentação de 2 espaços; `looks.md` em ordem de `order`; hashes ordenados; final de linha `\n`.
- **Git:** o trabalho vai numa `feature/foundation` saída da `development`; cada commit traz `Canvas: spdd/prompt/GLW-001-202612011956-[Feat]-foundation-package-looks-data-cli.md`; a análise e este canvas entram no primeiro commit de código; o PR da fase vai para a `development`.

## Safeguards

- **Funcional:** exatamente 32 looks (12 `core`, 20 `beta`); `glowly guard scan` com 0 hits no repositório inteiro antes de qualquer commit; nenhum look com campo fora do esquema; o `docs/looks.md` e o `data/schema/look.schema.json` nunca editados à mão.
- **Desempenho:** `glowly data validate` em menos de 2 s e `glowly guard scan` em menos de 5 s no repositório desta fase, num Mac com Apple Silicon.
- **Segurança e privacidade:** nenhuma permissão `Bash(uv run *)`, `Bash(uv sync *)` ou outra que aprove comando arbitrário no `.claude/settings.json`; nenhum caractere de controle de dados chega ao terminal; nenhum YAML acima de 64 KiB é lido; nenhuma chamada de rede no código desta fase; a lista de nomes em claro nunca é escrita, lida a partir de, nem copiada para dentro do repositório; nenhum nome aparece em saída da guarda, teste, log ou commit; nenhuma foto de pessoa no repositório; YAML sem `load` inseguro.
- **Integração e compatibilidade:** o `data/schema/look.schema.json` é contrato público a partir de `0.1.0`; mudança nele sobe `data/VERSION`. Nenhuma **QUEBRA**: não há código nem dado anterior; o `docs/looks.md` muda de forma e de idioma (inglês), sem tirar nenhum look.
- **Fora do escopo:** servidor MCP, provedores, chamadas ao Antigravity CLI ou a qualquer API, processamento de imagem, MediaPipe, OpenCV, numpy, `vocabulary.yaml`, `preservation.yaml`, `relight-compat.yaml`, `selection.yaml`, `qc.yaml`, modelos de prompt, imagens de estilo, publicação no PyPI ou no registro de MCP, GitHub Actions, app de Mac, mudanças no brief e na constituição.
