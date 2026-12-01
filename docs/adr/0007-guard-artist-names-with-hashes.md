# 0007. Guardar nomes de artistas por hashes

- **Estado:** Aceito
- **Data:** 2026-12-01
- **Mudança:** [`GLW-001`](../../spdd/prompt/GLW-001-202612011956-[Feat]-foundation-package-looks-data-cli.md)

## Contexto

O [ADR 0004](0004-name-looks-by-codename-never-by-artist.md) proíbe nome de artista no repositório, e o `glowly data validate` precisa conferir isso, inclusive em contribuições de outras pessoas. A lista de nomes em claro não pode ficar no repositório. Por decisão do usuário em 2026-12-01, a checagem usa hashes guardados no próprio repositório, aceitando que alguém que teste nomes um a um contra eles descubra quais estão na lista.

## Decisão

- Guarde em `data/guards/names.sha256` um hash SHA-256 por linha, em ordem e sem duplicatas, de cada nome da lista em claro, normalizado: NFKD sem marcas de acento, minúsculas, palavras de letras e dígitos unidas por um espaço.
- Confira todo campo de texto dos looks e, com `glowly guard scan`, todo arquivo de texto rastreado pelo git, comparando cada trecho de 1 a 3 palavras normalizadas com os hashes.
- Nunca mostre o nome encontrado: a saída diz arquivo, linha, coluna e tamanho do trecho.
- Mantenha a lista em claro só no workspace privado; o comando `glowly guard hash` recusa uma lista que esteja dentro do repositório.
- Na lista, use nomes completos e sobrenomes que não sejam palavras comuns, para evitar falso positivo.

## Consequências

- A regra 4 da constituição vira um comando que qualquer contribuidor roda, e o `scripts/verify.sh --full` a confere.
- Só nomes da lista são pegos; a revisão de PR continua conferindo a regra.
- Atualizar a lista exige rodar `glowly guard hash` na máquina de quem tem a lista privada.

## Alternativas consideradas

- **Lista só na máquina do mantenedor:** nada sobre nomes no repositório, mas sem checagem para quem contribui.
- **Lista em claro no repositório:** contraria o ADR 0004.
