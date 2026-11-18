# Câmera 34 — avaliações v3

A versão uniforme é a principal para comparação experimental. Usa tolerância global de 0,5 s, com correções de identidade visualmente confirmadas; M033 é FN e o evento clássico 377 é FP porque estão separados por 0,5972 s. A associação temporal inicial foi corrigida sem reotimização posterior, portanto a cardinalidade pode ser menor que a da avaliação v2 puramente temporal. A versão auditada aplica apenas ao par M033–377 uma exceção autorizada pelo anotador humano após inspeção visual. Ambas preservam todos os eventos, inclusive os eventos não pareados dos IDs clássicos 173 e 371.

Os relatórios JSON registram critérios, correções, referências anteriores, quadros, tempos, diferença temporal, justificativa e hashes das entradas. Os arquivos `_correcoes.json` registram as decisões e distinguem os protocolos. Os relatórios e dados anteriores foram preservados.

As associações restantes não foram validadas visualmente. Os arquivos `_ambiguidades.csv` mantêm candidatos dentro de 0,5 s; a indicação de revisão se refere à anotação, e a lista de candidatos é somente diagnóstica. Em particular, o par auditado M033–377 está fora dessa lista de candidatos temporais, mas aparece nos arquivos de associações e no relatório JSON.

Para reproduzir, selecione `uniforme` ou `auditada` na variável abaixo e escolha um prefixo de saída ainda inexistente. Não sobrescreva os relatórios anteriores:

```bash
protocolo=uniforme
.venv/bin/python main.py avaliar-eventos-consolidados --manual data/annotations/cam34_manual_revisado.csv --tempos data/clips/cam34_20261118_111459_tempos.csv --metodo yolo results/cam34_yolo_negativo_positivo_eventos.csv --metodo yolo results/cam34_yolo_positivo_negativo_eventos.csv --metodo classico results/cam34_classico_negativo_positivo_eventos.csv --metodo classico results/cam34_classico_positivo_negativo_eventos.csv --tolerancia 0.5 --correcoes "results/cam34_avaliacao_consolidada_v3_${protocolo}_correcoes.json" --saida "results/novo_prefixo_${protocolo}"
```
