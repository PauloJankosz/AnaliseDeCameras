# Etapa 6 — YOLO11 + ByteTrack

> Registro histórico da etapa 6. Contagem, anotações manuais, avaliação e velocidade experimental foram adicionadas posteriormente; consulte `CONTEXTO_ATUAL.md`.

Complementa, mas **não substitui**, a Etapa 4 (`MOG2 + centroide`).

## Instalação

Ative o `.venv` do repositório e instale a dependência opcional de inferência:

```bash
python -m pip install ultralytics
python -c 'import torch, ultralytics; print("torch:", torch.__version__, "CUDA:", torch.cuda.is_available(), "ultralytics:", ultralytics.__version__)'
```

O primeiro processamento com `yolo11n.pt` pode baixar os pesos do modelo.
Para testar a integração sem pesos, use `python -m unittest discover -s tests -v`.

## Teste rápido

```bash
python main.py yolo data/clips/cam32_20261115_084329.mp4 \
  --max-quadros 60 --dispositivo cpu \
  --saida results/cam32_yolo_teste.mp4
```

## Execução integral

```bash
python main.py yolo data/clips/cam32_20261115_084329.mp4 \
  --modelo yolo11n.pt --mostrar
```

Comparação de modelos em **mesmo vídeo, ROI, tamanho de entrada, confiança e equipamento**:

```bash
python main.py yolo data/clips/cam32_20261115_084329.mp4 --modelo yolo11s.pt --saida results/cam32_yolo11s.mp4
```

Se houver GPU CUDA, verifique `torch.cuda.is_available()` antes de tentar `--dispositivo 0`.

## Protocolo de avaliação

- Usa a ROI armazenada em `config/mascaras/cam32.json`, selecionada na Etapa 4.
- Processa o quadro inteiro com YOLO e ByteTrack, **depois** filtra resultados pela posição do meio da base da caixa dentro da ROI. Isso preserva contexto para o rastreador.
- Quadro a quadro: CSV de IDs, classe, confiança, bounding box e ponto do contato com a pista.
- Conserva timestamps do `_tempos.csv` do mesmo vídeo. Caso o arquivo não exista, usa FPS nominal com aviso no JSON.
- Usa FPS nominal apenas para codificar o vídeo de saída; não estima velocidade nesta etapa.
- **IDs distintos não são contagem**. Ainda é preciso linha de cruzamento, política de reentrada e ground truth humano.
- Sem anotações humanas, não há afirmação válida sobre precisão, recall, F1, erros de ID ou qualidade comparativa.
- Não faz inferência em tempo real por padrão; mede FPS do processamento offline e da inferência.
- Pesos COCO oficiais: carro (2), motocicleta (3), ônibus (5), caminhão (7). Outras classes são filtradas.

## Resultados

Gera automaticamente na pasta `results/` um MP4 anotado, um `_tracks.csv` e um `_resumo.json`. O `fps_processamento` representa frames/tempo total de processamento; `fps_inferencia` mede frames/tempo gasto somente no `detect`.

O método clássico e o YOLO **não estão ainda no mesmo esquema de classificação**: a Etapa 5 (classificação por área) e a Etapa 3 (anotações manuais) permanecem pendentes. Contagem e velocidade são etapas posteriores.
