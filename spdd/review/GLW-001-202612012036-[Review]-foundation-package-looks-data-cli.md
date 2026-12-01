# Revisão do GLW-001: Fundação

Revisão do diff `0fc54de..8ce2c54` (`development..feature/foundation`, 87 arquivos) contra o [canvas](../prompt/GLW-001-202612011956-[Feat]-foundation-package-looks-data-cli.md), em 2026-12-01, numa rodada: revisor de canvas (`spec-reviewer`), de código (`code-reviewer`) e de segurança (`security-reviewer`), em paralelo.

## Veredito

| Dimensão | Veredito | Bloqueadores | Deveria | Detalhes |
| --- | --- | --- | --- | --- |
| Canvas | **Needs Rework** | 3 críticos | 6 importantes | 2 informativos |
| Código | Aprovado com ressalvas | 0 | 3 | 4 |
| Segurança | Reprovado | 1 | 1 | 3 |

Os críticos do canvas são sincronia e um acréscimo pequeno nos dados; o bloqueador de segurança é uma permissão larga demais que este próprio diff acrescentou.

## Checagem por seção do canvas

| Seção | Estado | Achados |
| --- | --- | --- |
| Requirements | desvio leve | a mensagem do nome de arquivo não cita o padrão do codinome |
| Entities | desvio | `Catalog.files`, `Catalog.file_for` e o modelo `ForbiddenPhrases` não estão no diagrama |
| Approach | ok | — |
| Structure | desvio leve | `docs/evidence/GLW-001/qa.md` e `tests/factories.py` não estão listados |
| Operations | desvio | executável `glowly.cli:run` (canvas diz `app`); `validate_catalog(catalog, phrases, hashes)` (canvas diz `data_dir`) |
| Norms | desvio | `Any` explícito em `catalog/schema.py` e nos testes; `annotated_types` importado sem estar declarado; `types-pyyaml` e `pyright[nodejs]` fora do canvas |
| Safeguards | desvio | `.claude/settings.json` com `Bash(uv run *)` (segurança) |

## Achados

| Severidade | Dimensão | Arquivo:linha | Achado | Próximo passo |
| --- | --- | --- | --- | --- |
| crítica | canvas | `pyproject.toml:37` | O executável é `glowly.cli:run`, que esconde o stack trace sem `--debug` (Approach 3); a operação 1 diz `glowly.cli:app` | `spdd-prompt-update` (op. 1) |
| crítica | canvas | `src/glowly/catalog/validate.py:85` | `validate_catalog(catalog, phrases, hashes)`; a operação 7 diz `(catalog, data_dir, hashes)` | `spdd-prompt-update` (op. 7) |
| crítica | canvas | `data/looks/violet.yaml:42` | `skin` preenchido; o Entities manda `palette` e `skin` vazios até a F4 | corrigir os dados |
| bloqueador | segurança | `.claude/settings.json:12-14` | `Bash(uv run *)` e `Bash(uv sync *)` aprovam qualquer comando sem perguntar (`uv run` executa o que vier depois): equivale a liberar o shell, num repositório que vai receber YAML e PRs de terceiros | `spdd-prompt-update` (op. 16) com prefixos fechados, com o ok do usuário |
| importante | canvas | `data/looks/tungsten.yaml:48` e outros | Grão 0,55 em `tungsten`; tamanhos de grão médio diferentes de 0,4; vinhetas 0,15 e 0,3; halation 0,1 em `rosewater` (o canvas diz só `tungsten`); confiança 0,5 e 0,6 nos dois `recipe`; contraste e ponto preto em faixas intermediárias que a tabela de tradução não define | corrigir os dados e `spdd-prompt-update` (faixas intermediárias) |
| importante | canvas | `src/glowly/cli.py:96-101` | Sem `data/guards/names.sha256`, `data validate` passa sem a guarda e sem aviso | `spdd-prompt-update` (aviso) e corrigir o código |
| importante | canvas | `src/glowly/catalog/schema.py:12`, testes | `Any` explícito, contra a Norm | corrigir o código |
| importante | canvas | `src/glowly/catalog/issues.py:6`, `pyproject.toml` | `annotated_types` sem declarar; dependências de desenvolvimento fora do canvas | `spdd-prompt-update` (op. 1) e declarar `annotated-types` |
| importante | canvas | `src/glowly/catalog/loader.py:17`, `rules.py:12` | Entidades fora do diagrama | `spdd-prompt-update` (Entities) |
| importante | canvas | `src/glowly/catalog/validate.py:40` | A mensagem do nome de arquivo não cita o padrão | corrigir o código |
| deveria | segurança | `src/glowly/catalog/loader.py:45`, `issues.py:101` | YAML sem limite de tamanho e `str()` do valor de todo erro: um YAML com aliases encadeados trava o `data validate` | `spdd-prompt-update` (limite de 64 KiB e valor truncado) e corrigir o código |
| deveria | código | `src/glowly/catalog/validate.py:77` | A posição da palavra no aviso de nome erra com hífen, apóstrofo e várias linhas | corrigir o código |
| deveria | código | `src/glowly/guard/names.py:72-76` | A janela de 1 a 3 palavras para na quebra de linha; um nome quebrado em duas linhas passa | `spdd-prompt-update` (atravessar linhas) e corrigir o código |
| deveria | código | `src/glowly/cli.py:262-281` | `guard scan <caminhos>` resolve pela raiz do repositório e ignora caminho inexistente em silêncio (falso verde) | `spdd-prompt-update` (código 2) e corrigir o código |
| detalhe | segurança | `src/glowly/cli.py:249` | A recusa da lista em claro compara só com `data_dir.parent`; um `--data-dir` fora do repositório desliga a proteção | corrigir o código (também pela raiz do git) |
| detalhe | segurança | `src/glowly/catalog/validate.py:43,52` | Quando a guarda acusa o próprio codinome, as mensagens vizinhas ainda mostram o codinome | corrigir o código (omitir) |
| detalhe | segurança | `src/glowly/cli.py:83,155,175` | O `escape` do Rich não remove ESC: um resumo de terceiro pode mandar sequências de terminal | `spdd-prompt-update` (recusar caracteres de controle) e corrigir o código |
| detalhe | código | `src/glowly/catalog/rules.py:23` | YAML inválido nas frases proibidas sai como erro genérico | corrigir o código |
| detalhe | código | `src/glowly/catalog/issues.py:_bounds` | `Gt` e `Lt` ignorados | corrigir o código |
| detalhe | código | `data/rules/forbidden-phrases.yaml` | "remove the", "replace the" e "crop the" são amplas | manter; o catálogo passa e o alvo é texto de prompt |
| informativa | canvas | `src/glowly/cli.py:52-60` | `State.debug` não é lido; o `run()` olha os argumentos | manter: a opção existe para o Typer aceitar `--debug` |
| informativa | canvas | `docs/evidence/GLW-001/qa.md` | Arquivos fora do Structure | `spdd-prompt-update` (Structure) |

## Desvio de intenção

- **Acréscimo não autorizado:** `skin` em `violet`; `halation` em `rosewater`; `Catalog.files` e `file_for`; `ForbiddenPhrases`; `types-pyyaml` e `pyright[nodejs]`.
- **Omissão:** o padrão do codinome na mensagem do nome de arquivo.
- **Divergência:** `glowly.cli:run`; a assinatura de `validate_catalog`; grão, vinheta, halation e confiança em alguns looks.

## Decisões implícitas da IA

- `data validate` segue sem a guarda quando o arquivo de hashes falta.
- `data docs` grava em `data_dir.parent`.
- A posição de palavra do aviso usa `split()` sobre o texto inteiro.
- A janela da guarda não atravessa linhas.

## Fora do escopo

Nada além do pedido: sem rede, sem MCP, sem processamento de imagem. A única chamada externa é `git ls-files`. Nenhuma API inventada.

## Próximo passo

Um `spdd-prompt-update` no mesmo canvas com todas as mudanças de comportamento e de sincronia acima, incluindo as permissões do projeto, com o ok do usuário; depois as correções de código e de dados num commit só e a re-revisão só das dimensões com bloqueador (canvas e segurança).

## Re-revisão

Em 2026-12-01, sobre `8ce2c54..8e04b0e`, só as dimensões que tiveram bloqueador, cada revisor com os bloqueadores dele.

| Dimensão | Veredito | Bloqueador | Estado |
| --- | --- | --- | --- |
| Canvas | **Ready to Merge** | executável `glowly.cli:run` | resolvido: canvas e `pyproject.toml` em sincronia (operação 1 e Approach) |
| Canvas | | assinatura `validate_catalog(catalog, phrases, hashes)` | resolvido: operação 7 e `src/glowly/catalog/validate.py` iguais |
| Canvas | | `skin` em `violet` | resolvido: nenhum look com `skin` ou `palette` |
| Segurança | **Aprovado** | `Bash(uv run *)` e `Bash(uv sync *)` no `.claude/settings.json` | resolvido: só os prefixos fechados do canvas |

Nenhum dos dois revisores viu bloqueador novo no delta. As correções de nível deveria e detalhe entraram no mesmo commit `8e04b0e`. Também entrou a saturação dos looks, que a revisão não tinha apontado: uma conferência por script achou valores fora da tabela de tradução, e eles foram levados à faixa mais próxima da descrição de cada look.

Ficou de fora:
- o caminho do arquivo na coluna `File` ainda mostra um nome da lista quando o arquivo leva o nome do codinome, porque a guarda não lê nomes de arquivo; o item foi para o `docs/backlog.md`;
- as frases "remove the", "replace the" e "crop the" continuam amplas, como a revisão recomendou.
