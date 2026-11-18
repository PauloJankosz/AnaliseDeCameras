# Análise de veículos em rodovia

Ferramenta experimental para analisar gravações das câmeras do DER-SP: detecção, rastreamento, contagem por linha, classificação e estimativa de velocidade ainda não validada.

Os mesmos vídeos são processados por duas abordagens, para comparação:

- **Clássica:** MOG2, morfologia, contornos, rastreamento por centroide e classificação geométrica heurística na imagem, com classe indeterminada para casos ambíguos.
- **Aprendizado profundo:** YOLO11 com pesos pré-treinados COCO e ByteTrack. Não houve treinamento supervisionado com recortes manuais neste projeto.

O [contexto atual](CONTEXTO_ATUAL.md) descreve os resultados verificados, as limitações e como reproduzir os experimentos.

## Experimentos concluídos

| Gravação | Referência manual | Método | TP / FP / FN | F1 de contagem |
|---|---|---|---|---|
| Câmera 32 | 12 carros | YOLO / MOG2 | 12 / 0 / 0, em cada método | 1,00 em cada método |
| Câmera 34 | 19 carros, 6 motos, 9 caminhões | YOLO | 20 / 7 / 14 | 0,656 |
| Câmera 34 | Mesma referência | MOG2 | 24 / 15 / 10 | 0,658 |

Na câmera 34 a comparação principal usa a **v3 uniforme**, com tolerância de 0,5 s e correções de identidade confirmadas visualmente. A v2 é a associação temporal anterior; a v3 auditada inclui uma exceção específica fora da janela e serve para análise de sensibilidade. Há ambiguidades remanescentes. A classificação e os limites da amostra estão em [RESULTADOS_FINAIS.md](RESULTADOS_FINAIS.md); a revisão e os vídeos disponíveis estão em [REVISAO_PAULO.md](REVISAO_PAULO.md).

A velocidade é uma funcionalidade experimental: a homografia da câmera 32 tem cobertura limitada e instabilidade; a câmera 34 não tem calibração de velocidade validada. Não há referência externa de velocidade real para validar os resultados.

## Etapas

1. Gravação de trechos das câmeras (concluída).
2. Calibração da pista por homografia experimental, ainda não validada para velocidade.
3. Contagem e classes manuais por cruzamento; velocidade de referência externa pendente.
4. Detecção por subtração de fundo e rastreamento por centroide.
5. Classificação clássica heurística por geometria da caixa em pixels normalizados.
6. Detecção e rastreamento com YOLO e ByteTrack.
7. Estimativa de velocidade e desenho dos resultados no vídeo.
8. Processamento completo e contagem por linha virtual.
9. Avaliação dos dois métodos em relação à contagem manual.
10. Demonstração ao vivo: não incluída na avaliação quantitativa documentada.

## Fonte dos dados

Câmeras do DER-SP, publicadas em `http://200.144.30.103:8084/`.

| Recurso | Endereço |
| --- | --- |
| Lista de câmeras (JSON) | `http://200.144.30.103:8084/api/cameras` |
| Vídeo de uma câmera (HLS) | `http://200.144.30.103:8084/hls/cam_<id>/stream.m3u8` |

O vídeo da câmera 32 usado no experimento tem 704×480 pixels; o da câmera 34 tem 1280×1024. O servidor é lento e às vezes fica fora do ar. O desenvolvimento e as avaliações documentadas usam trechos gravados (`data/clips/`).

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

Na raiz do repositório, crie e use um ambiente virtual Python:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests
```

O `requirements.txt` declara NumPy, OpenCV, Ultralytics e Pillow sem fixar versões; a instalação pode resolver versões diferentes. No ambiente local em que os testes foram executados, foram observados Python 3.14.4, NumPy 2.5.4, opencv-python 5.0.0.93, Ultralytics 8.4.214 e Pillow 13.0.0. Isso não comprova que essas versões foram usadas nas inferências históricas. A instalação em clone limpo não foi testada.

Para reproduzir as avaliações, obtenha também os CSVs, configurações e relatórios identificados em [REVISAO_PAULO.md](REVISAO_PAULO.md). Para nova detecção, revisão visual ou vídeo anotado, obtenha separadamente as gravações originais e, para YOLO, os pesos. Antes de executar qualquer exemplo, escolha caminhos e prefixos de saída que ainda não existam: alguns comandos recusam destinos existentes e outros podem sobrescrevê-los. Não use nomes de relatórios, anotações ou configurações originais como saída.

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

O comando `calibrar` monta uma imagem de fundo pela mediana de até 60 quadros e abre uma janela para marcar quatro pontos que formam um retângulo na pista, com largura e comprimento informados em metros. Consulte a sintaxe com:

```bash
.venv/bin/python main.py calibrar --help
```

Para executá-lo, forneça um vídeo efetivamente disponível e medições verificadas dos lados do **mesmo retângulo**; não há dimensões confirmadas aqui para preencher o comando. Escolha também um `--nome` novo: a implementação pode sobrescrever arquivos de calibração existentes. A homografia experimental da câmera 32 foi construída com correspondências geográficas e não com esse exemplo de retângulo; nenhuma calibração da câmera 34 foi validada.

Os pontos são marcados na ordem longe à esquerda, longe à direita, perto à direita e perto à esquerda. O botão direito desfaz o último ponto. Com os quatro pontos marcados, aparece a vista de cima da pista, onde as faixas devem ficar paralelas e os traços igualmente espaçados. Cliques adicionais medem a distância entre pares de pontos, o que serve para conferir a calibração em outra marcação conhecida. Enter salva e Esc cancela.

A calibração fica em `config/calibracao/cam<id>.json`, junto com as imagens dos pontos marcados e da vista de cima. As medidas da pista podem ser conferidas no Google Maps com a ferramenta de medir distância, usando a latitude e a longitude da câmera em `config/cameras_der.json`.
# Contagem por linha

## Seleção de duas regiões independentes

O formato antigo com `"polygon"` continua suportado. Para duas pistas separadas, o formato usa `"polygons"`, uma lista de polígonos independentes; a área processada é a união, sem preencher automaticamente o espaço entre eles. Cada polígono precisa ser simples, não degenerado e estar dentro da imagem; autointerseções, contato entre arestas não adjacentes e vértices repetidos são rejeitados. A divisão central só ficará excluída se for deixada fora de **ambos** os polígonos ao desenhar.

Exemplo para a câmera 15, **somente se o vídeo local indicado estiver disponível**: a gravação não é versionada e deve ser obtida separadamente. O caminho de ROI abaixo é uma nova saída local, não a configuração experimental existente. Antes de executar, confirme que tanto o JSON quanto o vídeo de saída e seus arquivos derivados ainda não existem; o seletor pode sobrescrever a ROI indicada.

```bash
.venv/bin/python main.py classico data/clips/cam15_20261118_105215.mp4 --selecionar-roi --quantidade-rois 2 --roi /tmp/cam15_roi_revisao.json --max-quadros 1 --saida /tmp/cam15_selecao_roi_revisao.mp4
```

Clique sucessivamente os vértices da primeira pista e pressione Enter; a região confirmada aparece em verde. Desenhe separadamente a segunda pista e pressione Enter novamente para salvar. Clique direito desfaz o último ponto, `r` limpa a região atual, `u` retorna à anterior quando a região atual estiver vazia e Esc cancela sem salvar. A validação rejeita polígonos inválidos; a janela indica erro e o terminal explica o motivo. Confira visualmente as duas regiões e deixe o canteiro fora delas.

Após revisar a ROI gerada, use o mesmo JSON nos comandos `classico` e `yolo`. A configuração experimental `config/mascaras/cam15_duas_pistas.json`, se presente localmente, também requer revisão visual e não deve ser presumida disponível em um clone. O MOG2 aplica a união à máscara de pixels antes dos contornos; o YOLO rastreia o quadro completo e filtra posteriormente pelo centro inferior da caixa (com o deslocamento de um pixel usado anteriormente). Portanto compartilham as regiões, mas usam critérios de inclusão diferentes. O modo antigo de um único polígono continua sendo o padrão de seleção.

## Avaliação com referência manual por veículo

### Lotes de gravações

O comando `avaliar-lote` avalia **resultados já produzidos**, sem executar detecção ou criar anotações. Cada item do manifesto JSON informa `id_gravacao` único, `id_camera`, `video`, `tempos`, `manual`, `roi`, `linha`, `calibracao` (caminho ou `null`), `parametros` (objeto com valores conhecidos) e `metodos` (mapa do nome do método para seu CSV de eventos). Opcionalmente, `artefatos` mapeia nomes a arquivos como resumos de execução ou pesos para registrar seus hashes. Caminhos relativos são resolvidos a partir da pasta do manifesto. O campo `tolerancia_s` é comum ao lote. Veja [config/lote_cam32_exemplo.json](config/lote_cam32_exemplo.json).

Para adicionar uma gravação: (1) prepare a ROI e a linha próprias da câmera; (2) execute os comandos existentes de detecção e contagem com nomes de saída novos; (3) anote manualmente os veículos no vídeo original; (4) opcionalmente gere os eventos com velocidade se houver calibração; (5) acrescente a gravação ao manifesto, incluindo seus arquivos, parâmetros efetivos e artefatos disponíveis. Uma gravação sem calibração deve declarar `"calibracao": null` e usar eventos sem velocidades; ela continua contribuindo à avaliação de eventos e classes. Arquivos de eventos que afirmam velocidades disponíveis exigem a calibração declarada.

```bash
.venv/bin/python main.py avaliar-lote config/lote_cam32_exemplo.json --saida results/lote_cam32_v2
```

O diretório de saída deve ser novo. O lote gera os quatro relatórios individuais de `avaliar-eventos` por gravação, `agregado.json` e `agregado.csv`. O agregado é micro: soma TP, FP e FN e então calcula precisão, recall e F1; as células de confusão são somadas antes das métricas de classe. Classes manuais ou automáticas indeterminadas são registradas separadamente, sem serem consideradas acerto ou erro de classe. Cobertura de velocidade é a proporção de eventos pareados com estimativa, não precisão. Métodos ausentes de uma gravação não contribuem ao denominador daquele método; a lista de gravações incluídas consta no JSON. Compare métodos apenas em conjuntos equivalentes de gravações.

O relatório registra hashes dos arquivos, parâmetros declarados, hashes do código de avaliação, commit e estado do Git, além das versões do ambiente **no momento da avaliação**. Esses dados não provam que os mesmos parâmetros, versões ou arquivos de configuração foram usados na execução histórica dos detectores: registre-os ao executar e preserve os resumos. A pré-validação verifica entradas e tempos antes de criar as saídas, mas uma falha posterior de escrita pode deixar um diretório parcial; preserve-o para diagnóstico e escolha outro nome ao repetir. A avaliação existente permanece sujeita à ambiguidade da associação temporal e requer revisão dos pares.

A contagem manual total de 12 veículos, por si só, não permite calcular TP, FP, FN ou acurácia por classe. Anote os cruzamentos no vídeo original sem consultar os resultados dos métodos:

```bash
.venv/bin/python main.py anotar-manual data/clips/cam32_20261115_084329.mp4 --tempos data/clips/cam32_20261115_084329_tempos.csv --linha config/mascaras/cam32_linha.json --saida data/annotations/cam32_manual_novo.csv
```

Na janela, use A/D ou setas para retroceder/avançar um quadro, J/L para dez quadros, 1 carro, 2 moto, 3 ônibus, 4 caminhão e 5 indeterminado. Marque cada veículo uma vez, no quadro em que o ponto de contato aproximado cruza a linha no sentido avaliado; U desfaz a última anotação, S salva e Esc cancela sem salvar. O arquivo de saída não pode existir. As observações podem ser preenchidas posteriormente no CSV. A ferramenta não usa detecções, IDs ou classes dos modelos.

O formato é `id_manual,classe,frame,tempo_s,observacoes`; o [modelo vazio](data/annotations/modelo_eventos_manuais.csv) contém apenas o cabeçalho. IDs devem ser únicos; classes aceitas são `carro`, `moto`, `onibus`, `caminhao` e `indeterminado`. Informe quadro, tempo da captura ou ambos consistentes com o CSV de tempos. Use `indeterminado` quando a imagem não permitir identificar a classe. Assegure que a lista manual está completa e cobre o mesmo sentido e intervalo dos eventos automáticos.

Para corrigir somente as classes de anotações existentes, mantendo o original intacto:

```bash
.venv/bin/python main.py revisar-classes data/clips/cam34_20261118_111459.mp4 --manual data/annotations/cam34_manual.csv --linha config/mascaras/cam34_linha.json --saida data/annotations/cam34_manual_nova_revisao.csv
```

A janela mostra o quadro original da anotação, a linha e o ID. `1`–`5` selecionam carro, moto, ônibus, caminhão ou indeterminado e avançam; `N/P` navegam entre anotações. `A/D` ou setas esquerda/direita navegam um quadro, `J/L` dez quadros e `R` retorna ao quadro anotado. A navegação no vídeo não altera o quadro nem o timestamp registrado. Confirme a classe de todas as anotações antes de pressionar `S` para salvar; `Esc` cancela. O arquivo de saída não pode existir. Os demais campos, inclusive observações, são preservados. A imagem pode conter mais de um veículo: use os quadros adjacentes para identificar qual cruzamento pertence ao ID manual.

Após revisar as anotações, execute, por exemplo:

```bash
.venv/bin/python main.py avaliar-eventos --manual data/annotations/cam32_manual.csv --tempos data/clips/cam32_20261115_084329_tempos.csv --metodo classico results/cam32_velocidade_classico_trechos_eventos.csv --metodo yolo results/cam32_velocidade_yolo_trechos_eventos.csv --tolerancia 0.5 --saida results/cam32_repro_avaliacao
```

O valor 0,5 s é um exemplo de tolerância, não um limiar validado; escolha-o e registre-o antes de avaliar. O contador automático confirma o cruzamento após a histerese, portanto seu quadro pode ser posterior ao cruzamento visual. A associação temporal um-a-um maximiza o número de pares dentro da tolerância e, em seguida, minimiza a soma das diferenças absolutas de tempo. Quando veículos cruzam próximos no tempo, a associação ainda pode ser ambígua: revise o CSV de pares. Eventos manuais sem par são FN; automáticos sem par são FP; pares são TP. Zero no denominador resulta em valor indefinido (`null` no JSON).

Para reproduzir a avaliação principal v3 uniforme da câmera 34, reúna os dois sentidos por detector e aplique as correções de identidade confirmadas visualmente. A janela permanece em 0,5 s; não é uma associação puramente automática:

```bash
.venv/bin/python main.py avaliar-eventos-consolidados --manual data/annotations/cam34_manual_revisado.csv --tempos data/clips/cam34_20261118_111459_tempos.csv --metodo yolo results/cam34_yolo_negativo_positivo_eventos.csv --metodo yolo results/cam34_yolo_positivo_negativo_eventos.csv --metodo classico results/cam34_classico_negativo_positivo_eventos.csv --metodo classico results/cam34_classico_positivo_negativo_eventos.csv --tolerancia 0.5 --correcoes results/cam34_avaliacao_consolidada_v3_uniforme_correcoes.json --saida results/cam34_repro_uniforme
```

Escolha um prefixo ainda inexistente. São gerados eventos consolidados com campos originais e proveniência, associações, candidatos ambíguos, candidatos a duplicidade com mesmo ID em séries distintas, métricas e relatório JSON com hashes das entradas. A mesma linha automática e a mesma anotação manual são usadas no máximo uma vez por detector. Direção manual ausente não é inferida; proximidade temporal nem ID igual provam duplicidade. A matriz de classes é condicionada aos eventos pareados com classes conhecidas, e indeterminados são registrados separadamente. Ambiguidades exigem revisão visual e podem afetar a matriz e os totais; tolerância temporal não comprova identidade física.

Opcionalmente, `--correcoes arquivo.json` recebe uma lista de objetos com `metodo`, `id_manual`, `arquivo_origem`, `linha_origem` (número da linha CSV incluindo o cabeçalho), `track_id`, `frame` e `confirmacao`. Use apenas para associações confirmadas visualmente: cada evento deve já estar pareado, e não pode haver reutilização. `sem_par: true` permite desassociar uma anotação; o evento permanece como previsão sem par. Para uma avaliação auditada separada, uma exceção temporal deve ser declarada explicitamente em cada par com `excecao_temporal` contendo `delta_s` exato e `justificativa`. Ela não altera a tolerância global nem se aplica a outros pares. O relatório identifica o protocolo, os pares anteriores, as correções e o hash do arquivo. Correções são aplicadas após a associação temporal, sem nova otimização; podem reduzir a cardinalidade da avaliação uniforme.

O comando `avaliar-eventos` gera `_associacoes.csv`, `_metricas.csv`, `_velocidades.csv` e `_relatorio.json`, sem sobrescrever resultados existentes; a avaliação consolidada gera os arquivos de eventos, associações, ambiguidades, duplicidades candidatas, métricas e relatório descritos acima. A matriz de confusão e as métricas de classe usam somente pares cuja classe manual e automática é conhecida; referências e previsões indeterminadas são contabilizadas à parte, sem serem tratadas como erro ou acerto. Cobertura de classe e de velocidade é a fração dos pares manual-automático com previsão reconhecida ou estimativa disponível. A comparação de velocidades exige o mesmo ID manual associado aos dois métodos e duas estimativas disponíveis. Não é avaliação de precisão absoluta: não há referência independente de velocidade. O JSON registra critérios, tolerância, caminhos e hashes SHA-256 das entradas.

## Velocidade experimental

A etapa `velocidade` reutiliza os CSVs de trilhas dos dois detectores e exige o CSV `*_tempos.csv` da gravação. Cada tempo é obtido pelo índice do quadro; FPS do MP4 não é usado para velocidade. O centro inferior da caixa é projetado pela homografia em metros. Não há associação de IDs distintos.

Por ID, são exigidas ao menos cinco observações, intervalo total de pelo menos 0,5 s e lacuna máxima de 0,5 s. O estimador calcula as velocidades vetoriais de todos os pares separados por pelo menos 0,5 s, toma a mediana por componente e converte a norma para km/h. O intervalo evita pares de quadros consecutivos; a mediana reduz a influência de oscilações e valores extremos. `dispersao_kmh` é a mediana das distâncias vetoriais dos pares à mediana, em km/h, não um intervalo de confiança. São registrados contagens de observações e pares, duração, maior lacuna e motivo de rejeição. Não há filtro por velocidade esperada.

O parâmetro `--min-pares` exige uma quantidade mínima de pares com separação temporal de pelo menos 0,5 s. O padrão permanece em **1**, para reproduzir a política anterior; abaixo do mínimo, a velocidade fica vazia e o motivo é `pares_insuficientes`. Valores aceitos com um ou dois pares são identificados como `qualidade_estimativa=preliminar` e não têm dispersão numérica. A partir de três pares, o campo indica `politica_atendida`; isso não significa precisão validada. `minimo_pares` e `pares` registram política e dados efetivos. Pares podem compartilhar observações e não são estatisticamente independentes; mais pares não garantem maior precisão. Um valor de dispersão calculado com três ou mais pares continua sendo apenas um indicador descritivo.

Para reproduzir o estudo comparativo de 1, 2, 3 e 5 pares nos CSVs existentes da câmera 32, escolha um diretório novo:

```bash
.venv/bin/python -m scripts.estudo_pares_cam32 --saida results/estudo_pares_cam32_novo
```

O estudo produz CSVs por política e método, primeiras estimativas por ID e resumo em CSV/JSON. Não usa extrapolação e não altera as entradas.

Por padrão, cada observação usada deve estar dentro ou na borda do fecho convexo dos pontos de ajuste. Observações externas são descartadas e encerram o trecho atual; lacunas acima de 0,5 s também separam trechos. Trechos nunca são unidos. No CSV por trajetória é escolhido o trecho válido de maior duração; em eventos e no vídeo, o trecho válido mais recente disponível até o quadro em questão, mesmo que termine antes dele. Os campos de início e fim permitem identificar essa distância temporal. `descartados_fora` registra as observações externas descartadas; `trechos_internos` registra o número de trechos. Sem trecho elegível, a velocidade fica vazia e o motivo é registrado. Projeções inválidas e cruzamento do horizonte projetivo rejeitam o trecho. `--permitir-extrapolacao` desativa a restrição do polígono; `fora_regiao` continua registrando pontos externos. Essa opção não valida a extrapolação.

O CSV de trajetórias usa a trajetória completa, portanto é retrospectivo; as estimativas associadas a eventos e mostradas no vídeo usam somente dados até o quadro correspondente. O vídeo conserva o FPS nominal para reprodução: não use sua duração como relógio de medição. Os arquivos de saída precisam ter prefixo novo; arquivos existentes não são sobrescritos.

```bash
.venv/bin/python main.py velocidade results/cam32_classico_heuristico_tracks.csv --tempos data/clips/cam32_20261115_084329_tempos.csv --calibracao config/calibracao/cam32_experimental.json --eventos results/cam32_contagem_votacao_temporal_eventos.csv --video data/clips/cam32_20261115_084329.mp4 --saida results/cam32_velocidade_classico_exp
.venv/bin/python main.py velocidade results/cam32_yolo11_tracks.csv --tempos data/clips/cam32_20261115_084329_tempos.csv --calibracao config/calibracao/cam32_experimental.json --eventos results/cam32_contagem_yolo_eventos.csv --video data/clips/cam32_20261115_084329.mp4 --saida results/cam32_velocidade_yolo_exp
```

**As velocidades são experimentais e não foram validadas contra medições reais.** A homografia deriva de correspondências visuais do Google Earth e apresentou instabilidade leave-one-out significativa; a dispersão temporal não captura esse erro sistemático. Estar dentro do polígono não garante precisão. Ponto de contato aproximado, distorção óptica, perspectiva, deformação das caixas, oclusão e fragmentação dos rastros também afetam o resultado.

O método clássico registra uma classe heurística por detecção no CSV de trilhas. Usa área, dimensões e proporção da caixa, normalizadas pela resolução, e uma banda vertical para reduzir extrapolações de perspectiva. Os limiares são experimentais, sem validação por classe: contornos MOG2 podem ser parciais ou juntar veículos, e o tamanho depende da perspectiva. Caixas fora das faixas de moto ou carro são `indeterminado`; ônibus e caminhão não são distinguidos com segurança por uma caixa isolada. Na contagem, a classe do evento resulta de votos válidos do ID até o quadro de confirmação, inclusive; rótulos indeterminados não votam. É exigida maioria estrita, pelo menos 3 votos válidos e concordância de 0,7 por padrão; configure com `--min-observacoes-classe` e `--concordancia-classe`. Sem evidência suficiente ou em empate, o evento permanece `indeterminado`. A regra também se aplica aos CSVs YOLO com classe. Não interprete essa distribuição como acurácia medida.

Use o vídeo original e o CSV de trajetórias produzido pelo método clássico ou YOLO, referentes à mesma gravação e com os mesmos índices de quadros:

```bash
python main.py linha-contagem data/clips/cam32_20261115_084329.mp4 --saida config/mascaras/cam32_linha.json
python main.py contar data/clips/cam32_20261115_084329.mp4 results/cam32_yolo11_tracks.csv --linha config/mascaras/cam32_linha.json --sentido negativo-positivo --saida results/cam32_contagem.mp4
```

Na janela, clique nos dois extremos na ordem desejada e pressione Enter; o botão direito desfaz e Esc cancela. O lado positivo fica à esquerda da seta orientada do primeiro para o segundo ponto (em coordenadas de imagem: produto vetorial positivo). Inverta `--sentido` para contar o fluxo oposto. `--histerese 5` define a distância mínima em pixels à linha para reconhecer cada lado. O segmento deve atravessar toda a região de circulação.

O arquivo `_eventos.csv` registra o ID original, quadro, `tempo_s`, sentido e classe disponível. O tempo vem do CSV de trilhas, que usa os tempos da gravação quando presentes e FPS nominal caso contrário. O vídeo mostra contagem acumulada, caixas e IDs; no YOLO, também mostra totais por classe. IDs são chaves de deduplicação, não a contagem. Se um rastreador fragmentar um veículo em múltiplos IDs, ele pode ser contado mais de uma vez; associações incorretas também podem omitir contagens. Um cruzamento fora das extremidades do segmento não é contado. O resultado requer revisão visual e não valida velocidades.
