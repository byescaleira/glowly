# Conjunto de avaliação

O conjunto de avaliação é o que mede o Glowly: o laboratório da fase 2 (`glowly lab`) e a avaliação dos looks (`glowly eval`) rodam sobre ele, e nenhuma troca de rota, modelo, prompt, regra ou limiar entra sem os números dele (constituição, regra 8). Este guia diz como montá-lo. **Nenhuma foto do conjunto entra no repositório**: só as métricas.

## Onde fica

- Pasta: `~/Pictures/Glowly Eval/`, fora do repositório.
- Uma subpasta por foto, com o nome `NN-<enquadramento>-<cena>` (por exemplo `07-medium-street_night`), contendo a foto original sem edição (`photo.jpg`, `photo.heic` ou `photo.tiff`) e o arquivo de rótulos `labels.yaml`.
- Backup em lugar privado da pessoa que montou o conjunto. Nunca em nuvem pública, repositório, issue ou PR.

## Consentimento

- Toda pessoa reconhecível dá consentimento por escrito para o uso da foto na avaliação de um software de edição, sabendo que a foto não sai da máquina de quem roda a avaliação, a não ser na cópia reduzida e sem metadados enviada ao modelo durante o teste.
- Fotos de crianças ficam de fora.
- Fotos sem pessoa reconhecível podem ser próprias ou ter licença CC0.
- O registro do consentimento fica com a pessoa que montou o conjunto, fora do repositório.

## As 40 fotos

Cada combinação de enquadramento e cena abaixo precisa de pelo menos uma foto, e o total fecha em 40:

| Enquadramento | Quantas | Cenas a cobrir |
| --- | --- | --- |
| Retrato fechado (`closeup`) | 8 | praia, rua de dia, interior com janela, interior com luz mista, estúdio |
| Meio corpo (`medium`) | 10 | praia, rua de dia, rua à noite, interior com janela, interior com luz mista |
| Corpo inteiro (`full_body`) | 8 | praia, rua de dia, rua à noite, natureza, piscina |
| Grupo (`group`, 2 a 4 pessoas) | 6 | rua de dia, interior com luz mista, evento à noite |
| Perfil ou rosto pequeno (menos de 1/3 do quadro) | 4 | praia, rua de dia, natureza |
| Sem pessoa (`environmental`) | 4 | paisagem, rua, interior, neon |

Variedade obrigatória: luz dura e suave, contraluz, dia nublado, golden hour, blue hour e noite; tons de pele diferentes; roupas com estampa e cores fortes; cabelo solto e preso; pelo menos 6 fotos em HEIC e 2 em TIFF 16 bits; pelo menos 4 abaixo de 1024 px no lado maior, para medir o risco de resolução baixa.

## `labels.yaml`

Os rótulos usam os mesmos valores dos enums da seção 6 do [brief](brief.md):

```yaml
scene_type: street_night
setting: outdoor
time_of_day: night
light_quality: mixed
light_sources: [neon, led]
framing: medium
people: 1
consent: written
notes: casaco vermelho com estampa, cabelo preso
```

- `people` é o número de pessoas reconhecíveis; `consent` é `written` ou `not_applicable` (sem pessoa).
- `notes` descreve o que a checagem precisa vigiar (estampa, acessório, tatuagem), sem nome de ninguém.

## O que entra no repositório

Só os resultados agregados: taxa de aprovação por look e por cena, tentativas médias, ΔE do look, tempo e consumo de cota, em `eval/` e `lab/`, sem nenhuma imagem, recorte ou miniatura das fotos.
