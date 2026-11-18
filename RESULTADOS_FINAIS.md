# Resultados finais dos experimentos

## Escopo e método

Foram avaliadas duas gravações do DER-SP com referência manual por veículo no cruzamento de uma linha. O método clássico combina MOG2, operações morfológicas, contornos, rastreamento por centroide e classificação geométrica heurística com votação temporal. O método moderno usa YOLO11 com pesos pré-treinados COCO e ByteTrack; não houve treinamento supervisionado com recortes manuais. IDs dos rastreadores não são contagens de veículos.

Para cada detector, associam-se eventos automáticos e manuais por tempo, um a um. A associação inicial maximiza a quantidade de pares e depois minimiza a soma das diferenças absolutas. A tolerância utilizada foi de 0,5 s; não é um limite validado externamente. TP é um evento associado, FP uma previsão sem par e FN uma referência sem par. A histerese pode deslocar o momento automático em relação à anotação visual.

As métricas são de **eventos de cruzamento**, não uma avaliação geral de detecção em todos os quadros. Para classes, a matriz refere-se apenas a eventos associados com ambas as classes conhecidas; previsões indeterminadas são contadas à parte. As métricas condicionadas a esses pares não são recall global por classe. Cobertura de classificação é a proporção de eventos associados com previsão conhecida.

## Contagem

| Câmera | Referência manual | Método | Previstos | TP | FP | FN | Precisão | Recall | F1 |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| 32 | 12 carros | YOLO11 + ByteTrack | 12 | 12 | 0 | 0 | 100% | 100% | 1,000 |
| 32 | 12 carros | MOG2 + centroide | 12 | 12 | 0 | 0 | 100% | 100% | 1,000 |
| 34, v3 uniforme | 19 carros, 6 motos, 9 caminhões | YOLO11 + ByteTrack | 27 | 20 | 7 | 14 | 74,1% | 58,8% | 0,656 |
| 34, v3 uniforme | Mesma referência | MOG2 + centroide | 39 | 24 | 15 | 10 | 61,5% | 70,6% | 0,658 |

A câmera 32 tem uma gravação com apenas 12 carros; o F1 observado não comprova desempenho geral. A câmera 34 também tem uma única gravação e amostra pequena, com condições próprias. Os dois sentidos da câmera 34 foram reunidos antes de associar os 34 eventos manuais, cuja direção não foi anotada.

## Classificação nos eventos associados

Na câmera 32, o YOLO classificou 12/12 eventos associados como carro; o clássico classificou 7/12 como carro e 5/12 como indeterminado. Coberturas: 100% e 58,3%, respectivamente.

Na câmera 34, v3 uniforme, as linhas são as classes manuais e as colunas, as previsões. As células indeterminadas são apresentadas para transparência e não são consideradas acerto ou erro na matriz de classes conhecidas do avaliador.

| Método | Referência | Carro | Moto | Ônibus | Caminhão | Indeterminado |
|---|---|---:|---:|---:|---:|---:|
| YOLO | Carro | 14 | 0 | 0 | 0 | 1 |
| YOLO | Moto | 0 | 0 | 0 | 0 | 0 |
| YOLO | Ônibus | 0 | 0 | 0 | 0 | 0 |
| YOLO | Caminhão | 1 | 0 | 1 | 3 | 0 |
| MOG2 | Carro | 5 | 0 | 0 | 0 | 11 |
| MOG2 | Moto | 0 | 3 | 0 | 0 | 0 |
| MOG2 | Ônibus | 0 | 0 | 0 | 0 | 0 |
| MOG2 | Caminhão | 1 | 0 | 0 | 0 | 4 |

O YOLO possui classe conhecida em 19/20 pares (95%); o clássico, em 9/24 (37,5%). Não há motos manuais associadas ao YOLO nessa avaliação, portanto a linha zerada não mede desempenho de classificação de motos para todos os veículos reais.

## Versões da avaliação da câmera 34

- **v2:** associação temporal inicial sem as correções de identidade de M033/M034; YOLO TP/FP/FN = 20/7/14 e MOG2 = 25/14/9. Os pares desses dois veículos foram identificados como trocados na auditoria.
- **v3 uniforme — principal:** correções de identidade confirmadas visualmente e janela rígida de 0,5 s. A associação inicial foi corrigida sem reotimização posterior; M033 fica FN no clássico e o evento ID 377 é FP, pois estão separados por 0,5972 s. Isto reduz a cardinalidade em relação à v2.
- **v3 auditada — análise de sensibilidade:** mesma correção, com exceção autorizada apenas para M033–ID 377. YOLO permanece 20/7/14; MOG2 passa a 25/14/9, com precisão 64,1%, recall 73,5% e F1 0,685. Não usar essa exceção como resultado do protocolo uniforme.

Os eventos clássicos dos IDs 173 e 371 aparecem nos dois sentidos; uma ocorrência de cada permanece como FP. Os relatórios registram quatro anotações YOLO e nove clássicas com ambiguidades ainda sem confirmação humana, conforme o critério de candidatos temporais; isso não equivale a uma revisão visual de todos os demais pares.

Fontes: [câmera 32](results/cam32_avaliacao_relatorio.json), [câmera 34 v2](results/cam34_avaliacao_consolidada_v2_relatorio.json), [v3 uniforme](results/cam34_avaliacao_consolidada_v3_uniforme_relatorio.json), [v3 auditada](results/cam34_avaliacao_consolidada_v3_auditada_relatorio.json) e [notas de reprodução](results/cam34_avaliacao_consolidada_v3_notas.md).

## Velocidade e limites

A implementação usa timestamps reais, centro inferior das caixas, homografia e múltiplas observações do mesmo ID; não conecta trajetórias diferentes. Na câmera 32, a homografia é experimental e não validada contra velocidade real. A cobertura dentro do polígono foi de 114/741 observações clássicas e 106/1109 YOLO; houve estimativa em 4/12 eventos clássicos e 2/12 YOLO. A cobertura não mede precisão. Os pontos de ajuste são concentrados e o leave-one-out registrado inclui erros de aproximadamente 12,99 m, 7,62 m e 6,05 m; não se deve apresentar os valores de velocidade como medições validadas.

O atraso até a primeira estimativa decorreu principalmente da entrada tardia na região calibrada. O padrão continua sendo um par temporal válido, com qualidade preliminar para menos de três pares; dispersão não é apresentada como zero quando insuficiente. Pares com observações compartilhadas não são independentes. O estudo de mínimos de 1, 2, 3 e 5 pares está em `results/estudo_pares_cam32/`; maior número de pares não garante maior precisão.

Na câmera 34 não há homografia métrica validada nem resultado quantitativo de velocidade. As referências orbital e de vídeo não forneceram correspondências suficientes. As diferenças entre os dois métodos também não constituem referência externa de velocidade.

Outras limitações incluem oclusão, caixas parciais, fragmentação ou junção de IDs, dependência de perspectiva da heurística, mudanças de câmera e marcações e ambiguidades de associação. O estudo não possui validação independente de velocidade nem amostra suficiente para generalizar resultados entre condições de tráfego.
