# Glowly

Guia para qualquer agente de código (Claude Code, Codex, Cursor e afins) e para quem chega ao repositório. É a fonte compartilhada das regras, dos comandos e da estrutura; o `CLAUDE.md` importa este arquivo e acrescenta só o que é do Claude Code.

Servidor MCP e CLI em Python que regrada fotos (luz, cor e grade) com o Nano Banana pela cota do plano Google AI da pessoa, sem mudar rosto, expressão, corpo, cabelo, roupa ou composição. O desenho completo está em [docs/brief.md](docs/brief.md). Desde a F1 (`GLW-001`), o repositório tem o pacote `glowly` com o modelo dos looks, os 32 looks como dados, a validação, a guarda de nomes e a CLI; a F2 (`GLW-002`) trouxe o laboratório do modelo, e a F3 (`GLW-003`) o motor de cor, as checagens e o `glowly edit`. O servidor MCP vem na F5.

## Regras

- **Constituição:** [docs/constitution.md](docs/constitution.md) traz as regras inegociáveis e vence qualquer outro texto do repositório, inclusive os canvases.
- **Idioma:** responda em pt-BR; código, chaves, nomes de arquivo e commits em inglês; README em inglês.
- **Nenhum nome de artista:** nunca escreva nome de fotógrafo ou artista em nada do repositório, nem em link. Looks têm codinomes ([ADR 0004](docs/adr/0004-name-looks-by-codename-never-by-artist.md)).
- **Cota do plano:** geração só pelo Antigravity CLI oficial sem modificação, ou por provedor opcional ligado pela pessoa. Nunca leia nem reaproveite credencial de outro programa ([ADR 0003](docs/adr/0003-use-the-plan-quota-through-the-antigravity-cli.md)).
- **Fotos de pessoas:** o conjunto de avaliação fica fora do repositório; só as métricas entram.
- **Aprovação humana:** push e merge na `main`, push direto na `development` (o PR da fase é a exceção), tag, release e publicação no PyPI ou no registro de MCP só com o ok explícito do usuário, pedido a cada vez.
- **CI:** nenhum GitHub Actions; a verificação roda por `scripts/verify.sh` e a revisão por agente, por comando.

## Fluxo de trabalho (SPDD)

O repositório segue o SPDD (Structured-Prompt-Driven Development, do [open-spdd](https://github.com/gszhangwei/open-spdd)): o prompt estruturado de cada mudança, o **REASONS Canvas**, é versionado junto do código, aprovado antes de gerar e mantido em sincronia depois. **Quando a realidade diverge, corrija o canvas primeiro e depois o código.**

1. **Índice** em [spdd/README.md](spdd/README.md): o código do projeto (`GLW`), a próxima sequência e uma linha por mudança.
2. **Análise** em `spdd/analysis/<ID>-<AAAAMMDDHHmm>-[Analysis]-<descricao>.md`: o quê e o porquê, sem código, terminando nas decisões genuínas e em "sigo para o canvas?".
3. **REASONS Canvas** em `spdd/prompt/<ID>-<AAAAMMDDHHmm>-[<Tipo>]-<escopo>-<descricao>.md`. **Nenhum código antes do ok do usuário no canvas.**
4. **Geração** operação por operação, na ordem do canvas; todo commit da mudança traz `Canvas: spdd/prompt/<arquivo>.md` no corpo.
5. **Correção e sincronia:** requisito mudou, o canvas muda antes do código (`spdd-prompt-update`); refatoração, o canvas muda depois (`spdd-sync`).
6. **Revisão e fechamento:** uma rodada de revisão sobre o diff da fase e um PR completo para a `development`.
7. **Decisões** duradouras viram ADR em [docs/adr/](docs/adr/README.md), citado em Approach.

## Comandos

| Comando | Para quê |
| --- | --- |
| `uv sync` | Instala o pacote e as ferramentas de desenvolvimento |
| `scripts/verify.sh --quick` | Antes de cada commit: formatação, lint, tipos, testes e dados |
| `scripts/verify.sh --full` | Antes do merge da fase: o `--quick` mais esquema, `looks.md`, guarda de nomes no repositório inteiro e build |
| `uv run glowly looks [--status --category --scene]` | Lista os looks |
| `uv run glowly look <codinome>` | Mostra um look |
| `uv run glowly data validate` | Valida os looks, as frases proibidas e os nomes |
| `uv run glowly data docs` / `data schema` | Regenera `docs/looks.md` e os esquemas em `data/schema/` (com `--check`, só confere) |
| `uv run glowly guard scan` | Procura nomes da lista nos arquivos rastreados, sem mostrar o nome |
| `uv run glowly guard hash <lista> --out data/guards/names.sha256` | Gera os hashes a partir da lista em claro, que fica no workspace privado, nunca no repositório |
| `uv run glowly edit <foto> --look <codinome> [--mode --intensity --from-model --output-dir]` | Regrada uma foto: `parametric` sem cota; `faithful` e `lut` a partir de uma saída do modelo já guardada (`--from-model`); grava no formato e no perfil do original, com relatório, `.cube`, `.cdl` e antes e depois em `~/Pictures/Glowly/AAAA-MM-DD/` (`GLOWLY_OUTPUT_DIR`) |
| `uv run glowly lab preflight` | Confere o `agy`, o conjunto de avaliação, os modelos de rosto e de segmentação e a cota de hoje, sem gastar cota |
| `uv run glowly lab setup` | Baixa os modelos de rosto e de segmentação uma vez, conferidos por SHA-256, com uma confirmação |
| `uv run glowly lab canary` | Prova, com uma foto sem pessoa e uma instrução plantada, que o `agy` não vaza dado; roda antes de qualquer foto de pessoa e a cada versão nova do `agy` |
| `uv run glowly lab list` / `lab run <exp> [--dry-run --photos --yes]` | Lista e roda os experimentos ([docs/lab.md](docs/lab.md)); `run` gasta cota do plano e pergunta antes |
| `uv run glowly lab compare <original> <editada>` | Mede uma edição contra o original |

## Estrutura

| Onde | O quê |
| --- | --- |
| `docs/brief.md` | O desenho da 1.0: pipeline, `LookSpec`, análise de referências, checagem, tools, rota de geração |
| `docs/looks.md` | O catálogo de looks com codinomes |
| `docs/constitution.md`, `docs/roadmap.md`, `docs/backlog.md` | Regras, fases e pendências |
| `docs/adr/` | Decisões |
| `docs/research/` | Pesquisas que sustentam o brief |
| `spdd/` | Análises, canvases e revisões |
| `src/glowly/` | Pacote: `models/` (look, regras, rótulos e enums), `catalog/` (carregamento, regras, esquemas, `looks.md`), `guard/` (nomes), `prompts/` (camadas do prompt), `providers/` (o `agy`), `vision/` (imagem de trabalho, ICC, Oklab, cor, scopes, alinhamento, métricas, rostos, segmentação, grade bilateral, LUT, CDL), `look/` (motor paramétrico e textura), `pipeline/` (checagens, tentativas, transferência, orquestração, saída), `lab/` (conjunto, cota, experimentos, execução, resultados), `cli.py` |
| `data/` | Dados abertos (CC BY 4.0): `looks/`, `prompts/`, `schema/`, `rules/`, `guards/`, `VERSION` |
| `tests/` | Testes por módulo, do catálogo real e da CLI |
| `docs/eval-set.md` | Como montar o conjunto de avaliação, fora do repositório |
| `lab/` | Definições dos experimentos e resultados só com métricas; as rodadas ficam fora do repositório ([docs/lab.md](docs/lab.md)) |
| `typings/` | Stubs mínimos de bibliotecas sem tipos (MediaPipe, pi-heif) para o pyright estrito |
