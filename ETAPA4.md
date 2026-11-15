# Etapa 4 — MOG2 e rastreamento por centroide

> Registro histórico da etapa 4. O estado atual inclui classificação heurística, contagem e velocidade experimental em etapas separadas; consulte `CONTEXTO_ATUAL.md`.

Implementação experimental da abordagem clássica. Não usa YOLO, não classifica tipo de veículo e não estima velocidade nesta etapa.

## Arquivos novos/alterados

- `rodovia/models.py`: estrutura de detecção e trilha.
- `rodovia/detectors/classic.py`: MOG2, remoção de sombras, morfologia, região de interesse (ROI) e contornos.
- `rodovia/tracker.py`: associação por distância entre centroides, manutenção e expiração de IDs.
- `rodovia/classic_stage4.py`: processamento de MP4, visualização, arquivos de saída e CSV de observações.
- `main.py`: novo subcomando `classico`; comandos anteriores preservados.
- `tests/test_etapa4.py`: testes automatizados e vídeo sintético temporário.

## Executar sobre a câmera 32

Primeiro, desenhe a região útil da pista no primeiro frame do vídeo:

```bash
python main.py classico data/clips/cam32_20261115_084329.mp4 --selecionar-roi --mostrar --mostrar-mascara
```

Na janela de seleção, clique pontos ao redor das **duas faixas de circulação do sentido desejado**, excluindo a área zebrada, o canteiro, textos sobrepostos e a região do horizonte. Aperte **Enter** para salvar, **r** para recomeçar, **botão direito** para desfazer um ponto ou **Esc** para cancelar.

A ROI será salva em `config/mascaras/cam32.json`. Ela vale para gravações da câmera 32 com a mesma resolução e enquadramento. Caso a câmera mude de posição/zoom, redesenhe-a.

Para processar sem abrir janelas, usando a ROI salva:

```bash
python main.py classico data/clips/cam32_20261115_084329.mp4
```

Para um teste rápido (150 quadros):

```bash
python main.py classico data/clips/cam32_20261115_084329.mp4 --max-quadros 150 --mostrar
```

Para tentar reduzir falsos positivos, aumente a área mínima (ex.: `--min-area 250`). Para permitir associação de um veículo que se deslocou mais entre quadros, teste `--max-distancia 90`. Esses parâmetros devem ser ajustados com base na gravação real, não apenas nos testes sintéticos.

## Saída

- `results/cam32_20261115_084329_classico.mp4`: quadros anotados com caixas, IDs, trajetórias e ROI.
- `results/cam32_20261115_084329_classico_tracks.csv`: cada observação de cada trilha por frame. Se o vídeo original tiver `<nome>_tempos.csv`, usa esses timestamps; caso contrário, usa o tempo nominal do MP4.
- `results/cam32_20261115_084329_classico_resumo.json`: quantidade de quadros, detecções, IDs criados e FPS de processamento.

**IDs criados não são a contagem final de veículos**. Um objeto pode receber IDs diferentes após oclusão, e duas detecções podem ser reunidas. Contagem por cruzamento de linha é a etapa 8.

O MP4 de saída usa o FPS do arquivo de entrada e, portanto, pode manter o descompasso temporal da gravação original. Para estimativa de velocidade, não usar timestamps do MP4 como verdade temporal nem considerar o CSV necessariamente equivalente ao instante físico de captura. Nesta etapa o tempo serve somente ao registro.

O MOG2 pode falhar com sombras, veículos parados, ônibus/caminhões que viram múltiplas caixas, sobreposição e movimento da câmera. Anote exemplos para o relatório.

## Testes

```bash
python -m unittest discover -s tests -v
```

## Git

Os vídeos e arquivos de `results/` são ignorados pelo `.gitignore` atual. Os arquivos de código, documentação e `config/mascaras/cam32.json` podem ser revisados e versionados após validação. Não foram feitos commits nem push.
