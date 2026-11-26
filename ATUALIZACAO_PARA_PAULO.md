# Atualização para Paulo

Consolidação de 26/11/2026. Este documento descreve o código e os artefatos conferidos no ambiente Linux do projeto. O escopo acordado é um protótipo **offline para MP4**. Windows, transmissão ao vivo e treinamento próprio não são pendências desta entrega.

## A. Resumo do que foi desenvolvido

A base já executava MOG2, morfologia e contornos com rastreamento por centroide, além de YOLO11 com pesos COCO pré-treinados e ByteTrack. Também já existiam ROI, classificação heurística, votação temporal, contagem por linha, anotação manual e avaliação de eventos. Esses componentes foram reutilizados; detectores e rastreadores não foram reescritos.

As adições consolidadas nesta entrega são:

1. **Velocidade entre duas linhas:** `rodovia.two_line_speed` lê trajetórias e timestamps reais, identifica dois cruzamentos válidos do mesmo ID e calcula uma estimativa exploratória. Registra cruzamentos, estimativas e rejeições em CSV/JSON, sem usar a homografia anterior.
2. **Visualizações individuais:** desenham as duas linhas, caixas, IDs, classes disponíveis e velocidade somente após a confirmação do segundo cruzamento, com aviso explícito de não validação.
3. **Comparação lado a lado:** `rodovia.compare_two_line` compõe os demonstrativos alinhados, MOG2 à esquerda e YOLO à direita, preservando seu conteúdo.
4. **Reprodução pelos timestamps:** `--tempo-real` retém o último quadro disponível nas lacunas. Não cria posições, detecções ou movimento intermediários. Os dois painéis repetem o mesmo índice original.
5. **Processamento integrado:** `rodovia.processar` parte do MP4 bruto, executa cada detector/rastreador uma vez e usa os CSVs recém-gerados para contagem e velocidade disponível. Produz resumo e vídeo anotado por método.
6. **Comparação integrada:** `rodovia.comparar` lê uma execução do `processar` ou os dois vídeos anotados e os timestamps explicitamente. Reutiliza o compositor e funciona para as câmeras 32 e 34, sem repetir inferência.
7. **Testes:** quatro arquivos novos cobrem os estágios adicionados e as integrações. A suíte completa executada nesta consolidação passou com **101 testes**. Os números 77, 81, 83 e 95 nos registros anteriores correspondem a etapas históricas.

A modificação nos estágios antigos foi a aceitação de `times_path` opcional para timestamps explícitos. A descoberta automática do arquivo ao lado do vídeo continua disponível aos chamadores anteriores.

## B. Câmera 32

Entrada: `data/clips/cam32_20261115_084329.mp4`, 661 quadros, 704 × 480. O CSV `data/clips/cam32_20261115_084329_tempos.csv` registra 30,0163 s entre o primeiro e o último quadro, com intervalos próximos de 40 e 80 ms. O MP4 nominal de 25 FPS reproduz esses quadros em 26,44 s quando não há ajuste temporal.

A hipótese do estimador é `velocidade_kmh = 3.6 * 17.05 / delta_t_s`:

| Linha | Segmento em pixels | Referência física no vídeo |
|---|---|---|
| L1, próxima / amarela | (200, 228) → (386, 274) | (274, 246) |
| L2, distante / azul | (371, 157) → (480, 184) | (419, 169) |

A leitura de aproximadamente **17,05 m** foi obtida no Google Earth entre pontas de marcas da divisória. Ela não estabelece de forma confiável o percurso entre as seções em ambas as faixas. A orientação transversal não foi validada. Não há precisão centimétrica, percentual de incerteza espacial conhecido ou referência independente de velocidade real.

O centro inferior da caixa é usado de forma consistente; o cruzamento deve ocorrer dentro do segmento finito. A interpolação do instante ocorre entre observações consecutivas válidas. Um quadro ausente na trajetória ou lacuna superior a 0,10 s interrompe o trecho; IDs diferentes não são unidos. Só o primeiro cruzamento confirmado por linha/ID é considerado. Não são aplicados filtros para tornar as velocidades aparentemente plausíveis.

Os valores são identificados como **`VELOCIDADE_EXPLORATORIA_NAO_VALIDADA`**. Não são medições físicas verificadas nem uma validação da homografia antiga.

| Execução | MOG2 | YOLO | Fonte local |
|---|---:|---:|---|
| Primeiro experimento de duas linhas sobre trajetórias existentes | 11 velocidades | 12 velocidades | `results/cam32_duas_linhas_classico_resumo.json` e `results/cam32_duas_linhas_yolo_resumo.json` |
| Nova inferência integrada desde o MP4 | 11 velocidades | 11 velocidades | `results/processar_cam32_integrado/resumo.json` |

Na execução integrada, o CSV `results/processar_cam32_integrado/yolo/velocidade_resultados.csv` registra o ID 21 como `REJEITADA`, motivo `interrupcao_entre_linhas`. Esse é o motivo registrado para a diferença; não se deve presumir identidade entre IDs de execuções diferentes nem substituir os resultados anteriores. Versões e ambiente podem alterar a inferência e as trajetórias.

A execução integrada tem 661 quadros por método, 22 IDs MOG2 e 12 IDs YOLO. Ambos produziram 12 eventos de linha. Classes dos eventos: MOG2, 7 carros e 5 indeterminados; YOLO, 12 carros. Esses totais não são uma nova avaliação manual.

Vídeo final local: `results/cam32_comparacao_integrada_tempo_real.mp4`, **752 quadros, 1408 × 528, 25 FPS e 30,08 s**. Todos os 661 índices originais são representados. A diferença para 30,0163 s decorre da grade de saída e da exposição do último quadro; nenhum evento é antecipado pelo ajuste. As velocidades continuam aparecendo somente a partir do quadro que confirma o segundo cruzamento.

## C. Câmera 34

Entrada: `data/clips/cam34_20261118_111459.mp4`, 2.413 quadros, 1280 × 1024. Os timestamps em `data/clips/cam34_20261118_111459_tempos.csv` abrangem **120,0327 s**; o FPS nominal de 30 não representa sozinho esse intervalo.

A execução em `results/processar_cam34/resumo.json` contém:

| Método | IDs observados | Eventos automáticos | Classes nos eventos | Velocidades |
|---|---:|---:|---|---:|
| MOG2 | 385 | 39 | 7 carros, 5 motos, 27 indeterminados | 0 |
| YOLO | 128 | 27 | 18 carros, 4 caminhões, 1 ônibus, 4 indeterminados | 0 |

Os dois sentidos são contados separadamente: MOG2, 21 positivo-negativo e 18 negativo-positivo; YOLO, 15 e 12, respectivamente. Um ID pode produzir evento em ambos os sentidos. IDs não representam necessariamente veículos únicos.

Não há calibração adequada para velocidade nesta câmera. A distância e a geometria da câmera 32 não são usadas. A visualização informa velocidade indisponível.

Vídeo final local: `results/cam34_comparacao_integrada_tempo_real_60fps.mp4`, **7.203 quadros, 2560 × 1072, 60 FPS e aproximadamente 120,05 s**. A grade foi elevada para 60 FPS para representar todos os 2.413 quadros originais, inclusive intervalos ligeiramente menores que 1/30 s. São repetições de quadros, não interpolação de movimento. Para a apresentação, escolher esta versão; a versão intermediária sem `_60fps` permanece local e não é a selecionada.

Os 39 e 27 eventos integrados **não constituem uma nova avaliação de precisão**. A coincidência com os totais históricos não prova que as trajetórias ou associações sejam iguais. A avaliação principal continua sendo a **v3 uniforme** descrita a seguir.

## D. Resultados quantitativos

Os valores abaixo foram consultados nos arquivos históricos, sem recalcular ou substituir métricas:

- [Câmera 32 — relatório](results/cam32_avaliacao_relatorio.json) e [métricas](results/cam32_avaliacao_metricas.csv).
- [Câmera 34 — v3 uniforme](results/cam34_avaliacao_consolidada_v3_uniforme_relatorio.json) e [métricas](results/cam34_avaliacao_consolidada_v3_uniforme_metricas.csv).
- [Câmera 34 — v3 auditada](results/cam34_avaliacao_consolidada_v3_auditada_relatorio.json) e [métricas](results/cam34_avaliacao_consolidada_v3_auditada_metricas.csv).
- [Resultados finais e matrizes](RESULTADOS_FINAIS.md) e [notas dos protocolos](results/cam34_avaliacao_consolidada_v3_notas.md).

A referência manual (ground truth) contém **12 carros na câmera 32** e **34 veículos na câmera 34: 19 carros, 6 motos e 9 caminhões**. Não há ônibus manual nesta amostra. Os arquivos são `data/annotations/cam32_manual.csv` e `data/annotations/cam34_manual_revisado.csv`.

TP é um evento automático associado a uma referência manual; FP é uma previsão sem par; FN é uma referência sem par. A associação é temporal, um a um, inicialmente maximizando pares e minimizando a soma das diferenças de tempo. A tolerância uniforme é 0,5 s. Na câmera 34 há correções de identidade confirmadas visualmente, aplicadas sem reotimização posterior. Essas métricas avaliam eventos de cruzamento, não detecção em todos os quadros.

| Câmera / protocolo | Método | Eventos previstos | TP | FP | FN | Precisão | Recall | F1 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 32 | MOG2 | 12 | 12 | 0 | 0 | 100% | 100% | 1,000 |
| 32 | YOLO | 12 | 12 | 0 | 0 | 100% | 100% | 1,000 |
| 34, v3 uniforme | MOG2 | 39 | 24 | 15 | 10 | 61,5% | 70,6% | 0,658 |
| 34, v3 uniforme | YOLO | 27 | 20 | 7 | 14 | 74,1% | 58,8% | 0,656 |

Na câmera 32, a classificação é determinada em 7/12 pares MOG2 (carro; 5 indeterminados) e 12/12 YOLO (carro). Na câmera 34 v3 uniforme, há classe conhecida em **9/24 pares MOG2 (37,5%)** e **19/20 YOLO (95%)**. São 15 e 1 previsões indeterminadas nos pares, respectivamente. As matrizes consideram classes conhecidas; indeterminado não é automaticamente acerto ou erro. A cobertura não é acurácia. Não há motos manuais associadas ao YOLO no protocolo principal; a linha zerada não comprova desempenho de classificação para todas as motos reais.

A análise **v3 auditada** admite somente a associação M033–MOG2 ID 377 com diferença de **0,5972 s**, superior à janela de 0,5 s. Nela, MOG2 tem TP/FP/FN = **25/14/9**, precisão 64,1%, recall 73,5% e F1 0,685; YOLO permanece 20/7/14. Essa exceção é análise de sensibilidade, não resultado do protocolo uniforme. Na v3 uniforme, M033 é FN e o evento 377 é FP. A v2 anterior também tem 25/14/9 no clássico, mas continha associações de identidade posteriormente corrigidas.

Há candidatos ambíguos remanescentes: quatro anotações YOLO e nove clássicas, segundo os relatórios. Ocorrências dos IDs clássicos 173 e 371 nos dois sentidos não foram eliminadas automaticamente; as sem par permanecem FP.

As coberturas antigas de velocidade por homografia (4/12 eventos MOG2 e 2/12 YOLO) pertencem a outro experimento. Não são as 11/12 ou 11/11 estimativas de duas linhas por ID. Nenhuma dessas contagens mede precisão de velocidade.

## E. Como executar

Execute na raiz do repositório Linux. Instalação:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

As dependências e as versões locais conferidas estão no [README](README.md#instalação). O arquivo de dependências não fixa versões e não foi validada uma instalação limpa nesta consolidação. Para inferência, disponibilize os dois MP4 nos caminhos das seções B/C e `yolo11n.pt` na raiz. Configurações e timestamps já estão versionados. Hashes SHA-256 conferidos:

```text
cam32_20261115_084329.mp4
  ebb1e45ff5a09f16779f50e028af55d0cf8ee22dec19908a2b29ed8ef2a347c9
cam34_20261118_111459.mp4
  74df168d800fc7434db5a02d0a4fab94a5e3cb30657ae2d9ba18bb73e622550e
yolo11n.pt
  0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1
```

Testes (com `yolo11n.pt` disponível: a pré-validação exige sua existência também em alguns testes com inferência simulada):

```bash
.venv/bin/python -m unittest discover -s tests -v
```

Processar desde os MP4, criando saídas novas:

```bash
.venv/bin/python -m rodovia.processar \
  --video data/clips/cam32_20261115_084329.mp4 --camera 32 --metodo ambos \
  --tempos data/clips/cam32_20261115_084329_tempos.csv \
  --saida results/processar_cam32_repro

.venv/bin/python -m rodovia.processar \
  --video data/clips/cam34_20261118_111459.mp4 --camera 34 --metodo ambos \
  --tempos data/clips/cam34_20261118_111459_tempos.csv \
  --saida results/processar_cam34_repro
```

Gerar as comparações dessas novas execuções:

```bash
.venv/bin/python -m rodovia.comparar \
  --resultados results/processar_cam32_repro --tempo-real \
  --saida results/cam32_comparacao_integrada_tempo_real_repro.mp4

.venv/bin/python -m rodovia.comparar \
  --resultados results/processar_cam34_repro --tempo-real \
  --saida results/cam34_comparacao_integrada_tempo_real_repro.mp4
```

As execuções reais anteriores utilizaram a mesma interface, com saídas `results/processar_cam32_integrado` e `results/processar_cam34`; seus resumos registram `CONCLUIDO`. Para comparar essas saídas existentes, substitua apenas `--resultados` pelos respectivos diretórios e mantenha um nome de saída novo. Os exemplos com `_repro` preservam os artefatos anteriores. Se já houver uma reprodução, escolha outros nomes.

Nesta consolidação foram executados novamente a suíte e os `--help`, além da conferência dos argumentos dos exemplos e dos artefatos das execuções anteriores. Não foi repetida a inferência integral nos MP4 nem recalculada a avaliação histórica. Os testes exercitam a geração em vídeos de teste; os vídeos reais já haviam sido gerados e conferidos nas etapas anteriores.

`processar` aceita `--metodo classico`, `yolo` ou `ambos`, e `--dispositivo cpu` ou `0` para Ultralytics. Sem timestamps reais, registra uso de tempo nominal e desabilita velocidade. `comparar` exige timestamps reais; a comparação ajustada não é acionada automaticamente pelo processamento.

Os resumos integrados guardam caminhos absolutos. Se os resultados forem compartilhados em outro diretório, use os argumentos explícitos `--classico`, `--yolo` e `--tempos` do comparador com os caminhos locais corretos. O comparador depende do cabeçalho desenhado pelo `processar`; não sincroniza vídeos arbitrários.

Em cada execução, `resumo.json` registra comando, configurações, hashes e totais. Cada método gera `deteccao_tracks.csv`, `contagem_eventos.csv`, `anotado.mp4` e os intermediários de detecção. Na câmera 32 com timestamps também gera `velocidade_resultados.csv`, `velocidade_cruzamentos.csv` e `velocidade_resumo.json`. Os nomes completos dos artefatos estão em [PROCESSAR_MP4.txt](PROCESSAR_MP4.txt).

## F. Arquivos criados e modificados

| Arquivo | Responsabilidade / alteração |
|---|---|
| `rodovia/two_line_speed.py` | Novo estimador independente de duas linhas; CSVs, rejeições, resumo e vídeo individual |
| `rodovia/compare_two_line.py` | Novo compositor compartilhado, checagem temporal, repetição causal e validação do MP4 |
| `rodovia/processar.py` | Novo orquestrador desde o MP4, contagem e renderização integrada |
| `rodovia/comparar.py` | Nova CLI geral para resultados integrados das câmeras 32 e 34 |
| `rodovia/classic_stage4.py` | `load_frame_times` e `run` recebem `times_path` opcional |
| `rodovia/yolo_stage6.py` | `run` recebe e repassa `times_path` ao leitor compartilhado |
| `tests/test_two_line_speed.py` | Cruzamentos, sentidos, interpolação, tempos reais, interrupções, rejeições, deduplicação e preservação |
| `tests/test_compare_two_line.py` | Composição, alinhamento, duração, repetição e causalidade |
| `tests/test_processar.py` | CLI, configurações, ordem dos estágios, câmeras, saídas, falhas e eventos no vídeo |
| `tests/test_comparar.py` | Diretório/entradas explícitas, cabeçalhos, quadros, FPS e preservação |
| `README.md` | Reescrito para o fluxo offline atual e os comandos realmente existentes |
| `ATUALIZACAO_PARA_PAULO.md` | Este documento de passagem |
| `DUAS_LINHAS_CAM32.md` | Detalhes do primeiro experimento, geometria, políticas e limitações |
| `PROCESSAR_MP4.txt` | Parâmetros, artefatos e execuções integradas; atualizado para apontar o comparador geral |
| `COMPARACAO_CAM32.txt`, `COMPARACAO_CAM32_TEMPO_REAL.txt` | Registros operacionais das comparações iniciais, anteriores à integração |

As contagens de testes e resultados nos documentos operacionais históricos referem-se às respectivas etapas. O README e este documento descrevem a entrega atual. `RESULTADOS_FINAIS.md`, `REVISAO_PAULO.md` e os relatórios quantitativos anteriores foram preservados.

As ROIs, linhas, timestamps, anotações e CSVs históricos necessários já estavam no Git. Não foi necessário adicionar configurações experimentais das câmeras 15/33, capturas avulsas ou backups. Os novos diretórios integrados e vídeos comparativos continuam locais e podem ser regenerados com as entradas disponíveis.

## G. Limitações do trabalho

- **Velocidade:** câmera 32 exploratória, sem validação física da distância por faixa, orientação das linhas ou velocidade. Câmera 34 sem velocidade calibrada. Perspectiva, curvatura, variações das caixas e deslocamento lateral afetam o percurso inferido.
- **Tempo:** timestamps representam os quadros capturados, com lacunas e limitações do relógio de captura. Interpolar o instante do cruzamento não recupera observações perdidas. A repetição para apresentação tem discretização e exposição final; não torna os resultados metrologicamente válidos.
- **Classes:** a heurística clássica depende da geometria na imagem, admite indeterminados e não tem a capacidade de classes do YOLO. A avaliação de classe é condicionada aos eventos pareados com rótulos conhecidos.
- **Amostra e associações:** apenas duas gravações; o F1 de 1,000 da câmera 32 não é desempenho geral. Oclusão, fragmentação/junção de trajetórias e associações temporais ambíguas limitam as conclusões. Não se deve equiparar IDs, eventos e veículos físicos.
- **Ambiente e execução:** dependências sem versões fixas; novas inferências podem mudar IDs e totais. Os testes não exigem pesos reais para todos os cenários de integração. Falhas deixam diretórios parciais, sem retomada automática. O MP4 usa `mp4v`, sem trilha de áudio; conferir player e legibilidade em resolução nativa.
- **Escopo:** processamento offline de MP4 em Linux e modelos pré-treinados. Não houve treinamento próprio. Ausência de transmissão ao vivo e suporte Windows é decisão de escopo, não defeito pendente.

## H. O que ainda falta para a entrega

1. Revisar e finalizar o relatório acadêmico, usando a v3 uniforme como resultado principal e explicitando o caráter exploratório da velocidade.
2. Preparar os slides, distinguindo método, avaliação manual e demonstração do pipeline.
3. Selecionar os dois comparativos finais indicados nas seções B/C e os individuais que forem úteis, sem misturar versões intermediárias.
4. Conferir a reprodução do projeto e dos vídeos no ambiente de apresentação, com os MP4 e pesos corretos disponíveis.
5. Revisar a organização do repositório com Paulo e definir o pacote separado de arquivos grandes.

Não são necessários novos algoritmos, treinamento, novas câmeras ou calibrações para fechar o escopo acordado.

## I. Orientações para Paulo

O código funcional e os testes foram versionados no commit `1843f50` (`feat: integrate offline processing and timestamp-aligned comparisons`), separados da atualização do README e desta passagem de trabalho. Isso permite revisar as implementações sem misturar as alterações editoriais. As modificações anteriores foram preservadas, inclusive arquivos que permaneceram locais.

A documentação auxiliar poderá ser reorganizada ou removida depois da revisão. `AUDITORIA_PRE_COMMIT.md` é um registro antigo que permanece local; não descreve o estado Git atual. `CONTEXTO_ATUAL.md`, `REVISAO_PAULO.md` e outros textos de etapas anteriores devem ser lidos no contexto histórico, especialmente suas descrições de homografia e de pendências então existentes. O ponto de entrada atual é o README.

**Não substituir automaticamente resultados históricos por novas execuções.** As métricas publicadas dependem das anotações, eventos, timestamps, correções e protocolo correspondentes. Saídas do pipeline não são avaliações de precisão. Manter também a separação entre v3 uniforme e análise auditada com exceção temporal.

Vídeos MP4, pesos, ambiente virtual, caches, resultados novos completos, backups e capturas experimentais permanecem fora do Git. Compartilhar os arquivos grandes separadamente com a equipe; os hashes acima permitem conferir as entradas. A ausência dos resultados integrados em um clone não significa ausência do código: eles devem ser gerados após obter as entradas.

Antes de remover qualquer arquivo, conferir imports, caminhos de configurações, comandos documentados e referências dos relatórios. Preservar os timestamps e as anotações necessários à reprodução. As alterações desta consolidação não modificam detectores, rastreadores, calibrações ou métricas históricas.
