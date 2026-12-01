# 0004. Looks com codinomes, nunca com nomes de artistas

- **Estado:** Aceito
- **Data:** 2026-12-01
- **Mudança:** nenhuma

## Contexto

Os looks do Glowly nascem de uma pesquisa sobre a assinatura visual de fotógrafos e de estéticas em alta em 2025 e 2026. O estilo não é protegido por direito autoral, mas o nome de uma pessoa entra em direitos de personalidade e de marca, e pôr o nome no prompt pode levar a recusas do modelo e a imitar uma pessoa. Por decisão do usuário em 2026-12-01, o repositório não menciona o nome de nenhum artista.

## Decisão

- Dê a cada look um codinome que descreva a luz e a cor (`umbrella`, `neon`, `honey`), com descrição técnica.
- Nunca ponha nome de fotógrafo ou artista no repositório: código, dados, prompts, documentação, mensagens do servidor, commits e PRs. Isso inclui fontes cujo endereço nomeie um artista.
- Guarde o mapeamento entre codinome e inspiração só na pesquisa privada do workspace.
- Faça o `glowly data validate` recusar nomes de uma lista de proibidos e codinomes que sejam nomes de pessoas.
- Quando a pessoa pedir "no estilo de" alguém, a descrição das tools orienta o cliente a escolher o codinome pela descrição técnica; o servidor não conhece nomes.

## Consequências

- O catálogo vale pelo que descreve e pode ser usado e estendido por qualquer um sem risco de nome.
- A procedência dos parâmetros nos dados públicos fica genérica (`estimated`, `recipe`, `measured`), sem link para a fonte original.
- Revisão de todo PR que mexe em `data/` ou na documentação inclui conferir que nenhum nome entrou.

## Alternativas consideradas

- **"Inspirado em" com o nome e aviso de não afiliação:** mais direto para quem procura um fotógrafo, mas com risco de nome e contra a decisão do usuário.
- **Nomes de looks genéricos (`warm-1`, `film-2`):** sem risco, mas sem personalidade nem memória.
