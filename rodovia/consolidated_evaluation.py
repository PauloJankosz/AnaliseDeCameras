"""Avaliação conjunta de séries de eventos, preservando sua proveniência."""
import csv
import hashlib
import json
import math
from pathlib import Path

from .evaluate import assess, load_automatic, load_manual, match_events, ratio
from .timestamps import load_times


def evaluate_consolidated(manual_path, times_path, methods, tolerance, prefix, corrections_path=None):
    prefix = Path(prefix)
    suffixes = ('_eventos.csv', '_associacoes.csv', '_ambiguidades.csv',
                '_duplicidades_candidatas.csv', '_metricas.csv', '_relatorio.json')
    paths = [prefix.with_name(prefix.name + suffix) for suffix in suffixes]
    inputs = [manual_path, times_path] + [p for files in methods.values() for p in files]
    if corrections_path:
        inputs.append(corrections_path)
    if not methods or any(not files for files in methods.values()):
        raise ValueError('Cada método precisa de pelo menos uma série')
    series = [p for files in methods.values() for p in files]
    if len({str(Path(p).resolve()) for p in series}) != len(series):
        raise ValueError('Uma série automática não pode ser usada mais de uma vez')
    if any(p.exists() or p.resolve() in {Path(i).resolve() for i in inputs} for p in paths):
        raise ValueError('Saída já existe ou coincide com entrada; escolha outro prefixo')
    times = load_times(times_path)
    manual = load_manual(manual_path, times)
    if not manual:
        raise ValueError('Arquivo manual não contém eventos')
    # Valida a tolerância mesmo se não houver eventos automáticos.
    match_events([], [], tolerance)
    def provenance(path):
        p = Path(path)
        return {'arquivo': str(p), 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()}
    corrections = json.loads(Path(corrections_path).read_text(encoding='utf-8')) if corrections_path else []
    if not isinstance(corrections, list) or any(not isinstance(c, dict) for c in corrections):
        raise ValueError('Correções devem ser uma lista JSON de objetos')
    if any(c.get('metodo') not in methods for c in corrections):
        raise ValueError('Correção referencia método inexistente')
    report = {'criterios': {'tolerancia_s': tolerance,
              'associacao': 'por detector, máxima cardinalidade e menor soma de diferenças absolutas',
              'direcao_manual': 'desconhecida; não é usada na associação',
              'classes': 'matriz condicionada aos pares com ambas as classes conhecidas; indeterminados separados',
              'duplicidades': 'mesmo track_id em séries distintas é candidato, sem remoção automática'},
              'entradas': {'manual': provenance(manual_path), 'tempos': provenance(times_path),
                           'metodos': {name: [provenance(p) for p in files] for name, files in methods.items()}},
              'metodos': {}}
    if corrections_path:
        report['entradas']['correcoes'] = provenance(corrections_path)
        report['criterios']['associacao'] = ('associação temporal inicial de máxima cardinalidade e menor soma de diferenças; '
                                            'correções pontuais confirmadas visualmente, sem reotimização posterior')
    report['criterios']['protocolo'] = ('intervenção humana com exceção temporal explícita por par'
                                       if any(c.get('excecao_temporal') is not None for c in corrections)
                                       else 'tolerância uniforme sem exceções')
    report['correcoes_confirmadas'] = []
    consolidated, associations, ambiguities, duplicates = [], [], [], []
    original_fields = []
    for name, files in methods.items():
        automatic = []
        for path in files:
            with open(path, newline='', encoding='utf-8-sig') as f:
                reader = csv.DictReader(f)
                fields = reader.fieldnames or []
                for field in fields:
                    if field not in original_fields:
                        original_fields.append(field)
                rows = list(reader)
            records = load_automatic(path, times)
            for line, (row, record) in enumerate(zip(rows, records), 2):
                record.update({'source': str(path), 'line': line, 'direction': row.get('sentido', '')})
                automatic.append(record)
                consolidated.append({'metodo': name, 'arquivo_origem': str(path), 'linha_origem': line, **row})
        pairs = match_events(manual, automatic, tolerance)
        original_by_m = dict(pairs)
        by_m = dict(pairs)
        reviewed = set()
        exceptions = set()
        for correction in (c for c in corrections if c['metodo'] == name):
            required = {'id_manual', 'confirmacao'}
            if not required.issubset(correction) or not correction['confirmacao'].strip():
                raise ValueError('Correção incompleta ou sem confirmação')
            mi = [i for i, m in enumerate(manual) if m['id'] == correction['id_manual']]
            unmatched = correction.get('sem_par') is True
            if not unmatched and not {'arquivo_origem', 'linha_origem', 'track_id', 'frame'}.issubset(correction):
                raise ValueError('Evento de correção não identificado')
            ai = [j for j, a in enumerate(automatic)
                  if not unmatched and a['source'] == correction['arquivo_origem'] and a['line'] == correction['linha_origem']
                  and a['id'] == correction['track_id'] and a['frame'] == correction['frame']]
            if len(mi) != 1 or (not unmatched and len(ai) != 1) or mi[0] not in original_by_m or mi[0] in reviewed:
                raise ValueError('Correção não identifica um par original e um evento de forma única')
            i = mi[0]
            old = automatic[original_by_m[i]]
            j = None if unmatched else ai[0]
            if unmatched:
                if correction.get('excecao_temporal'):
                    raise ValueError('Evento sem par não pode ter exceção temporal')
                by_m.pop(i)
            else:
                by_m[i] = j
                exception = correction.get('excecao_temporal')
                if exception is not None:
                    if (not isinstance(exception, dict) or not isinstance(exception.get('justificativa'), str)
                            or not exception['justificativa'].strip()
                            or not isinstance(exception.get('delta_s'), (int, float))
                            or not math.isfinite(exception['delta_s'])
                            or abs(abs(automatic[j]['time'] - manual[i]['time']) - exception['delta_s']) > 1e-9
                            or exception['delta_s'] <= tolerance):
                        raise ValueError('Exceção temporal precisa de justificativa e delta exato fora da tolerância')
                    exceptions.add((i, j))
            reviewed.add(i)
            report['correcoes_confirmadas'].append({**correction,
                'antes': {'arquivo_origem': old['source'], 'linha_origem': old['line'],
                          'track_id': old['id'], 'frame': old['frame']},
                'frame_manual': manual[i]['frame'], 'tempo_manual_s': manual[i]['time'],
                'tempo_automatico_s': automatic[j]['time'] if j is not None else None,
                'delta_s': automatic[j]['time'] - manual[i]['time'] if j is not None else None})
        if not set(by_m.values()).issubset({j for _, j in pairs}) or len(set(by_m.values())) != len(by_m):
            raise ValueError('Correções devem usar eventos já pareados, sem reutilização')
        pairs = list(by_m.items())
        metrics, _ = assess(manual, automatic, tolerance, pairs=pairs, exceptions=exceptions)
        events = metrics['eventos']
        events.update({'total_manual': len(manual), 'total_previsto': len(automatic),
                       'erro_absoluto_contagem': abs(len(automatic)-len(manual)),
                       'erro_relativo_contagem': ratio(abs(len(automatic)-len(manual)), len(manual))})
        by_m, by_a = dict(pairs), {j: i for i, j in pairs}
        candidates_by_manual = [[j for j, a in enumerate(automatic)
                                 if abs(a['time']-m['time']) <= tolerance + 1e-12]
                                for m in manual]
        competitors = [sum(j in candidates for candidates in candidates_by_manual)
                       for j in range(len(automatic))]
        def row(m=None, a=None, status=''):
            return {'metodo': name, 'situacao': status,
                    'id_manual': m['id'] if m else '', 'frame_manual': m['frame'] if m else '',
                    'tempo_manual_s': m['time'] if m else '', 'classe_manual': m['class'] if m else '',
                    'id_automatico': a['id'] if a else '', 'frame_automatico': a['frame'] if a else '',
                    'tempo_automatico_s': a['time'] if a else '', 'classe_automatica': a['class'] if a else '',
                    'sentido': a['direction'] if a else '', 'arquivo_origem': a['source'] if a else '',
                    'linha_origem': a['line'] if a else '',
                    'delta_s': a['time']-m['time'] if a and m else ''}
        for i, m in enumerate(manual):
            associations.append(row(m, automatic[by_m[i]] if i in by_m else None,
                                    'pareado' if i in by_m else 'manual_sem_par'))
            candidates = candidates_by_manual[i]
            if len(candidates) > 1 or any(competitors[j] > 1 for j in candidates):
                directions = {automatic[j]['direction'] for j in candidates if automatic[j]['direction']}
                for j in candidates:
                    ambiguities.append({**row(m, automatic[j], 'candidato'),
                                        'selecionado': j == by_m.get(i),
                                        'sentidos_distintos': len(directions) > 1,
                                        'manuais_candidatos_ao_evento': competitors[j],
                                        'revisao_humana_confirmada': i in reviewed})
        for j, a in enumerate(automatic):
            if j not in by_a:
                associations.append(row(None, a, 'automatico_sem_par'))
        for i, a in enumerate(automatic):
            for b in automatic[i+1:]:
                if a['source'] != b['source'] and a['id'] and a['id'] == b['id']:
                    duplicates.append({'metodo': name, 'track_id': a['id'],
                                       'arquivo_1': a['source'], 'linha_1': a['line'], 'frame_1': a['frame'],
                                       'sentido_1': a['direction'], 'arquivo_2': b['source'],
                                       'linha_2': b['line'], 'frame_2': b['frame'], 'sentido_2': b['direction'],
                                       'delta_s': b['time'] - a['time']})
        metrics['ambiguidades_manuais'] = len({r['id_manual'] for r in ambiguities if r['metodo'] == name})
        metrics['ambiguidades_sentidos_distintos'] = len({r['id_manual'] for r in ambiguities if r['metodo'] == name and r['sentidos_distintos']})
        metrics['ambiguidades_sem_confirmacao_humana'] = len({r['id_manual'] for r in ambiguities if r['metodo'] == name and not r['revisao_humana_confirmada']})
        metrics['duplicidades_candidatas_mesmo_id'] = sum(r['metodo'] == name for r in duplicates)
        report['metodos'][name] = metrics
    detail_fields = ['metodo', 'situacao', 'id_manual', 'frame_manual', 'tempo_manual_s', 'classe_manual',
                     'id_automatico', 'frame_automatico', 'tempo_automatico_s', 'classe_automatica',
                     'sentido', 'arquivo_origem', 'linha_origem', 'delta_s']
    def write_csv(path, fields, rows):
        with path.open('x', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
    if set(original_fields) & {'metodo', 'arquivo_origem', 'linha_origem'}:
        raise ValueError('Coluna original conflita com campos de proveniência')
    prefix.parent.mkdir(parents=True, exist_ok=True)
    write_csv(paths[0], ['metodo', 'arquivo_origem', 'linha_origem'] + original_fields, consolidated)
    write_csv(paths[1], detail_fields, associations)
    write_csv(paths[2], detail_fields + ['selecionado', 'sentidos_distintos', 'manuais_candidatos_ao_evento', 'revisao_humana_confirmada'], ambiguities)
    write_csv(paths[3], ['metodo', 'track_id', 'arquivo_1', 'linha_1', 'frame_1', 'sentido_1',
                         'arquivo_2', 'linha_2', 'frame_2', 'sentido_2', 'delta_s'], duplicates)
    metric_rows = []
    for name, metrics in report['metodos'].items():
        for key, value in metrics['eventos'].items():
            metric_rows.append({'metodo': name, 'grupo': 'eventos', 'referencia': '', 'predicao_ou_metrica': key, 'valor': value})
        for ref, values in metrics['classes']['matriz_referencia_por_predicao'].items():
            for pred, value in values.items():
                metric_rows.append({'metodo': name, 'grupo': 'matriz', 'referencia': ref, 'predicao_ou_metrica': pred, 'valor': value})
        for key, value in metrics['classes'].items():
            if not isinstance(value, dict):
                metric_rows.append({'metodo': name, 'grupo': 'classes', 'referencia': '', 'predicao_ou_metrica': key, 'valor': value})
    write_csv(paths[4], ['metodo', 'grupo', 'referencia', 'predicao_ou_metrica', 'valor'], metric_rows)
    with paths[5].open('x', encoding='utf-8') as f:
        json.dump(report, f, indent=2, ensure_ascii=False, allow_nan=False)
    return paths
