# Análise de veículos em rodovia

Trabalho de Visão Computacional que detecta, rastreia, classifica e conta veículos em gravações das câmeras do DER-SP, e estima a velocidade na câmera 32. Compara dois métodos:

- **MOG2 + centroide:** subtração de fundo, morfologia, contornos, rastreamento por centroide e classificação por forma (carro, moto ou indeterminado).
- **YOLO11 + ByteTrack:** detector YOLO11n pré-treinado no COCO (confiança 0,15, entrada de 640 px) com rastreamento ByteTrack (carro, moto, ônibus e caminhão).

Os dois usam a mesma região de interesse e a mesma linha de contagem, e a classe de cada veículo é decidida por votação ao longo da trajetória. O vídeo de saída mostra a caixa de cada veículo na cor da classe, o ID, a contagem e, na câmera 32, a velocidade estimada.

## Instalação (Linux)

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
wget -O yolo11n.pt https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt
```

Os vídeos originais não estão no repositório. Coloque-os em `data/clips/`:

| Câmera | Arquivo | Conteúdo |
|---|---|---|
| 32, SP-304 km 157 | `cam32_20261115_084329.mp4` | 30 s, 704 × 480 |
| 34, SP-354 km 75 | `cam34_20261118_111459.mp4` | 120 s, 1280 × 1024 |

Os instantes reais de cada quadro (`_tempos.csv`), as regiões de interesse e as linhas de contagem já estão versionados. Eles valem para o enquadramento dessas gravações.

## Uso

Processar um vídeo com os dois métodos:

```bash
.venv/bin/python -m rodovia.processar --video data/clips/cam32_20261115_084329.mp4 \
  --camera 32 --tempos data/clips/cam32_20261115_084329_tempos.csv --saida results/cam32
```

A pasta de saída tem `classico/` e `yolo/`, cada uma com o vídeo anotado, as trajetórias, os eventos de contagem e, na câmera 32, as velocidades. O `resumo.json` registra parâmetros, totais e hashes das entradas.

Gerar o vídeo com os dois métodos lado a lado, no tempo real da captura:

```bash
.venv/bin/python -m rodovia.comparar --resultados results/cam32 --tempo-real \
  --saida results/cam32_comparacao.mp4
```

Outros comandos ficam em `python main.py --help`: listar câmeras, gravar trechos ao vivo, rodar cada detector separado, anotar eventos manualmente e avaliar os métodos.

## Velocidade

A câmera 32 tem duas linhas, L1 e L2, desenhadas sobre a pista. Quando o mesmo veículo cruza as duas, a velocidade é `3,6 × distância / Δt`, com Δt calculado pelos instantes reais dos quadros. O stream perde quadros, e por isso a taxa nominal do vídeo não serve para medir tempo.

L1 e L2 passam pelas pontas de dois traços consecutivos da divisória de faixas, ou seja, ficam a um ciclo de traço e espaço uma da outra. No Google Earth, esse ciclo mede 17,13 m (média de três medidas, de 17,01 a 17,35 m). A conferência na imagem (`python -m rodovia.tracejado`) mostra que, no meio da faixa, por onde os carros passam, a distância é 0,957 ciclo por causa da perspectiva. A distância usada é 16,4 m, com incerteza de cerca de 0,3 m (2%). A opção `--distancia-m` do `processar` permite reprocessar com outra distância.

Para medir o erro de cada método, os cruzamentos de 12 carros foram marcados à mão (`main.py anotar-velocidade`), sempre pela mesma roda tocando cada linha, e comparados com as estimativas (`main.py avaliar-velocidade`). Essa comparação usa a mesma distância dos dois lados e mede o erro de detecção e rastreamento, não o erro da distância.

| Método | Carros comparados | Erro absoluto médio | RMSE | Viés |
|---|---:|---:|---:|---:|
| MOG2 | 11 | 2,4 km/h (3,1%) | 3,0 km/h | -2,3 km/h |
| YOLO | 11 | 3,3 km/h (4,2%) | 4,0 km/h | -3,1 km/h |

Os dois métodos ficam um pouco abaixo da referência. Um quadro a mais ou a menos na marcação manual muda a velocidade em cerca de 4 km/h, então a diferença entre os dois está dentro da precisão da anotação.

A câmera 34 não tem velocidade.

## Resultados

Eventos de contagem comparados com anotação manual, com tolerância de 0,5 s:

| Câmera | Método | Veículos anotados | Acertos / falsos / perdidos | F1 |
|---|---|---:|---|---:|
| 32 | MOG2 | 12 | 12 / 0 / 0 | 1,00 |
| 32 | YOLO | 12 | 12 / 0 / 0 | 1,00 |
| 34 | MOG2 | 34 | 24 / 15 / 10 | 0,66 |
| 34 | YOLO | 34 | 20 / 7 / 14 | 0,66 |

Na classificação, o YOLO deu classe conhecida a 95% dos veículos associados da câmera 34, contra 37,5% do MOG2, que deixa a maior parte como indeterminado. Os relatórios completos estão em `results/cam32_avaliacao_*` e `results/cam34_avaliacao_consolidada_v3_uniforme_*`. Na câmera 34, duas associações foram corrigidas após conferência visual (arquivo `_correcoes.json`).

## Limitações

São duas gravações com 46 veículos no total, e a câmera 32 só tem carros. Os resultados não permitem generalizar. Oclusão, sombras e veículos próximos fazem o MOG2 juntar ou dividir veículos. A classificação por forma depende da perspectiva de cada câmera. A velocidade depende de uma distância ainda não confirmada. Não houve treinamento próprio.

## Estrutura

| Arquivo | Função |
|---|---|
| `rodovia/source.py`, `recorder.py` | Acesso às câmeras do DER-SP e gravação com o instante real de cada quadro |
| `rodovia/classic_pipeline.py`, `yolo_pipeline.py` | Detecção e rastreamento de cada método |
| `rodovia/counting.py`, `classify.py` | Contagem por linha, votação de classe e classificação por forma |
| `rodovia/two_line_speed.py`, `speed_reference.py`, `tracejado.py` | Velocidade, referência manual e conferência da distância |
| `rodovia/processar.py`, `comparar.py` | Processamento completo e vídeo comparativo |
| `rodovia/evaluate.py`, `consolidated_evaluation.py` | Avaliação contra anotação manual |

Testes: `.venv/bin/python -m unittest discover -s tests` (alguns exigem `yolo11n.pt` na raiz).
