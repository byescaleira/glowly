# Decisões de arquitetura (ADRs)

Cada decisão que molda o Glowly além de uma única mudança ganha um registro curto aqui: o contexto, o que foi decidido, as consequências e as alternativas. O modelo está em [0000-template.md](0000-template.md).

## Quando escrever

- Rota de geração, modelo, provedor ou qualquer coisa que sai da máquina.
- Arquitetura, dependência externa nova, licença de dependência ou de pesos.
- Dados: esquema dos looks, regras, limiares, vocabulário, o que o repositório guarda.
- Resultado de um experimento do laboratório (`glowly lab`).
- Qualquer regra que contrarie a [constituição](../constitution.md) (a constituição muda no mesmo commit).

## Como escrever

Título do arquivo em inglês, conteúdo em pt-BR, uma decisão por ADR, número de quatro dígitos sem reaproveitar. Estado **Proposto** enquanto espera o usuário, **Aceito** com o ok, **Substituído por NNNN** quando outro o troca. ADR aceito nunca é reescrito.

## Índice

| ADR | Título | Estado |
| --- | --- | --- |
| [0001](0001-record-architecture-decisions.md) | Registrar decisões em ADRs | Aceito |
| [0002](0002-transfer-light-and-color-onto-the-original.md) | Transferir luz e cor para o original em vez de entregar o pixel do modelo | Aceito |
| [0003](0003-use-the-plan-quota-through-the-antigravity-cli.md) | Gerar sempre pela cota do plano, com o Antigravity CLI oficial | Aceito |
| [0004](0004-name-looks-by-codename-never-by-artist.md) | Looks com codinomes, nunca com nomes de artistas | Aceito |
| [0005](0005-python-apache-and-cc-by.md) | Python com uv, Apache-2.0 no código e CC BY 4.0 nos dados | Proposto |
| [0006](0006-pydantic-models-as-the-source-of-truth.md) | Modelos pydantic como fonte da verdade dos dados | Aceito |
| [0007](0007-guard-artist-names-with-hashes.md) | Guardar nomes de artistas por hashes | Aceito |
| [0008](0008-run-the-model-lab-isolated-with-pre-registered-criteria.md) | Rodar o laboratório do modelo isolado e com critérios registrados antes | Aceito |
| [0009](0009-record-the-e9-run-as-inconclusive-by-image-quota.md) | Registrar o E9 como inconclusivo pela cota de imagens e manter a rota do plano | Aceito |
| [0010](0010-check-the-model-output-at-the-transfer-scale.md) | Checar a saída do modelo na escala da transferência e o resultado no detalhe | Aceito |
| [0011](0011-write-the-output-like-the-original-and-mark-ai-edits.md) | Gravar a saída no formato e no perfil do original e marcar a edição com IA | Aceito |
