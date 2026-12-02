# Changelog

Todas as mudanças relevantes do Glowly. O formato segue o [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e o projeto usa [SemVer](https://semver.org/lang/pt-BR/).

## [Unreleased]

### Added

- Brief técnico da 1.0, constituição, roadmap e backlog.
- Catálogo de looks com codinomes, sem nomes de artistas.
- ADRs 0001 a 0005: registro de decisões, transferência fiel, cota do plano pelo Antigravity CLI, codinomes, stack e licenças.
- Pesquisas sobre as rotas da assinatura Google e sobre como o Nano Banana edita fotos.
- README, licenças (Apache-2.0 no código, CC BY 4.0 nos dados) e NOTICE.
- Pacote `glowly` (Python 3.12+, `uv`), hoje na 0.3.0, com o modelo tipado do look em pydantic e o JSON Schema público gerado dele em `data/schema/look.schema.json` ([ADR 0006](docs/adr/0006-pydantic-models-as-the-source-of-truth.md)).
- Os 32 looks como dados abertos em `data/looks/` (12 `core`, 20 `beta`, com as variantes `poolside-faded` e `fjord`), `data/VERSION` 0.1.0 e as frases proibidas em `data/rules/`.
- Guarda de nomes de artistas por hashes em `data/guards/names.sha256` ([ADR 0007](docs/adr/0007-guard-artist-names-with-hashes.md)).
- CLI `glowly`: `looks`, `look`, `data validate`, `data docs`, `data schema`, `guard hash` e `guard scan`.
- A validação recusa arquivo de dados acima de 64 KiB e caractere de controle nos textos dos looks, corta os valores nas mensagens e avisa quando falta o arquivo de hashes; a guarda de nomes atravessa quebras de linha.
- `scripts/verify.sh --quick` e `--full`, e o guia do conjunto de avaliação em `docs/eval-set.md`.
- Laboratório do modelo (`glowly lab preflight`, `setup`, `list`, `run` e `compare`): cópia de envio sem metadados, tarefa isolada do Antigravity CLI, alinhamento ECC, ΔE2000, SSIM de gradiente, landmarks e expressão do rosto, livro de cota local e resultados só com métricas em `lab/results/` ([ADR 0008](docs/adr/0008-run-the-model-lab-isolated-with-pre-registered-criteria.md), [guia](docs/lab.md)).
- Os sete experimentos da F2 definidos com critérios registrados antes de rodar, em `lab/experiments/`.
- O provedor do `agy` lê o relato em fluxo, aceita só uma lista de ferramentas, encerra o `agy` na primeira ferramenta estranha e passa só um ambiente mínimo; `glowly lab canary` prova com uma foto sem pessoa que um texto plantado não tira dado da máquina.
- O prompt de edição como dado (`data/prompts/`, `data/rules/preservation.yaml`) com três esquemas públicos novos em `data/schema/`; `data/VERSION` 0.2.0.
- O provedor do `agy` aceita só o subagente embutido `image-generator` e mensagens a ele, copia só a imagem que a tarefa relata na pasta da conversa do `agy`, apaga as conversas da tarefa e as pastas que elas deixam, e para na cota esgotada também quando ela só aparece na resposta do agente.
- Primeira rodada real do E9 em `lab/results/`, registrada como inconclusiva pela cota de imagens ([ADR 0009](docs/adr/0009-record-the-e9-run-as-inconclusive-by-image-quota.md)).
- Motor de cor da F3 (`GLW-003`): leitura no perfil do próprio original para Display P3 linear, Oklab, scopes da foto, motor paramétrico com textura, grade bilateral, LUT 3D de 33³ e ASC CDL, e a gravação de `.cube` e `.cdl`.
- Checagem em duas escalas ([ADR 0010](docs/adr/0010-check-the-model-output-at-the-transfer-scale.md)): a saída do modelo na escala da grade (contraste e estrutura, diferença de matiz contra a grade global) e o resultado contra o original no detalhe (correlação local e manchas), com correção de pele e de altas luzes.
- Segmentação de cabelo, pele e roupa pelo MediaPipe selfie multiclass, instalada pelo `glowly lab setup` junto com o modelo de rosto.
- Novas tentativas com a camada L8 e fallback para `lut` e `parametric`, sobre um gerador trocável; o `agy` real só liga na F5.
- `glowly edit`: `parametric` sem cota, `faithful` e `lut` a partir de uma saída do modelo guardada (`--from-model`); a saída sai no formato, no perfil e com os metadados do original, a HEIC pelo `sips` no macOS, com o XMP do Glowly, o EXIF `Software`, o IPTC de edição com IA nos modos com IA, o relatório e o antes e depois ([ADR 0011](docs/adr/0011-write-the-output-like-the-original-and-mark-ai-edits.md)).
- Regras do motor, limiares e tentativas como dados em `data/rules/engine.yaml`, `qc.yaml` e `retry.yaml`, com esquemas públicos; frases de correção em `edit.en.yaml`; pacote e `data/VERSION` em 0.3.0.

### Changed

- `docs/looks.md` passa a ser gerado pelos dados e escrito em inglês.
- Roadmap reorganizado: as fases 3 a 7 (motor de cor, looks, servidor, app de Mac e empacotamento) são construídas sem gerar imagem no Nano Banana, e a F8 é a validação pelo próprio usuário, com nota de like ou unlike em cada resultado, antes da `v1.0.0`.
- Backlog e roadmap registram as novidades do Claude de 2026-11-24: tasks, elicitation e skills publicadas pelo servidor na F5, e o artifact instalado como app como alternativa à F7.
