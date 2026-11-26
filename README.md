# Análise de veículos em rodovia

Protótipo acadêmico de Visão Computacional para comparar dois métodos em gravações das câmeras 32 e 34 do DER-SP. O fluxo de apresentação é **offline, a partir de MP4**, em Linux; transmissão ao vivo, compatibilidade com Windows e treinamento próprio estão fora do escopo definido pela equipe.

- **MOG2 + centroide:** subtração de fundo, morfologia, contornos, rastreamento por centroide e classificação geométrica heurística. A classificação pode retornar carro, moto ou indeterminado; não distingue ônibus e caminhão com a capacidade do YOLO.
- **YOLO11 + ByteTrack:** detecção com pesos COCO pré-treinados e rastreamento, com classes carro, moto, ônibus e caminhão.

Ambos aplicam a ROI da câmera, produzem trajetórias, classificam por votação temporal e contam eventos de cruzamento de uma linha. IDs de rastreamento e eventos automáticos não equivalem a veículos corretamente identificados. O vídeo anotado mostra caixas, IDs, classes disponíveis, linha, contagem acumulada e sentido após confirmação.

A passagem de trabalho está em [ATUALIZACAO_PARA_PAULO.md](ATUALIZACAO_PARA_PAULO.md). As métricas históricas estão em [RESULTADOS_FINAIS.md](RESULTADOS_FINAIS.md), com protocolos de reprodução em [REVISAO_PAULO.md](REVISAO_PAULO.md). Esses documentos históricos também descrevem a homografia anterior; a velocidade do pipeline atual usa o experimento de duas linhas descrito abaixo.

## Instalação

Na raiz do repositório, em Linux, com Python 3, suporte a `venv` e `pip`:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m rodovia.processar --help
.venv/bin/python -m rodovia.comparar --help
```

Dependências declaradas: NumPy, OpenCV, Ultralytics e Pillow. O Ultralytics utiliza PyTorch; GPU não é obrigatória e `--dispositivo cpu` seleciona CPU no processamento YOLO. O OpenCV deve conseguir ler MP4 e gravar com o codec `mp4v`. No ambiente de apresentação, confira também a reprodução dos vídeos no player escolhido.

O `requirements.txt` não fixa versões. Na validação de 26/11/2026, o ambiente local tinha Python 3.14.4, NumPy 2.5.4, opencv-python 5.0.0.93, Ultralytics 8.4.214 e Pillow 13.0.0. Isso não comprova as versões das inferências históricas nem uma instalação em clone limpo. A reprodução em outro ambiente pode alterar trajetórias e IDs.

## Entradas necessárias

Obtenha os MP4 originais e os pesos separadamente com a equipe. Eles **não estão no Git**. Os timestamps, as ROIs e as linhas destas câmeras já estão versionados.

| Câmera | MP4 local | Timestamps versionados | Resolução / quadros |
|---|---|---|---|
| 32 | `data/clips/cam32_20261115_084329.mp4` | `data/clips/cam32_20261115_084329_tempos.csv` | 704 × 480 / 661 |
| 34 | `data/clips/cam34_20261118_111459.mp4` | `data/clips/cam34_20261118_111459_tempos.csv` | 1280 × 1024 / 2.413 |

Para `--metodo yolo` ou `ambos`, coloque `yolo11n.pt` na raiz do projeto. O orquestrador exige os pesos locais e não inicia seu download. Os hashes das entradas conferidas estão no documento para Paulo.

As configurações são `config/mascaras/cam32.json`, `cam32_linha.json`, `cam34.json` e `cam34_linha.json`. Valem para o enquadramento original: resolução igual não garante que outra gravação mantenha a mesma geometria.

## Processar os vídeos

Execute na raiz do projeto. Os exemplos usam diretórios novos; se já existirem, escolha outro nome. O comando recusa sobrescrita, mesmo de diretório vazio.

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

`--metodo` aceita `classico`, `yolo` ou `ambos` (padrão). `--dispositivo cpu` ou `--dispositivo 0` controla o dispositivo Ultralytics; omitido, usa a seleção da biblioteca. Cada detector é executado uma vez por método. Contagem e velocidade reutilizam as trajetórias geradas nessa execução; a renderização relê o vídeo sem refazer inferência.

Cada diretório contém `resumo.json` e subdiretórios `classico/` e/ou `yolo/`:

- `deteccao.mp4`, `deteccao_tracks.csv`, `deteccao_resumo.json`: saída do estágio de detecção/rastreamento.
- `contagem_eventos.csv`: eventos automáticos de cruzamento.
- `anotado.mp4`: visualização integrada.
- Na câmera 32 com timestamps reais: `velocidade_resultados.csv`, `velocidade_cruzamentos.csv` e `velocidade_resumo.json`.

O resumo registra comando, entradas e hashes, configurações, quadros, IDs, eventos por sentido, classes, velocidades e avisos. **Não calcula precisão, recall ou F1.** Na câmera 32 é contado o sentido negativo-positivo; na 34 são usados dois contadores independentes. Um ID pode gerar eventos nos dois sentidos.

`--tempos` tem prioridade; sem ele, procura-se `<nome_do_video>_tempos.csv`. O CSV deve ter `quadro,tempo_s`, índices consecutivos desde zero e tempos crescentes, um por quadro. Sem timestamps reais, o processamento informa o uso de tempo nominal do MP4 e desabilita velocidade. Um caminho explicitamente inválido gera erro. Falhas após o início mantêm os artefatos parciais e registram `FALHOU`; escolha outro diretório ao repetir.

## Comparar os métodos e reproduzir o tempo da captura

O comparador usa os vídeos anotados do `processar`; não executa detectores. MOG2 fica à esquerda e YOLO à direita, preservando as informações desenhadas e a resolução de cada painel.

Após os dois processamentos acima:

```bash
.venv/bin/python -m rodovia.comparar \
  --resultados results/processar_cam32_repro --tempo-real \
  --saida results/cam32_comparacao_integrada_tempo_real_repro.mp4

.venv/bin/python -m rodovia.comparar \
  --resultados results/processar_cam34_repro --tempo-real \
  --saida results/cam34_comparacao_integrada_tempo_real_repro.mp4
```

`--resultados` exige execução concluída com ambos os métodos e timestamps reais disponíveis. Alternativamente, forneça `--classico <anotado.mp4> --yolo <anotado.mp4> --tempos <CSV>`, além de `--saida` e, se desejado, `--tempo-real`. Essa alternativa é útil ao mover resultados entre computadores: os resumos do `processar` guardam caminhos absolutos da execução original. As entradas devem ser vídeos do `processar`, não vídeos arbitrários.

Os painéis são conferidos pelo índice e timestamp desenhados. Com `--tempo-real`, a saída usa FPS constante e retém o último quadro disponível nas lacunas. Não interpola movimento nem inventa detecções; pode aumentar o FPS de saída para representar todos os quadros originais. Gera também um JSON com hashes, mapeamento dos quadros e validação por decodificação completa.

Sem `--tempo-real`, um quadro original vira um quadro de saída e o FPS nominal pode comprimir o tempo transcorrido. Isso também ocorre nos vídeos individuais. Na câmera 32, 661 quadros a 25 FPS duram 26,44 s, enquanto os timestamps abrangem 30,0163 s. A comparação ajustada dura 30,08 s, incluindo a exposição do último quadro; não use a barra do player para recalcular velocidades.

## Velocidade exploratória

Na câmera 32, `rodovia.two_line_speed` estima `3.6 * 17.05 / delta_t_s` com timestamps reais e cruzamentos do centro inferior da caixa nas duas linhas finitas. Exige continuidade do mesmo ID, aceita ambos os sentidos, interpola o instante de cruzamento entre observações consecutivas válidas e registra rejeições. A velocidade aparece apenas após a confirmação do segundo cruzamento.

**17,05 m é uma hipótese aproximada**, baseada em uma leitura no Google Earth entre pontas de marcas na divisória. A orientação transversal das linhas e a distância percorrida em cada faixa não foram validadas. Os valores recebem `VELOCIDADE_EXPLORATORIA_NAO_VALIDADA`; não são medições reais verificadas, leituras de radar ou validação da homografia antiga. Não há percentual de incerteza espacial estabelecido. Detalhes em [DUAS_LINHAS_CAM32.md](DUAS_LINHAS_CAM32.md).

A câmera 34 não possui calibração adequada para velocidade e não utiliza a distância da câmera 32.

## Resultados e demonstrações disponíveis

Avaliação histórica de eventos, com referência manual:

| Câmera / protocolo | Método | Referências manuais | TP / FP / FN | F1 |
|---|---|---:|---|---:|
| 32 | MOG2 | 12 | 12 / 0 / 0 | 1,000 |
| 32 | YOLO | 12 | 12 / 0 / 0 | 1,000 |
| 34, v3 uniforme | MOG2 | 34 | 24 / 15 / 10 | 0,658 |
| 34, v3 uniforme | YOLO | 34 | 20 / 7 / 14 | 0,656 |

Na câmera 34, a avaliação principal usa tolerância de 0,5 s e correções de identidade confirmadas visualmente. A análise de sensibilidade com exceção de 0,5972 s é separada. Classes indeterminadas são registradas à parte; consulte as matrizes e limitações em [RESULTADOS_FINAIS.md](RESULTADOS_FINAIS.md).

As novas execuções em `results/processar_cam32_integrado/` e `results/processar_cam34/` não substituem essas avaliações. A primeira tem 12 eventos e 11 velocidades exploratórias por método; a segunda tem 39 eventos MOG2 e 27 YOLO, sem velocidade. No experimento anterior de duas linhas, foram 11 velocidades MOG2 e 12 YOLO.

Vídeos finais disponíveis **localmente**, para compartilhar separadamente:

| Vídeo | Resolução | Quadros / FPS | Duração |
|---|---|---|---|
| `results/cam32_comparacao_integrada_tempo_real.mp4` | 1408 × 528 | 752 / 25 | 30,08 s |
| `results/cam34_comparacao_integrada_tempo_real_60fps.mp4` | 2560 × 1072 | 7.203 / 60 | 120,05 s |

Os quatro vídeos individuais ficam em `classico/anotado.mp4` e `yolo/anotado.mp4` nos dois diretórios integrados. Os resultados dessas novas execuções são locais; os CSVs, anotações e relatórios históricos selecionados estão versionados em `results/` e `data/annotations/`.

## Testes e organização do código

```bash
.venv/bin/python -m unittest discover -s tests -v
```

Disponibilize também `yolo11n.pt` para a suíte completa: alguns testes de integração simulam a inferência, mas passam pela verificação de existência dos pesos.

Validação de 26/11/2026: **101 testes aprovados**, cobrindo algoritmos existentes, cruzamentos, timestamps, rejeições, preservação de arquivos, orquestração, sincronização e geração de vídeos. Testes técnicos não validam fisicamente as velocidades nem generalizam as métricas.

| Arquivo | Responsabilidade |
|---|---|
| `rodovia/processar.py` | Orquestração offline desde o MP4 bruto |
| `rodovia/comparar.py` | Comparação dos resultados integrados das câmeras 32 e 34 |
| `rodovia/compare_two_line.py` | Compositor reutilizado, sincronização e ajuste temporal |
| `rodovia/two_line_speed.py` | Velocidade exploratória e visualização independente da câmera 32 |
| `rodovia/classic_stage4.py`, `rodovia/yolo_stage6.py` | Execução dos detectores/rastreadores e saída de trajetórias |
| `rodovia/counting.py`, `rodovia/classify.py` | Contagem, votação temporal e heurística clássica |
| `rodovia/evaluate.py`, `rodovia/consolidated_evaluation.py`, `rodovia/batch_evaluate.py` | Avaliações com referência manual |
| `main.py` | Comandos anteriores de preparação, estágios e avaliação; consultar `--help` |

`processar` e `comparar` são módulos próprios, não subcomandos de `main.py`. A renderização está nos módulos de processamento e comparação; `rodovia/visualize.py` não contém essa implementação. Instruções operacionais adicionais: [PROCESSAR_MP4.txt](PROCESSAR_MP4.txt). As avaliações anteriores podem ser reproduzidas pelos comandos em [REVISAO_PAULO.md](REVISAO_PAULO.md), sempre com saídas novas.

## Limitações

A avaliação usa apenas duas gravações, com 12 carros na câmera 32 e 34 veículos na 34; não permite generalizar desempenho. Oclusão, fragmentação/junção de IDs, caixas parciais, perspectiva e associações temporais ambíguas afetam os resultados. A classificação clássica é limitada e pode ficar indeterminada. Quadros perdidos, timestamps e variações das caixas também limitam a velocidade exploratória. Nenhum modelo foi treinado especificamente para este projeto.

O protótipo é offline; reprodução no tempo da captura não significa processamento ao vivo. Para a entrega, restam a revisão do relatório acadêmico, os slides, a seleção das demonstrações e a conferência do ambiente de apresentação com Paulo.
