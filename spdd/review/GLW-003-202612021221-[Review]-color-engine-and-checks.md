# Revisão da GLW-003: motor de cor e checagem

- **Canvas:** [GLW-003-202612020907-[Feat]-color-engine-and-checks.md](../prompt/GLW-003-202612020907-[Feat]-color-engine-and-checks.md)
- **Escopo:** `development...feature/color-engine`, de 7cc364b a e06a34e, com 87 arquivos
- **Revisores:**
  - `spec-reviewer`, pelo `spdd-code-review`;
  - `review-panel` nas dimensões `code` e `security`; o diff toca rede (setup), subprocesso (`sips`), dados da pessoa (EXIF e GPS) e dependências de pesos.
- **Data:** 2026-12-02

## Veredito

| Revisão | Veredito na rodada | Depois das correções |
| --- | --- | --- |
| Contra o canvas (`spec-reviewer`) | Needs Rework: 4 críticos, 4 importantes | Ready to Merge: os críticos e os importantes resolvidos no commit desta revisão |
| Código e segurança (`review-panel`) | Aprovado: nenhum bloqueador, 1 deveria, 7 detalhes | O "deveria" ficou provado por teste, e 3 detalhes foram corrigidos |

## Achados contra o canvas

| Severidade | Onde | Achado | Próximo passo | Resolução |
| --- | --- | --- | --- | --- |
| crítica | `pipeline/output.py:204` | O aviso de pasta sem escrita levava o caminho absoluto para o `report.json`, contra o Safeguard. | corrigir o código | O aviso cita só o nome da pasta; o teste confere que o relatório não traz caminho. O Given do canvas foi ajustado. |
| crítica | commits `ac8cbd4`, `f3a39ff` | Mudaram o canvas por `spdd-prompt-update` sem a linha `Canvas-update`. | registrar | Por decisão do usuário, o histórico não foi reescrito. O commit desta revisão traz `Canvas-update: prompt-update` e `Canvas-update: sync` e cita os dois. As mudanças estão datadas no próprio canvas, com o ok do usuário. |
| crítica | canvas, Entities e Operations | O Mermaid e as assinaturas divergiam do código: `EditRequest`, `EditOutcome`, `AttemptRecord`, `DecisionKind.repeat`, `upright_exif`, `transfer_lut`. | `spdd-sync` | Sincronizado, com o plano aprovado pelo usuário. |
| crítica | `pipeline/metadata.py` | A tag EXIF `Software` e os campos de versão do XMP não estavam no canvas, só no ADR 0011. | `spdd-prompt-update` | Entrou na operação 16, com o ok do usuário. |
| importante | `pipeline/edit.py` | A cadeia `faithful` → `lut` → `parametric` na reprovação da P11 era uma decisão implícita. | `spdd-prompt-update` | Entrou na operação 15 e no Approach, com o ok do usuário. |
| importante | `pipeline/qc.py` | O joelho, o grão mínimo e a suavização da pele estavam fixos no código. | corrigir o código | Foram para `qc.yaml` (`knee_start`, `knee_min`, `knee_long_side`, `min_grain_sigma`) e para `skin_feather` de `engine.yaml`. |
| importante | `tests/pipeline/test_generate.py` | Faltava o `AgyGenerator` nos modos `drift` e `quota` dentro do laço da edição. | corrigir o código | Novos testes em `tests/pipeline/test_edit.py` com o `agy` falso nos modos `drift`, `quota` e `ok`. |
| importante | canvas, Structure | Faltavam `catalog/loader.py` e `models/enums.py`; o `catalog/validate.py` não foi tocado. | `spdd-sync` | Sincronizado. |
| informativa | CLI | A mensagem da checagem de identidade reprovada não tinha prova. | corrigir o código | Novo teste em `tests/test_edit_cli.py`. |

## Achados de código e segurança

| Severidade | Dimensão | Onde | Achado | Resolução |
| --- | --- | --- | --- | --- |
| deveria | code | `pipeline/output.py:131` | Um TIFF de 16 bits com orientação diferente de 1 sairia deitado. | Descartado na conferência: a leitura pelo OpenCV já aplica a orientação, como provam os testes das 8 orientações em `test_working.py`. Um teste novo em `test_output.py` prova que a saída de um TIFF com orientação 6 sai de pé. |
| detalhe | code | `cli.py` | Os modelos de visão eram criados fora do `try`, e `SegmentationError` e `OSError` viravam traceback. | Corrigido. |
| detalhe | code | `pipeline/edit.py` | Havia um `raise` inalcançável no fim da cadeia. | Corrigido: o fim da cadeia entrega o `parametric`. |
| detalhe | security | `pipeline/metadata.py` | O escape do XMP não escapava aspas. | Corrigido. |
| detalhe | security | `lab/setup.py:15` | A URL do segmentador aponta para `resolve/main`. | Mantida: o SHA-256 fixado garante a integridade; fixar o commit fica no backlog. |
| detalhe | security | `pipeline/generate.py` | O `AgyGenerator` não exige o canário. | Fora do escopo: nada o chama fora dos testes; a F5 o liga com o canário, o livro de cota e a confirmação. |
| detalhe | code e security | `pipeline/output.py` | Nomes por prefixo, e a reserva do nome sem `O_EXCL`. | Mantidos: o efeito é um sufixo a mais, só local. |

## Checagem por seção do canvas

- **Requirements:** cada Given/When/Then tem prova em teste. A exceção é o cenário de QA local, que está em `docs/evidence/GLW-003/qa.md`.
- **Entities, Structure e Operations:** sincronizados com o código depois desta revisão.
- **Approach:** cinco medidas mudaram na geração por `spdd-prompt-update`, todas com o ok do usuário e registradas no canvas e no ADR 0010:
  - a medida grossa da P8;
  - o ΔE extra pela diferença de matiz;
  - o look × modelo na escala grossa;
  - o borrão da grade em 2 células;
  - a estrutura da P11 por correlação e manchas, com o estourado medido por luma.
- **Norms:** sem comentários, `Any` ou `type: ignore`; o `sips` roda por caminho absoluto, sem shell e com 60 s; o `pipeline` não importa o `lab`.
- **Safeguards:** nenhuma chamada real ao `agy`; o relatório sem caminho, corrigido nesta revisão.
