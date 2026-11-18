# Contexto atual — análise de veículos do DER-SP

Este documento registra o estado do trabalho final de Visão Computacional para que Felipe e Paulo possam continuar os experimentos. O objetivo é detectar, rastrear, contar e classificar veículos em gravações de rodovias e investigar uma estimativa de velocidade. A implementação atual é experimental; os resultados a seguir dizem respeito a uma gravação específica, não a uma validação geral.

## Arquitetura e funcionalidades implementadas

Os dois métodos processam a mesma gravação, de forma independente:

- **Clássico:** MOG2, remoção de sombras e operações morfológicas, contornos, associação por distância entre centroides. `rodovia/classify.py` aplica uma heurística de geometria de caixa em pixels normalizados, com rótulo `indeterminado` para evidência insuficiente. Não distingue ônibus de caminhão com segurança. O classificador não usa YOLO.
- **Moderno:** YOLO11 com pesos COCO pré-treinados e ByteTrack, filtrando carro, moto, ônibus e caminhão. A confiança da detecção é diferente do ID de rastreamento. **Ainda não foi realizado treinamento supervisionado com recortes manuais**. A proposta do Paulo de treinar com recortes precisa ser discutida e avaliada; não está implementada como treinamento neste projeto.

Ambos geram vídeo e CSV de trajetórias. `contar` reutiliza esses CSVs, usa o centro inferior da caixa para contagem por linha, mantém os IDs originais e registra eventos. A classe do evento usa votação causal por ID sobre classificações válidas, por padrão com pelo menos três votos, maioria estrita e 70% de concordância. Um ID de rastreamento não é uma contagem de veículos; fragmentação pode gerar repetição.

`velocidade` reutiliza trajetórias, timestamps reais e a homografia. Usa segmentos contínuos dentro do fecho convexo dos pontos de ajuste e mediana de velocidades vetoriais em pares separados por pelo menos 0,5 s, com no mínimo cinco observações e lacuna máxima de 0,5 s. Os eventos usam somente histórico até o cruzamento. O CSV completo por trajetória é retrospectivo. A opção de extrapolação existe, mas não valida a geometria.

Há anotação humana quadro a quadro, avaliação temporal um-a-um, matriz de confusão, métricas de eventos e avaliação em lote. Os indeterminados são apresentados separadamente, excluídos do denominador das métricas por classe. A cobertura de velocidade mede disponibilidade, não precisão. Os relatórios de lote registram hashes e parâmetros declarados; as versões de ambiente são as do momento da avaliação, não necessariamente as usadas nos processamentos originais.

## Módulos e comandos

| Módulo | Responsabilidade |
| --- | --- |
| `rodovia/source.py`, `recorder.py` | Câmeras e gravação com timestamps reais. |
| `detectors/classic.py`, `tracker.py`, `classic_stage4.py`, `classify.py` | Pipeline clássico e heurística. |
| `detectors/yolo.py`, `yolo_stage6.py` | YOLO11 pré-treinado e ByteTrack. |
| `counting.py` | Linha, votação de classe e eventos. |
| `calibration.py`, `speed.py` | Homografia e velocidade experimental em trechos. |
| `manual_annotation.py`, `evaluate.py`, `batch_evaluate.py` | Anotação independente e avaliação individual/em lote. |
| `main.py` | Comandos `cameras`, `gravar`, `calibrar`, `classico`, `yolo`, `linha-contagem`, `contar`, `velocidade`, `anotar-manual`, `avaliar-eventos` e `avaliar-lote`. |

Os formatos, opções e exemplos de múltiplas câmeras estão no `README.md`. `ETAPA4.md` e `ETAPA6.md` descrevem estados históricos das respectivas etapas; suas afirmações sobre funcionalidades então ausentes não descrevem o projeto completo atual.

## Experimento efetivamente realizado: câmera 32

- DER-SP, SP-304, km 157, Piracicaba; gravação `cam32_20261115_084329`: 704×480, 661 quadros, 30,02 s de captura, FPS nominal MP4 25 e FPS efetivo registrado 21,99. Os timestamps da captura são indispensáveis; não substituir por `frame/25`.
- A referência manual em `data/annotations/cam32_manual.csv` tem 12 eventos, todos anotados como carro. A avaliação local usa tolerância de associação de 0,5 s e o relatório `results/cam32_avaliacao_relatorio.json`. Trata-se de uma única gravação, sem amostra manual de motos, ônibus ou caminhões.
- Contagem de eventos: clássico e YOLO, cada um com TP=12, FP=0, FN=0, precisão=1, recall=1 e F1=1 nessa gravação. A associação é temporal e sujeita a ambiguidades; revisar `results/cam32_avaliacao_associacoes.csv`.
- Classificação nos eventos pareados: clássico, sete carros classificados como carro e cinco indeterminados; YOLO, 12 carros classificados como carro. Os cinco indeterminados não são computados automaticamente como erro ou acerto na matriz. Métricas condicionadas apenas às classes conhecidas não medem a cobertura total.
- Cobertura de velocidade: quatro dos 12 eventos no clássico e dois dos 12 no YOLO. Não há referência externa de velocidade real. A concordância entre métodos não é evidência de precisão absoluta.
- A calibração `config/calibracao/cam32_experimental.json` foi construída com correspondências visuais no Google Earth. O registro de qualidade aponta RMS de ajuste aproximadamente 0,451 m e validação aproximadamente 0,241 m, mas testes leave-one-out instáveis, incluindo aproximadamente 12,99 m, 7,62 m e 6,05 m. Estar dentro do polígono não garante precisão.
- Cobertura do fecho convexo: clássico 114/741 observações internas e YOLO 106/1109; trechos adequados antes do cruzamento para quatro e dois eventos, respectivamente. Os valores de velocidade calculados são **experimentais, não medições validadas**.

### Diagnóstico da latência e estudo de pares

Na política original de um par temporal, seis IDs de cada método obtiveram velocidade. Entre esses IDs, a espera média da primeira detecção até a entrada no polígono foi de 0,8393 s no clássico e 0,7461 s no YOLO; a partir da entrada, a primeira janela de pelo menos 0,5 s levou em média 0,5262 s em ambos. O atraso médio total foi 1,3656 s e 1,2723 s, respectivamente. O primeiro quadro que satisfez os critérios também foi o de emissão em todos os 12 IDs: não foi detectado atraso adicional de implementação nessa amostra. Os demais 16 IDs clássicos e seis YOLO não tiveram observações internas. IDs não necessariamente representam veículos únicos.

Na primeira estimativa, dez dos 12 IDs elegíveis tinham somente um par com separação de pelo menos 0,5 s, e os outros dois tinham dois pares. Uma dispersão zero com um par é consequência do cálculo, não evidência de estabilidade. O parâmetro `--min-pares` permite exigir mais pares, mas o **padrão continua sendo 1** para reproduzir a política anterior. Com um ou dois pares aceitos, a estimativa é marcada `preliminar` e a dispersão fica indisponível; abaixo do mínimo configurado, a velocidade não é emitida. Pares que compartilham observações não são estatisticamente independentes, e mais pares não garantem maior precisão.

| Mínimo de pares | Trajetórias com velocidade clássico / YOLO | Eventos com velocidade clássico / YOLO | Atraso mediano da primeira estimativa clássico / YOLO |
| ---: | ---: | ---: | ---: |
| 1 | 6/22 / 6/12 | 4/12 / 2/12 | 1,379 s / 1,279 s |
| 2 | 6/22 / 6/12 | 1/12 / 0/12 | 1,419 s / 1,319 s |
| 3 | 6/22 / 6/12 | 0/12 / 0/12 | 1,419 s / 1,319 s |
| 5 | 6/22 / 6/12 | 0/12 / 0/12 | 1,459 s / 1,359 s |

As trajetórias usam o trecho completo retrospectivamente; os eventos usam somente histórico até o cruzamento. Por isso sua cobertura pode diferir. Três pares é uma opção para investigação, não um novo padrão nem uma garantia de qualidade. É necessário avaliar mais gravações e uma referência independente de velocidade antes de escolher uma política definitiva.

O detalhamento por ID está em `results/cam32_diagnostico_latencia_velocidade.csv`, com explicação em `results/cam32_diagnostico_latencia_resumo.md`. Os resultados por política, distribuição de velocidades e rejeições estão em `results/estudo_pares_cam32/`. Para refazer o estudo sem extrapolação e sem reexecutar detectores, use `python -m scripts.estudo_pares_cam32 --saida results/estudo_pares_reproducao` com um diretório novo. A homografia continua experimental, instável em leave-one-out e sem validação contra velocidade real; a cobertura ou a quantidade de pares não corrigem esse problema.

## Reprodução pelo Paulo

1. Crie um ambiente virtual e instale `pip install -r requirements.txt`. Pesos `yolo11n.pt` não são versionados; o primeiro uso pode baixá-los pela Ultralytics. O ambiente disponível na última revisão tinha Python 3.14.4, NumPy 2.5.4, OpenCV 5.0.0.93, Ultralytics 8.4.214 e Pillow 13.0.0. As dependências não estão fixadas; essas versões são do ambiente de revisão, não prova das versões originais de inferência.
2. Solicite ao Felipe o **vídeo original exato**, não incluído no Git, e coloque-o em `data/clips/cam32_20261115_084329.mp4`. SHA-256: `ebb1e45ff5a09f16779f50e028af55d0cf8ee22dec19908a2b29ed8ef2a347c9`. O CSV de timestamps, metadados da captura, anotação manual, ROI, linha, homografia experimental e pequenos CSVs de evidência são versionados. O timestamp tem SHA-256 `aec9aa847acfde9bf0b5b78c3ca35f0fc0da29435a5f2ee502701c522410dd63`. O arquivo local de pesos da execução inspecionada tinha SHA-256 `0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1`; confirme-o se precisar comparar a inferência.
3. Execute os testes com `python -m unittest discover -s tests -v`. Os arquivos existentes de resultados são preservados quando novos nomes são usados.
4. Para refazer a inferência, exemplos: `python main.py classico data/clips/cam32_20261115_084329.mp4 --saida results/repro_classico.mp4` e `python main.py yolo data/clips/cam32_20261115_084329.mp4 --modelo yolo11n.pt --conf 0.15 --imgsz 640 --saida results/repro_yolo.mp4`. Diferenças de versão, pesos, equipamento e parâmetros podem alterar as trilhas; nem todos os parâmetros das execuções históricas foram registrados.
5. Para reproduzir **a avaliação dos CSVs já registrados**, sem executar detectores, coloque também o vídeo original no caminho acima e execute `python main.py avaliar-lote config/lote_cam32_exemplo.json --saida results/lote_reproducao`. O manifesto faz hash do vídeo e dos arquivos; o diretório de saída deve ser novo. Para avaliar resultados de novas inferências, gere novos eventos com `contar`, opcionalmente `velocidade`, e atualize os caminhos no manifesto. Os comandos completos e a anotação manual estão no README.

## Limitações e próximos passos

- Revisar as correspondências temporais, testar outras gravações e câmeras, sentidos e condições, com rótulos manuais independentes para todas as classes. O desempenho de 12/12 não pode ser generalizado.
- Discutir com Paulo a coleta e rotulagem de recortes, separação de treino/validação/teste por gravação e comparação justa de classificadores. Não tratar a heurística como classificador validado.
- Validar a geometria e a velocidade contra medidas independentes de campo, investigar a instabilidade da homografia e ampliar a cobertura com referências reais; sem extrapolação não validada nem ajuste por velocidades esperadas.
- Investigar fragmentação de IDs, caixas parciais/agrupadas e sensibilidade da linha, timestamps e associação temporal. A calibração e o posicionamento da câmera podem mudar entre gravações.
- Avaliar demonstração em tempo real, desempenho e robustez; a gravação e o processamento offline existem, mas uma demonstração completa ao vivo não está comprovada.

## Atualização de encerramento experimental

Os experimentos finais agora incluem a câmera 34. Para os resultados conferidos e a distinção entre v2, v3 uniforme e v3 auditada, consulte [RESULTADOS_FINAIS.md](RESULTADOS_FINAIS.md). A avaliação principal é a v3 uniforme de 0,5 s, após correções visuais pontuais; ainda existem ambiguidades. A velocidade da câmera 34 não tem calibração validada, e a da câmera 32 continua experimental, sem referência externa. Não foram feitas novas tentativas de calibração como parte do encerramento.

Os comandos, vídeos locais, requisitos de reprodução e pontos de revisão para Paulo estão em [REVISAO_PAULO.md](REVISAO_PAULO.md).
