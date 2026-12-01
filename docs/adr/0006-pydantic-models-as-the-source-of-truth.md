# 0006. Modelos pydantic como fonte da verdade dos dados

- **Estado:** Aceito
- **Data:** 2026-12-01
- **Mudança:** [`GLW-001`](../../spdd/prompt/GLW-001-202612011956-[Feat]-foundation-package-looks-data-cli.md)

## Contexto

Os looks do Glowly são dados abertos em YAML (constituição, regra 7) e precisam de um JSON Schema público para quem quiser lê-los ou criá-los fora do projeto. O código das próximas fases também precisa de tipos para o `LookSpec`. Manter esquema e tipos em dois lugares faria os dois divergirem. A fundação também escolhe as primeiras dependências do pacote.

## Decisão

- Use modelos pydantic 2 como fonte única da verdade dos dados, com `extra="forbid"` e as faixas como restrições de campo.
- Gere o `data/schema/look.schema.json` (JSON Schema 2020-12) a partir do modelo, com chaves ordenadas, e confira por teste e por `glowly data schema --check` que ele está em dia.
- Leia YAML só com `yaml.safe_load` (PyYAML).
- Use Typer com Rich na CLI; ruff, pyright estrito e pytest no desenvolvimento; `uv_build` como backend de build, com layout `src/`.
- Nenhum `type: ignore` sem a linha do motivo neste ADR.

## Consequências

- Mudar um campo é mudar o modelo; o esquema, a validação e a documentação seguem.
- O esquema público depende do formato que o pydantic gera; mudanças dele aparecem no `--check`.
- Toda mudança no esquema sobe `data/VERSION`.
- Dependências de execução: pydantic, PyYAML, Typer e Rich (todas MIT).

## Alternativas consideradas

- **JSON Schema escrito à mão, validado com `jsonschema`:** esquema e tipos em dois lugares.
- **dataclasses com validação própria:** reinventaria o que o pydantic já faz e não geraria o esquema.
- **argparse na CLI:** sem dependências, mas com ajuda, tabelas e mensagens mais pobres.
