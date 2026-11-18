# Revisão para Paulo

## O que está implementado

O projeto grava o vídeo e os tempos reais por quadro; processa o vídeo com MOG2/centroide ou YOLO11/ByteTrack; aplica ROI, gera trajetórias, conta cruzamentos por sentido, escreve eventos e sobrepõe informações no vídeo. O clássico usa classificação geométrica heurística com votação temporal e pode retornar indeterminado. O YOLO usa pesos COCO pré-treinados; não houve treinamento supervisionado com recortes manuais. O eventual treinamento clássico com recortes precisa ser discutido antes de mudar o método.

Há seleção de múltiplas ROIs, anotação manual e revisão de classes, avaliação temporal um a um, consolidação dos sentidos com auditoria de associações e avaliação em lote. A velocidade usa trajetórias existentes e timestamps de captura, mas é experimental, com calibração instável na câmera 32 e sem calibração validada na câmera 34. Veja [RESULTADOS_FINAIS.md](RESULTADOS_FINAIS.md) para métricas, matrizes e limites.

Os principais módulos são `rodovia/classic_stage4.py`, `rodovia/yolo_stage6.py`, `rodovia/roi.py`, `rodovia/counting.py`, `rodovia/classify.py`, `rodovia/manual_annotation.py`, `rodovia/evaluate.py`, `rodovia/consolidated_evaluation.py`, `rodovia/batch_evaluate.py`, `rodovia/calibration.py` e `rodovia/speed.py`. `main.py --help` lista os comandos.

## Experimentos e conferência

Na câmera 32 os dois métodos atingiram 12 TP, 0 FP e 0 FN na gravação de 12 carros. Na câmera 34, a referência contém 19 carros, 6 motos e 9 caminhões; na v3 uniforme, YOLO obteve 20/7/14 e MOG2 24/15/10 (TP/FP/FN). A avaliação é de eventos de cruzamento; seus números não são uma avaliação genérica por quadro. A amostra é pequena e as condições variam entre câmeras.

Na câmera 34, os CSVs dos dois sentidos são reunidos por detector. A v2 é a associação temporal original; a v3 uniforme usa a confirmação visual de M033 e M034 e tolerância de 0,5 s; a v3 auditada adiciona somente a exceção para M033–MOG2 ID 377, com 0,5972 s. As correções são posteriores à associação inicial e não há reotimização. Revise `*_ambiguidades.csv` e `*_associacoes.csv`: ainda existem candidatos sem confirmação. Os eventos duplicados candidatos dos IDs 173 e 371 não foram removidos e suas ocorrências sem par contam como FP.

## Reproduzir os relatórios

Prepare o ambiente conforme a [instalação no README](README.md#instalação). Para reproduzir **as métricas**, não é necessário executar detectores nem obter os vídeos: são necessários o CSV manual revisado, timestamps, os quatro CSVs de eventos por sentido e os arquivos de correções v3, além do código. As versões históricas dos artefatos e metadados devem ser preservadas no Git após revisão. A auditoria exercitou os CSVs locais; não foi testada uma instalação em clone limpo. Os prefixos dos exemplos abaixo devem estar livres: se já existirem arquivos com esses nomes, escolha outros prefixos novos para preservar os relatórios anteriores.

```bash
.venv/bin/python main.py avaliar-eventos-consolidados \
  --manual data/annotations/cam34_manual_revisado.csv \
  --tempos data/clips/cam34_20261118_111459_tempos.csv \
  --metodo yolo results/cam34_yolo_negativo_positivo_eventos.csv \
  --metodo yolo results/cam34_yolo_positivo_negativo_eventos.csv \
  --metodo classico results/cam34_classico_negativo_positivo_eventos.csv \
  --metodo classico results/cam34_classico_positivo_negativo_eventos.csv \
  --tolerancia 0.5 --correcoes results/cam34_avaliacao_consolidada_v3_uniforme_correcoes.json \
  --saida results/cam34_repro_uniforme
```

Para reproduzir a análise auditada, use os mesmos argumentos, substituindo o arquivo de correções por `results/cam34_avaliacao_consolidada_v3_auditada_correcoes.json` e a saída por `results/cam34_repro_auditada`. A v2 pode ser regenerada com os mesmos eventos e sem `--correcoes`, usando outro prefixo; a implementação atual pode incluir campos adicionais em relação ao relatório histórico.

Para a câmera 32:

```bash
.venv/bin/python main.py avaliar-eventos --manual data/annotations/cam32_manual.csv \
  --tempos data/clips/cam32_20261115_084329_tempos.csv \
  --metodo classico results/cam32_velocidade_classico_trechos_eventos.csv \
  --metodo yolo results/cam32_velocidade_yolo_trechos_eventos.csv \
  --tolerancia 0.5 --saida results/cam32_repro_avaliacao
.venv/bin/python -m unittest discover -s tests
```

Os CSVs de trajetórias da câmera 34 e resumos de ambos os detectores também foram preservados para auditar e repetir contagens, sem nova inferência. Para revisão visual ou nova inferência, obtenha os vídeos originais por canal apropriado; eles não são incluídos no Git. SHA-256: câmera 32 `ebb1e45ff5a09f16779f50e028af55d0cf8ee22dec19908a2b29ed8ef2a347c9`; câmera 34 `74df168d800fc7434db5a02d0a4fab94a5e3cb30657ae2d9ba18bb73e622550e`. Os pesos locais usados na inspeção tinham SHA-256 `0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1`; não estão no Git. O resumo YOLO da câmera 34 registra `yolo11n.pt`, confiança 0,15 e `imgsz` 640; seu aviso sobre ausência de contagem é histórico da etapa de detecção, não descreve a avaliação posterior.

## Vídeos existentes para demonstração local

Não são versionados nem foram duplicados. Os vídeos de contagem dos dois sentidos da câmera 34 são execuções separadas; não representam por si só uma contagem simultânea consolidada.

| Gravação ou vídeo local | Conteúdo |
|---|---|
| `data/clips/cam32_20261115_084329.mp4` | Original da câmera 32 |
| `results/cam32_contagem_votacao_temporal.mp4` | Clássico, contagem e votação temporal |
| `results/cam32_contagem_yolo.mp4` | YOLO, contagem |
| `results/cam32_velocidade_classico_trechos_video.mp4`, `results/cam32_velocidade_yolo_trechos_video.mp4` | Velocidade experimental, não validada |
| `data/clips/cam34_20261118_111459.mp4` | Original da câmera 34 |
| `results/cam34_classico.mp4`, `results/cam34_yolo.mp4` | Detecção e rastreamento |
| `results/cam34_classico_negativo_positivo.mp4`, `results/cam34_classico_positivo_negativo.mp4` | Contagem clássica por sentido |
| `results/cam34_yolo_negativo_positivo.mp4`, `results/cam34_yolo_positivo_negativo.mp4` | Contagem YOLO por sentido |

Existem versões intermediárias da câmera 32 e gravações/vídeos das câmeras 15 e 33 no ambiente local; não são evidência dos dois experimentos finais acima. As pranchas `results/cam34_auditoria_visual/` podem ser regeneradas com `python scripts/auditoria_cam34.py` após usar outro nome ou remover apenas a própria saída gerada; o diretório existente não é sobrescrito.

## Pontos para revisão

1. Confirmar a descrição da associação temporal, os casos restantes ambíguos e a separação explícita entre protocolos uniforme e auditado.
2. Conferir a classificação manual e a representatividade das duas gravações; não extrapolar o F1 para outras condições.
3. Rever a dependência de perspectiva e os indeterminados da classificação clássica; discutir qualquer treinamento futuro sem atribuí-lo ao trabalho já feito.
4. Apresentar velocidade apenas como funcionalidade experimental. A câmera 32 tem cobertura limitada, instabilidade geométrica e nenhuma medição real independente; a 34 não tem calibração validada.
5. Antes de publicar, revisar arquivos novos, configurações e artefatos; vídeos, pesos e ambiente virtual devem permanecer fora do Git. Backups, capturas avulsas e arquivos da câmera 15/33 não devem entrar automaticamente na proposta dos resultados finais.
