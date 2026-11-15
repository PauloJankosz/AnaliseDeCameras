# Análise de veículos em rodovia

Ferramenta que analisa o tráfego das câmeras ao vivo do DER-SP. Para cada veículo que passa, ela detecta, acompanha ao longo dos quadros, classifica o tipo e estima a velocidade.

Os mesmos vídeos são processados por duas abordagens, para comparação:

- **Clássica:** subtração de fundo (MOG2), morfologia, contornos e rastreamento por centroide. A classificação é feita pelo tamanho do veículo na vista de cima da pista.
- **Aprendizado profundo:** detector YOLO (classes carro, moto, ônibus e caminhão) com rastreador ByteTrack.

## Etapas

1. Gravação de trechos das câmeras (concluída).
2. Calibração da pista por homografia, de pixels para metros (concluída).
3. Contagem manual e velocidade de referência em alguns trechos.
4. Detecção por subtração de fundo e rastreamento por centroide.
5. Classificação pela área do veículo em metros quadrados.
6. Detecção e rastreamento com YOLO e ByteTrack.
7. Estimativa de velocidade e desenho dos resultados no vídeo.
8. Processamento completo e contagem por linha virtual.
9. Avaliação dos dois métodos em relação à contagem manual.
10. Demonstração com uma câmera ao vivo.

## Fonte dos dados

Câmeras do DER-SP, publicadas em `http://200.144.30.103:8084/`.

| Recurso | Endereço |
| --- | --- |
| Lista de câmeras (JSON) | `http://200.144.30.103:8084/api/cameras` |
| Vídeo de uma câmera (HLS) | `http://200.144.30.103:8084/hls/cam_<id>/stream.m3u8` |

O vídeo tem 704×480 pixels e abre direto no OpenCV com `cv2.VideoCapture(url)`. O servidor é lento e às vezes fica fora do ar. Por isso o desenvolvimento e as medições são feitos sobre trechos gravados (`data/clips/`), e o modo ao vivo fica para a demonstração.

A taxa de quadros informada pelo stream não é a real. Na câmera 32, o stream declara 25 quadros por segundo, mas um a cada sete quadros é pulado, e a taxa efetiva fica perto de 22. Como a velocidade depende do tempo entre quadros, a gravação salva o instante de cada quadro em um arquivo `_tempos.csv` ao lado do vídeo.

## Estrutura

```
main.py                  linha de comando (gravar, calibrar, processar, comparar)
config/                  câmeras escolhidas e pontos de calibração
rodovia/
  source.py              lista de câmeras e abertura do vídeo (ao vivo ou arquivo)
  recorder.py            gravação de trechos
  calibration.py         homografia imagem -> metros
  detectors/
    classic.py           subtração de fundo
    yolo.py              YOLO
  tracker.py             rastreamento por centroide (abordagem clássica)
  classify.py            classificação por tamanho (abordagem clássica)
  speed.py               estimativa de velocidade
  evaluate.py            comparação com a contagem manual
  visualize.py           desenho das caixas, trajetórias e velocidades
data/clips/              trechos gravados (não versionado)
data/annotations/        contagem manual usada na avaliação
results/                 vídeos processados, tabelas e figuras
```

## Instalação

```
pip install -r requirements.txt
```

## Uso

Listar as câmeras ativas. A lista fica salva em `config/cameras_der.json`, e `--atualizar` consulta o servidor de novo.

```
python main.py cameras --atualizar
```

Gravar três minutos da câmera 32. O argumento pode ser o id da câmera, a URL de um stream ou um arquivo de vídeo.

```
python main.py gravar 32 --segundos 180 --mostrar
```

Cada gravação gera três arquivos em `data/clips/`: o vídeo (`.mp4`), os dados da gravação (`.json`, com câmera, horário, taxa nominal e efetiva e quadros perdidos) e o instante de cada quadro (`_tempos.csv`).

Calibrar uma câmera a partir de um trecho gravado. O comando monta uma imagem de fundo sem veículos (mediana de 60 quadros) e abre uma janela para marcar quatro pontos que formam um retângulo na pista, com a largura e o comprimento informados em metros.

```
python main.py calibrar data/clips/cam32_20261115_140000.mp4 --largura 3.5 --comprimento 16
```

Os pontos são marcados na ordem longe à esquerda, longe à direita, perto à direita e perto à esquerda. O botão direito desfaz o último ponto. Com os quatro pontos marcados, aparece a vista de cima da pista, onde as faixas devem ficar paralelas e os traços igualmente espaçados. Cliques adicionais medem a distância entre pares de pontos, o que serve para conferir a calibração em outra marcação conhecida. Enter salva e Esc cancela.

A calibração fica em `config/calibracao/cam<id>.json`, junto com as imagens dos pontos marcados e da vista de cima. As medidas da pista podem ser conferidas no Google Maps com a ferramenta de medir distância, usando a latitude e a longitude da câmera em `config/cameras_der.json`.
