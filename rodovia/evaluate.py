"""Avaliação por eventos manuais; associação temporal ótima um-para-um."""
import csv
import hashlib
import json
import math
from collections import Counter
from pathlib import Path

from .timestamps import load_times

CLASSES = ('carro', 'moto', 'onibus', 'caminhao')


def match_events(manual, automatic, tolerance):
    """Máxima cardinalidade, depois menor soma de diferenças absolutas em segundos."""
    if not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError('Tolerância deve ser finita e não negativa')
    m = sorted(enumerate(manual), key=lambda p: (p[1]['time'], p[0]))
    a = sorted(enumerate(automatic), key=lambda p: (p[1]['time'], p[0]))
    n, k = len(m), len(a)
    dp = [[(0, 0.0, '') for _ in range(k + 1)] for _ in range(n + 1)]
    for i in range(1, n + 1):
        for j in range(1, k + 1):
            opts = [(dp[i-1][j][0], dp[i-1][j][1], 'm'),
                    (dp[i][j-1][0], dp[i][j-1][1], 'a')]
            delta = abs(m[i-1][1]['time'] - a[j-1][1]['time'])
            if delta <= tolerance + 1e-12:
                prev = dp[i-1][j-1]
                opts.append((prev[0]+1, prev[1]+delta, 'p'))
            dp[i][j] = max(opts, key=lambda x: (x[0], -x[1], x[2] == 'p'))
    pairs = []
    i, j = n, k
    while i and j:
        action = dp[i][j][2]
        if action == 'p':
            pairs.append((m[i-1][0], a[j-1][0]))
            i -= 1
            j -= 1
        elif action == 'm':
            i -= 1
        else:
            j -= 1
    return list(reversed(pairs))


def ratio(a, b):
    return a / b if b else None


def load_manual(path, times):
    records, ids = [], set()
    with open(path, newline='', encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            ident = (row.get('id_manual') or '').strip()
            if not ident or ident in ids:
                raise ValueError('IDs manuais devem ser únicos e não vazios')
            ids.add(ident)
            cls = (row.get('classe') or 'indeterminado').strip()
            if cls not in (*CLASSES, 'indeterminado'):
                raise ValueError(f'Classe manual inválida: {cls}')
            frame = (row.get('frame') or '').strip()
            ts = (row.get('tempo_s') or '').strip()
            if frame:
                idx = int(frame)
                if idx < 0 or idx >= len(times):
                    raise ValueError('Quadro manual sem timestamp real')
                t = times[idx]
                if ts and (not math.isfinite(float(ts)) or abs(float(ts)-t) > 0.00011):
                    raise ValueError('Tempo manual incompatível com o CSV de captura')
            elif ts:
                t = float(ts)
            else:
                raise ValueError('Evento manual precisa de frame ou tempo_s')
            if not math.isfinite(t) or t < 0:
                raise ValueError('Tempo manual inválido')
            records.append({'id': ident, 'class': cls, 'time': t, 'frame': frame,
                            'observacoes': row.get('observacoes', '')})
    return records


def load_automatic(path, times):
    records = []
    with open(path, newline='', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        if not {'track_id', 'frame', 'tempo_s'}.issubset(reader.fieldnames or []):
            raise ValueError('CSV automático sem track_id, frame ou tempo_s')
        for row in reader:
            frame = int(row['frame'])
            if frame < 0 or frame >= len(times):
                raise ValueError('Quadro automático sem timestamp real')
            recorded = float(row['tempo_s'])
            if not math.isfinite(recorded) or abs(recorded - times[frame]) > 0.00011:
                raise ValueError('Tempo automático incompatível com o CSV de captura')
            speed = row.get('velocidade_velocidade_kmh', '').strip()
            status = row.get('velocidade_status', '').strip()
            speed_value = None
            if speed and status == 'experimental':
                speed_value = float(speed)
                if not math.isfinite(speed_value) or speed_value < 0:
                    raise ValueError('Velocidade automática inválida')
            records.append({'id': row['track_id'], 'frame': frame, 'time': times[frame],
                            'class': (row.get('classe') or '').strip(), 'speed': speed_value})
    return records


def assess(manual, automatic, tolerance, pairs=None, exceptions=frozenset()):
    if pairs is None:
        pairs = match_events(manual, automatic, tolerance)
    else:
        match_events([], [], tolerance)
        if (len({i for i, _ in pairs}) != len(pairs) or len({j for _, j in pairs}) != len(pairs)
                or any(i < 0 or i >= len(manual) or j < 0 or j >= len(automatic)
                       or (abs(manual[i]['time'] - automatic[j]['time']) > tolerance + 1e-12
                           and (i, j) not in exceptions)
                       for i, j in pairs)):
            raise ValueError('Pares inválidos, repetidos ou fora da tolerância')
    matched_m, matched_a = {i for i, _ in pairs}, {j for _, j in pairs}
    matrix = {m: {a: 0 for a in CLASSES} for m in CLASSES}
    class_missing_ref = class_missing_pred = 0
    details = []
    for i, j in pairs:
        m, a = manual[i], automatic[j]
        ref, pred = m['class'], a['class']
        if ref not in CLASSES:
            class_missing_ref += 1
        elif pred not in CLASSES:
            class_missing_pred += 1
        else:
            matrix[ref][pred] += 1
        details.append({'situacao': 'pareado', 'id_manual': m['id'], 'id_automatico': a['id'],
                        'frame_manual': m['frame'], 'tempo_manual_s': m['time'], 'classe_manual': ref,
                        'frame_automatico': a['frame'], 'tempo_automatico_s': a['time'],
                        'classe_automatica': pred, 'delta_s': a['time'] - m['time'],
                        'velocidade_kmh': a['speed'], 'observacoes': m['observacoes']})
    for i, m in enumerate(manual):
        if i not in matched_m:
            details.append({'situacao': 'manual_sem_par', 'id_manual': m['id'], 'frame_manual': m['frame'],
                            'tempo_manual_s': m['time'], 'classe_manual': m['class'], 'observacoes': m['observacoes']})
    for j, a in enumerate(automatic):
        if j not in matched_a:
            details.append({'situacao': 'automatico_sem_par', 'id_automatico': a['id'], 'frame_automatico': a['frame'],
                            'tempo_automatico_s': a['time'], 'classe_automatica': a['class'], 'velocidade_kmh': a['speed']})
    tp, fp, fn = len(pairs), len(automatic)-len(pairs), len(manual)-len(pairs)
    per_class = {}
    for cls in CLASSES:
        true = matrix[cls][cls]
        predicted = sum(matrix[r][cls] for r in CLASSES)
        reference = sum(matrix[cls].values())
        per_class[cls] = {'tp': true, 'fp': predicted-true, 'fn': reference-true,
                          'precisao': ratio(true, predicted), 'recall': ratio(true, reference),
                          'f1': ratio(2*true, predicted+reference)}
    classified = sum(automatic[j]['class'] in CLASSES for _, j in pairs)
    with_speed = sum(automatic[j]['speed'] is not None for _, j in pairs)
    metrics = {'eventos': {'tp': tp, 'fp': fp, 'fn': fn, 'precisao': ratio(tp, tp+fp),
                           'recall': ratio(tp, tp+fn), 'f1': ratio(2*tp, 2*tp+fp+fn)},
               'classes': {'matriz_referencia_por_predicao': matrix, 'por_classe': per_class,
                           'pares_com_ambas_classes_conhecidas': sum(sum(r.values()) for r in matrix.values()),
                           'referencia_indeterminada': class_missing_ref, 'predicao_indeterminada_com_referencia': class_missing_pred,
                           'cobertura_predicao_nos_pares': ratio(classified, tp)},
               'velocidade': {'pares_com_estimativa': with_speed, 'cobertura_nos_pares': ratio(with_speed, tp)}}
    return metrics, details


DETAIL_FIELDS = ['metodo', 'situacao', 'id_manual', 'id_automatico', 'frame_manual', 'tempo_manual_s',
                 'classe_manual', 'frame_automatico', 'tempo_automatico_s', 'classe_automatica',
                 'delta_s', 'velocidade_kmh', 'observacoes']


def evaluate_files(manual_path, times_path, methods, tolerance, prefix):
    prefix = Path(prefix)
    paths = [prefix.with_name(prefix.name + suffix) for suffix in ('_associacoes.csv', '_velocidades.csv', '_metricas.csv', '_relatorio.json')]
    inputs = {Path(p).resolve() for p in [manual_path, times_path, *methods.values()]}
    if any(p.exists() or p.resolve() in inputs for p in paths):
        raise ValueError('Saída já existe ou coincide com entrada; escolha outro prefixo')
    times = load_times(times_path)
    manual = load_manual(manual_path, times)
    if not manual:
        raise ValueError('Arquivo manual não contém eventos; anote e revise antes de avaliar')
    def provenance(path):
        path = Path(path)
        digest = hashlib.sha256()
        with path.open('rb') as f:
            for block in iter(lambda: f.read(1024 * 1024), b''):
                digest.update(block)
        return {'arquivo': str(path), 'sha256': digest.hexdigest()}
    report = {'criterios': {'tolerancia_s': tolerance, 'associacao': 'um-a-um, máxima cardinalidade e menor soma de diferenças absolutas',
               'tempos': 'CSV real da captura', 'classe': 'matriz e métricas apenas em pares com ambas classes conhecidas; indeterminados separados',
               'coberturas': 'fração dos pares manual-automático com classe ou velocidade disponível',
               'velocidade': 'diferença entre métodos não valida precisão absoluta'},
              'entradas': {'manual': provenance(manual_path), 'tempos': provenance(times_path),
                           'metodos': {name: provenance(path) for name, path in methods.items()}},
              'metodos': {}}
    details_all, associated = [], {}
    for name, path in methods.items():
        automatic = load_automatic(path, times)
        metrics, details = assess(manual, automatic, tolerance)
        report['metodos'][name] = metrics
        details_all.extend({'metodo': name, **row} for row in details)
        associated[name] = {r['id_manual']: r for r in details if r['situacao'] == 'pareado'}
    comparison = []
    if len(methods) == 2:
        first, second = list(methods)
        for ident in associated[first].keys() & associated[second].keys():
            x, y = associated[first][ident], associated[second][ident]
            if x['velocidade_kmh'] is not None and y['velocidade_kmh'] is not None:
                comparison.append({'id_manual': ident, 'metodo_1': first, 'velocidade_1_kmh': x['velocidade_kmh'],
                                   'metodo_2': second, 'velocidade_2_kmh': y['velocidade_kmh'],
                                   'diferenca_2_menos_1_kmh': y['velocidade_kmh'] - x['velocidade_kmh']})
    comparison.sort(key=lambda r: r['id_manual'])
    report['comparacao_velocidades'] = {'pares_com_ambas_estimativas': len(comparison), 'resultados': comparison}
    prefix.parent.mkdir(parents=True, exist_ok=True)
    with paths[0].open('x', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=DETAIL_FIELDS); w.writeheader(); w.writerows(details_all)
    with paths[1].open('x', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=['id_manual','metodo_1','velocidade_1_kmh','metodo_2','velocidade_2_kmh','diferenca_2_menos_1_kmh']); w.writeheader(); w.writerows(comparison)
    with paths[2].open('x', newline='', encoding='utf-8') as f:
        w = csv.writer(f); w.writerow(['metodo', 'grupo', 'classe', 'metrica', 'valor'])
        for name, metrics in report['metodos'].items():
            for metric, value in metrics['eventos'].items(): w.writerow([name, 'eventos', '', metric, value])
            for cls, values in metrics['classes']['por_classe'].items():
                for metric, value in values.items(): w.writerow([name, 'classe', cls, metric, value])
            for cls, values in metrics['classes']['matriz_referencia_por_predicao'].items():
                for predicted, value in values.items(): w.writerow([name, 'matriz_confusao', cls, predicted, value])
            for group in ('classes', 'velocidade'):
                for metric, value in metrics[group].items():
                    if not isinstance(value, dict): w.writerow([name, group, '', metric, value])
    with paths[3].open('x', encoding='utf-8') as f:
        json.dump(report, f, indent=2, ensure_ascii=False, allow_nan=False)
    return paths
