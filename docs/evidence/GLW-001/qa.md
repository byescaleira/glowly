# QA do GLW-001 (Fundação)

Roteiro da definição de pronto do [canvas](../../../spdd/prompt/GLW-001-202612011956-[Feat]-foundation-package-looks-data-cli.md), executado em 2026-12-01 e repetido depois das correções da revisão, num Mac com Apple Silicon, Python 3.12.13 e uv 0.12.3, na branch `feature/foundation`. Os casos de erro rodaram sobre uma cópia temporária de `data/` com o erro plantado; os caminhos temporários aparecem como `<tmp>`. O caso de nome de artista usou um nome fictício e um hash de teste, nunca a lista real.

| # | Roteiro | Resultado | Evidência |
| --- | --- | --- | --- |
| 1 | `glowly --version` | passou | `glowly 0.1.0`, código 0; `tests/test_cli.py::test_version` |
| 2 | Catálogo com 12 `core`, 20 `beta` e as variantes | passou | `glowly looks --status core` → `12 looks`; `--status beta` → `20 looks`; `tests/test_catalog_data.py` confere os codinomes do núcleo, as variantes `poolside-faded` → `poolside` e `fjord` → `ember` e a ordem de 1 a 32 |
| 3 | `glowly data validate` no catálogo real | passou | `32 looks valid, data 0.1.0`, código 0 |
| 4 | Contraste 1,4 | passou | `<tmp>/case/data/looks/umbrella.yaml │ look.tone.contrast │ value 1.4 is out of range 0..1 │ use a value in 0..1`, código 1 |
| 5 | Codinome repetido | passou | `duplicate codename 'neon' in …/neon.yaml, …/x.yaml` (teste `test_validate_reports_duplicates_and_file_names`), código 1 |
| 6a | Arquivo `Neon Night.yaml` | passou | `file name 'Neon Night.yaml' must be 'neon.yaml'`, correção `rename the file to the codename; codenames match ^[a-z][a-z0-9-]{2,23}$`, código 1 |
| 6b | Codinome `Neon_Night` | falhou, corrigido, passou | Primeira execução mostrou `must match ^{2,23}$` (o Rich leu `[a-z]` como marcação). Corrigido no commit `a6e2a2c`, que escapa todo texto de dados; agora `'Neon_Night' must match ^[a-z][a-z0-9-]{2,23}$`, código 1; teste de regressão `test_validate_prints_the_codename_pattern_verbatim` falha sem a correção e passa com ela |
| 7 | Campo `inspired_by` | passou | `unknown field 'inspired_by'`, código 1 |
| 8 | `variant_of: missing-look` | passou | `variant_of points to unknown look 'missing-look'`, código 1 |
| 9 | `prompt_style` com "change the hair color" | passou | `forbidden phrase 'change the hair'`, código 1 |
| 10 | Nome da lista no resumo | passou | `possible artist name in look.summary (words 2-3)`, sem o nome na saída, código 1; com hífen e apóstrofo (`Sun-kissed, artist's light like <nome>.`), `(words 7-8)`, contado como a guarda separa as palavras |
| 10a | Codinome que é um nome da lista | passou | `fjord` renomeado para um nome de teste, com `variant_of` apontando para ele: `file name 'fjord.yaml' must be '<flagged codename>.yaml'` e `'<flagged codename>' is itself a variant`, nenhuma linha da saída com o nome, código 1 |
| 10b | Arquivo de look acima de 64 KiB | passou | `file is larger than 64 KiB`, código 1; o teste `test_large_file_is_refused_before_parsing` usa YAML inválido e prova que ele não é lido |
| 10c | ESC no `summary` | passou | `text has a control character`, código 1; zero bytes ESC na saída |
| 10d | Sem `data/guards/names.sha256` | passou | `warning name guard skipped: data/guards/names.sha256 is missing` e `32 looks valid, data 0.1.0`, código 0 |
| 11 | `glowly guard scan` no repositório | passou | `0 hits in 105 tracked text files`, código 0; o caso com nome num arquivo rastreado está em `tests/test_cli.py::test_guard_scan` (código 1, saída sem o nome); um nome quebrado entre duas linhas sai como linha 2, coluna 6, 2 palavras, código 1; `guard scan missing.md` dá `missing.md does not exist`, código 2 |
| 12 | `glowly guard hash` com a lista dentro do repositório | passou | `error the plain list must live outside the repository`, código 2; também com `--data-dir` fora do repositório e a lista dentro da raiz do git da pasta atual, sem criar o arquivo de saída; a geração real (93 hashes) usou a lista em claro de fora do repositório |
| 13 | `looks.md` idêntico em duas gerações e `--check` desatualizado | passou | segunda geração igual byte a byte (`cmp`); com um resumo alterado, `docs/looks.md is out of date; run glowly data docs`, código 1 |
| 14 | `glowly data schema --check` | passou | `data/schema/look.schema.json is up to date`, código 0; desatualizado sai com 1 (`test_docs_and_schema_checks`) |
| 15 | `glowly looks --status core` e `--scene beach` | passou | `12 looks`; `--scene beach` → `7 looks`, todos com `beach` em `fit.good_for.scene_type` |
| 16 | `glowly look umbrella` e codinome desconhecido | passou | painel com o resumo, `LookSpec`, `fit` e procedência; `glowly look nope` → `unknown look 'nope'; did you mean neon, petal, linen?`, código 1 |
| 17 | `scripts/verify.sh --quick` e `--full` | passou | os dois terminam em `verify … passed`; ruff e pyright estrito sem avisos; 97 testes; sem argumento, mostra o uso e sai com 2 |
| 18 | Guia do conjunto de avaliação | passou | [docs/eval-set.md](../../eval-set.md): 40 fotos por enquadramento e cena, consentimento por escrito, `~/Pictures/Glowly Eval/`, formato do `labels.yaml` |

## Safeguards medidos

| Safeguard | Resultado |
| --- | --- |
| Desempenho: `glowly data validate` abaixo de 2 s | 0,94 s |
| Desempenho: `glowly guard scan` abaixo de 5 s | 0,93 s |
| Números dos looks dentro da tabela de tradução | 0 looks fora da tabela, conferidos por script (ponto preto, contraste, saturação, grão, vinheta, halation, confiança, `skin` e `palette`) |
| Permissões do projeto | `.claude/settings.json` sem `uv run *`, `uv sync *` nem `uv build *`; só os prefixos fechados do canvas |
| Nenhuma chamada de rede no código | só `subprocess` do `git ls-files`; nenhuma biblioteca de rede importada |
| Lista em claro nunca dentro do repositório | ficou fora; uma cópia acidental em `/tmp` durante a geração foi apagada na hora |

## Não executável aqui

- `bin/audit` do workspace: a auditoria é de Swift (comentários, componentes SwiftUI) e não se aplica a este projeto Python. O equivalente é o `scripts/verify.sh --full`.
- Capturas de tela: a fase não tem interface gráfica.
