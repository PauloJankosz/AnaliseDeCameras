# Diagnóstico da primeira velocidade — câmera 32

Entradas: `cam32_classico_heuristico_tracks.csv`, `cam32_yolo11_tracks.csv`, `cam32_20261115_084329_tempos.csv` e `cam32_experimental.json`. Sem extrapolação. O CSV associado contém uma linha por ID original, não por veículo único. Os tempos são os da captura.

O diagnóstico separa os marcos: primeira detecção; primeiro ponto no fecho convexo; primeiro trecho a reunir cinco pontos; primeiro trecho com duração de 0,5 s; primeiro par separado por 0,5 s; primeiro trecho com os dois requisitos simultaneamente; e primeira emissão real. Os marcos individuais são os primeiros observados em qualquer trecho interno, portanto em outras gravações podem ocorrer em trechos diferentes. `tempo_condicoes_ate_emissao_s` compara o primeiro trecho com requisitos simultâneos com a primeira emissão. Os tempos das etapas são cumulativos desde a primeira entrada, exceto `espera_entrada_s` e o atraso de emissão após os requisitos.

Para reproduzir a emissão real, o diagnóstico forneceu ao `rodovia.speed.run` um CSV temporário de eventos de auditoria com uma linha por observação; esses eventos temporários não são contagens de veículos. Assim, a avaliação de cada prefixo utilizou exatamente a rotina causal de produção.

| Método | IDs | Emitem velocidade | Sem observações internas | Espera média até entrada | Média entrada até 0,5 s | Atraso médio total |
|---|---:|---:|---:|---:|---:|---:|
| MOG2 | 22 | 6 | 16 | 0,8393 s | 0,5262 s | 1,3656 s |
| YOLO | 12 | 6 | 6 | 0,7461 s | 0,5262 s | 1,2723 s |

As médias de espera e duração usam apenas os seis IDs de cada método que emitem. A primeira entrada ocorreu de 0,5596 a 0,9992 s após a primeira detecção no MOG2 e de 0,6394 a 0,8394 s no YOLO. Os cinco pontos internos chegaram, em média, 0,1732 s depois da entrada; a duração de 0,5 s chegou depois, em 0,5195–0,5596 s. A diferença acima de 0,5 s decorre da discretização nos tempos de observação reais, sem interpolação de detecções. Em todos os 12 IDs elegíveis, emissão e primeiro trecho com os critérios conjuntos ocorreram no mesmo quadro; não há atraso adicional mensurável nessa etapa.

Os 22 IDs sem velocidade nunca possuem ponto dentro do polígono, portanto não atingem nenhum marco interno. O critério de pares exige apenas um par temporal com separação >= 0,5 s. Na primeira emissão, 10 dos 12 IDs elegíveis têm exatamente um par, e os outros dois têm dois pares. Com um par, a velocidade resulta de dois pontos, apesar de existirem cinco ou mais observações, e a dispersão calculada é zero por construção. Isso não é evidência de estabilidade ou precisão e limita a alegação de robustez temporal.

Antes de alterar a implementação, propor revisão metodológica: exigir um número mínimo configurável de pares com separação >= 0,5 s, preferencialmente abrangendo diferentes observações, e indicar dispersão como indisponível quando não houver amostra suficiente. Definir e validar esse mínimo com dados e testes, preservando os resultados atuais para comparação; aumentar o mínimo pode atrasar ou impedir estimativas. Pares compartilham observações e não devem ser tratados como amostras independentes. Não reduzir os critérios atuais nem alterar a homografia para obter mais cobertura.

As velocidades são experimentais e não validadas; o diagnóstico temporal não avalia a precisão da homografia.
