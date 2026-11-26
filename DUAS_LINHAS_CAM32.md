# Velocidade exploratória entre duas linhas na câmera 32

Registro do primeiro experimento sobre trajetórias existentes (11 estimativas
MOG2 e 12 YOLO). A execução integrada posterior e a suíte atual estão em
[ATUALIZACAO_PARA_PAULO.md](ATUALIZACAO_PARA_PAULO.md). As quantidades de testes
abaixo referem-se à implementação inicial.

O módulo independente `rodovia.two_line_speed` calcula `3.6 * 17.05 / delta_t_s`
usando trajetórias existentes e o CSV de timestamps. Os resultados recebem
`VELOCIDADE_EXPLORATORIA_NAO_VALIDADA`. Esta demonstração não altera a calibração,
os detectores, os rastreadores, a contagem ou as avaliações publicadas.

## Execução

Na raiz do projeto, com as dependências existentes da `.venv`:

```sh
.venv/bin/python -m rodovia.two_line_speed results/cam32_classico_heuristico_tracks.csv --tempos data/clips/cam32_20261115_084329_tempos.csv --metodo 'MOG2 + centroide' --video data/clips/cam32_20261115_084329.mp4 --saida results/cam32_duas_linhas_classico
.venv/bin/python -m rodovia.two_line_speed results/cam32_yolo11_tracks.csv --tempos data/clips/cam32_20261115_084329_tempos.csv --metodo 'YOLO11 + ByteTrack' --video data/clips/cam32_20261115_084329.mp4 --saida results/cam32_duas_linhas_yolo
```

Esses prefixos já contêm os resultados desta execução. Para reproduzir, use
`results/cam32_duas_linhas_classico_repro` e `results/cam32_duas_linhas_yolo_repro`
em `--saida`, ou outro prefixo ainda inexistente. O programa recusa sobrescrita
de qualquer saída. Omitir `--video` gera apenas CSVs e resumo.

As trajetórias foram identificadas nos resumos originais
`cam32_classico_heuristico_resumo.json` e `cam32_yolo11_resumo.json`, no contexto
dos experimentos e nos comandos existentes. Os formatos distintos dos dois CSVs
compartilham `frame,track_id,x1,y1,x2,y2`; `classe` é opcional. O leitor calcula
`((x1+x2)/2, y2)`, sem depender de `pe_x`, `pe_y` ou centroides já armazenados.
O campo `tempo_s` da trajetória não é o relógio: os tempos vêm exclusivamente
do sidecar `quadro,tempo_s`, indexado a partir de zero.

## Geometria e política

A configuração desta demonstração é fixa para a câmera 32, em 704 × 480:

| Linha | Segmento em pixels | Referência física |
|---|---|---|
| L1, amarela | (200,228) → (386,274) | (274,246) |
| L2, azul | (371,157) → (480,184) | (419,169) |

O cruzamento exige mudança de lado e interseção dentro do segmento finito,
incluindo suas extremidades. O instante usa interpolação linear do movimento
em pixels entre dois timestamps reais. Isso é aproximação: perspectiva e
aceleração podem tornar o movimento em pixels não linear no tempo.

Um toque exato na linha precisa ser confirmado no lado oposto; um retorno ao
mesmo lado não conta. Permanecer ou deslocar-se sobre a linha por mais de uma
observação torna esse contato ambíguo, sem interpolação aceita.

A deduplicação aceita somente o primeiro cruzamento confirmado de cada linha
por ID em toda a gravação. Oscilações posteriores são diagnosticadas e ignoradas.
Não se procuram cruzamentos posteriores para substituir um primeiro par ruim.
Isso pode perder passagens legítimas e pode conservar um primeiro cruzamento
espúrio. Não há histerese adicional em pixels nem filtro de velocidade plausível.

Os dois sentidos são aceitos. O par exige sinais de cruzamento compatíveis,
intervalo positivo e pertencimento ao mesmo trecho contínuo. IDs nunca são
unidos. Um índice de quadro ausente na trajetória, ou lacuna maior que
`--max-gap-s` (padrão 0,10 s), interrompe o trecho. A política de 0,10 s admite
os intervalos observados de aproximadamente 40 e 80 ms; é uma escolha técnica
explícita, não uma garantia sobre quadros perdidos. Não se interpola sobre
ausência de detecção em quadros gravados. Interrupções fora do par não anulam
um par completo anterior ou posterior, respeitada a deduplicação vitalícia.

O módulo reutiliza apenas o validador de timestamps `speed.load_times`;
nenhuma projeção, matriz ou comprimento da homografia é utilizado. A ROI
existente não é alterada nem aplicada como novo filtro: as trajetórias já são
as dos experimentos. A visualização usa o mesmo padrão OpenCV de `counting.py`
e `speed.py`, sem alterar esses módulos.

## Arquivos produzidos

Cada prefixo gera:

- `_resultados.csv`: uma linha por ID, incluindo rejeições; classe agregada,
  sentido, linhas em ordem temporal, quadros que delimitam cada cruzamento,
  tempos interpolados, intervalo, distância assumida e velocidade quando aceita.
  `status=REJEITADA` deixa a velocidade vazia; `motivo` explica a rejeição.
  `validacao` mantém o aviso também nas linhas rejeitadas.
- `_cruzamentos.csv`: primeiros cruzamentos confirmados, fração interpolada,
  quadro de confirmação, sinal e número do trecho contínuo. É a trilha de
  auditoria, não uma nova avaliação de contagem.
- `_resumo.json`: quantidades de IDs, pares e estimativas, motivos de rejeição,
  diagnósticos, estatísticas descritivas, parâmetros e hashes SHA256 das entradas.
- `_video.mp4`, quando solicitado: ID e classe da observação, L1/L2 e velocidade
  aproximada somente a partir do quadro de confirmação da segunda linha.

A classe do CSV é a moda das observações até a confirmação da segunda linha
(empate: `indeterminado`), incluindo rótulos indeterminados. Para rejeitados,
usa-se até o último cruzamento confirmado ou, sem cruzamentos, até o fim do ID.
Essa política não substitui a votação de classe dos experimentos finais.

Os vídeos conservam os 661 quadros e 704 × 480 pixels. O FPS original de 25
é usado somente na codificação; a reprodução tem cerca de 26,44 s, enquanto
os timestamps abrangem 30,0163 s. Não medir intervalos pela barra do player.
O timestamp real do quadro é mostrado no painel. Não há duplicação ou descarte
de quadros para adaptar a reprodução ao tempo real.

## Resultados efetivamente obtidos

Todos os pares aceitos nesta gravação foram L1 → L2.

| Método | IDs | Duas linhas | Estimativas | Rejeições | Mínimo | Mediana | Média | Máximo |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| MOG2 + centroide | 22 | 12 | 11 | 11 | 73,02 | 80,13 | 80,66 | 91,10 |
| YOLO11 + ByteTrack | 12 | 12 | 12 | 0 | 71,37 | 79,00 | 81,06 | 95,27 |

Valores em km/h sob a hipótese de 17,05 m. Desvios padrão populacionais:
5,53 km/h e 7,39 km/h, respectivamente. Essas distribuições não medem erro
nem validam a distância. IDs não equivalem necessariamente a veículos únicos.

No MOG2, os IDs 3, 5, 7, 8, 13, 15, 16, 17, 21 e 22 não têm cruzamentos
confirmados. O ID 9 tem as duas linhas, mas seus primeiros cruzamentos possuem
sinais incompatíveis; um cruzamento repetido foi deduplicado. Portanto, não se
presume cobertura de 12/12 para o clássico. O resumo também registra 30
interrupções ao longo das trilhas clássicas e duas nas YOLO; são diagnósticos
de continuidade, não quantidades de veículos rejeitados.

## Validação técnica e limites

```sh
.venv/bin/python -m unittest tests.test_two_line_speed -v
.venv/bin/python -m unittest discover -s tests -v
```

A suíte completa passou com 77 testes, sendo 14 novos. Inclui sentidos direto
e inverso, interpolação, relógio irregular, segmentos finitos, toques,
deduplicação, fragmentação de IDs, interrupções, intervalos inválidos, recusa de
sobrescrita, limpeza de saídas incompletas, vídeo sem antecipação de velocidade
e preservação de quadros/resolução. Dados sintéticos existem apenas nos testes.

Os 17,05 m são a leitura observada no Earth entre pontas de marcas da divisória,
preservada como hipótese aproximada comum às faixas. A orientação transversal
não foi validada e o percurso de cada faixa continua desconhecido. Não há
incerteza espacial percentual disponível. Consultar as evidências em
`results/geometria_cam32_duas_linhas_20261125/`.

Perspectiva, inclinação das seções, curvatura e deslocamentos laterais podem
alterar a distância percorrida. O centro inferior da caixa não é um ponto físico
fixo no pavimento; variações da caixa e trocas de identidade podem produzir
cruzamentos espúrios mesmo com continuidade de índices. Timestamps de 40/80 ms,
quadros omitidos e eventual correção de monotonicidade na captura limitam a
resolução temporal. Interpolar não recupera observações ausentes nem valida o
relógio da câmera. Não usar estes números como radar, referência de velocidade
real ou validação independente da homografia.
