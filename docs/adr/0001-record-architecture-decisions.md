# 0001. Registrar decisões em ADRs

- **Estado:** Aceito
- **Data:** 2026-12-01
- **Mudança:** nenhuma

## Contexto

O Glowly nasce com decisões que duram além de uma mudança: a rota de geração, a forma de garantir a identidade, o que o repositório pode guardar e as licenças. Sem um registro curto, o porquê se perde entre conversas e sessões de agente.

## Decisão

Registre cada decisão duradoura em `docs/adr/NNNN-<title>.md`, no modelo de [0000-template.md](0000-template.md), com a linha no [índice](README.md) no mesmo commit. Cite o ADR na seção Approach do canvas que o aplica.

## Consequências

- O porquê de cada escolha fica junto do código e vale para pessoas e agentes.
- Mudar uma decisão aceita exige um ADR novo que a substitua.

## Alternativas consideradas

- **Um arquivo único de decisões:** cresce sem estrutura e mistura decisões vivas com substituídas.
