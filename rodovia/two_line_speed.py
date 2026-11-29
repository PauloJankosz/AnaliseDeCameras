"""Demonstração entre linhas; nenhuma distância por faixa foi validada."""
import argparse
import csv
import hashlib
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np

from .timestamps import load_times

STATUS = 'VELOCIDADE_EXPLORATORIA_NAO_VALIDADA'
WARNING = 'Velocidade exploratoria - distancia nao validada'
LINES = (((200, 228), (386, 274)), ((371, 157), (480, 184)))
CYCLE = 17.13
DISTANCE = 16.4


def cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def intersection(p, q, line):
    """Fração temporal da interseção de dois segmentos; None se degenerada."""
    p, q, a, b = map(lambda x: np.asarray(x, dtype=float), (p, q, *line))
    motion, edge = q - p, b - a
    den = cross(motion, edge)
    if abs(den) < 1e-9:
        return None
    alpha, beta = cross(a - p, edge) / den, cross(a - p, motion) / den
    if 0 <= alpha <= 1 and 0 <= beta <= 1:
        return float(alpha)
    return None


def scan(items, times, lines=LINES, max_gap=.1):
    """Primeiro cruzamento confirmado por linha/ID; nunca liga trechos separados.

    Deduplicação vitalícia por linha. Tocar a linha só conta após alcançar o
    lado oposto. Um toque seguido de retorno não conta. A confirmação é causal.
    """
    found, diagnostics = {}, Counter()
    sides, pending = [None, None], [None, None]
    ambiguous = [False, False]
    previous, segment = None, 0
    for row in items:
        frame, point = row['frame'], row['point']
        if previous is not None and (frame != previous['frame'] + 1 or
                                     times[frame] - times[previous['frame']] > max_gap):
            diagnostics['interrupcao_trajetoria'] += 1
            segment += 1
            previous, sides, pending = None, [None, None], [None, None]
            ambiguous = [False, False]
        for index, (a, b) in enumerate(lines):
            edge = np.subtract(b, a)
            distance = cross(edge, np.subtract(point, a)) / np.linalg.norm(edge)
            side = 0 if abs(distance) < 1e-9 else (1 if distance > 0 else -1)
            old = sides[index]
            candidate = None
            if previous is not None and old is not None:
                if side == 0:
                    if abs(cross(edge, np.subtract(previous['point'], a))) < 1e-9:
                        ambiguous[index] = True
                    if pending[index] is None:
                        alpha = intersection(previous['point'], point, (a, b))
                        if alpha is not None:
                            pending[index] = (previous['frame'], frame, alpha)
                elif side != old:
                    if ambiguous[index]:
                        diagnostics['contato_colinear_ambiguo'] += 1
                        sides[index], pending[index], ambiguous[index] = side, None, False
                        continue
                    candidate = pending[index]
                    if candidate is None:
                        alpha = intersection(previous['point'], point, (a, b))
                        if alpha is not None:
                            candidate = (previous['frame'], frame, alpha)
                    if candidate is None:
                        diagnostics['cruzamento_fora_segmento'] += 1
                    elif index in found:
                        diagnostics['cruzamento_deduplicado'] += 1
                    else:
                        f0, f1, alpha = candidate
                        found[index] = dict(linha=f'L{index+1}', frame_antes=f0,
                                            frame_depois=f1, fracao=alpha,
                                            tempo_s=times[f0] + alpha * (times[f1]-times[f0]),
                                            confirmado_frame=frame, segmento=segment,
                                            sinal=side)
            if side:
                sides[index], pending[index] = side, None
                ambiguous[index] = False
        previous = row
    return found, diagnostics


def pair_crossings(found, distance=DISTANCE, lines=LINES):
    if len(found) < 2:
        return None, 'faltam_ambas_linhas' if not found else ('falta_L2' if 0 in found else 'falta_L1')
    first, second = sorted(found.values(), key=lambda e: (e['confirmado_frame'], e['tempo_s']))
    if first['segmento'] != second['segmento']:
        return None, 'interrupcao_entre_linhas'
    delta = second['tempo_s'] - first['tempo_s']
    if not math.isfinite(delta) or delta <= 0:
        return None, 'intervalo_temporal_invalido'
    # Orientar normais de forma consistente, inclusive com extremidades invertidas.
    alignment = np.dot(np.subtract(lines[0][1], lines[0][0]),
                       np.subtract(lines[1][1], lines[1][0]))
    if found[0]['sinal'] != found[1]['sinal'] * (1 if alignment >= 0 else -1):
        return None, 'sentidos_de_cruzamento_incompativeis'
    return dict(primeira=first, segunda=second, delta_t_s=delta,
                velocidade_kmh=3.6 * distance / delta), ''


def load_tracks(path, times):
    grouped = defaultdict(list)
    with open(path, newline='', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        required = {'frame', 'track_id', 'x1', 'y1', 'x2', 'y2'}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError('CSV de trajetórias sem colunas obrigatórias')
        for row in reader:
            frame = int(row['frame'])
            box = [float(row[k]) for k in ('x1', 'y1', 'x2', 'y2')]
            if not row['track_id'] or not 0 <= frame < len(times):
                raise ValueError('ID vazio ou quadro sem timestamp real')
            if not all(map(math.isfinite, box)) or box[2] <= box[0] or box[3] <= box[1]:
                raise ValueError('Bounding box inválida')
            grouped[row['track_id']].append(dict(frame=frame, box=box,
                point=((box[0]+box[2])/2, box[3]), classe=row.get('classe', '') or 'indeterminado'))
    for items in grouped.values():
        items.sort(key=lambda r: r['frame'])
        if len({r['frame'] for r in items}) != len(items):
            raise ValueError('ID com quadro duplicado')
    return grouped


def render(video, output, grouped, results, times, distance=DISTANCE):
    """Mesmo padrão OpenCV de counting/speed: um quadro de saída por entrada."""
    cap = cv2.VideoCapture(str(video))
    writer = None
    try:
        size = (int(cap.get(3)), int(cap.get(4)))
        fps = cap.get(cv2.CAP_PROP_FPS)
        if not cap.isOpened() or size != (704, 480) or not math.isfinite(fps) or fps <= 0:
            raise ValueError('Vídeo incompatível com geometria 704x480')
        writer = cv2.VideoWriter(str(output), cv2.VideoWriter_fourcc(*'mp4v'), fps, size)
        if not writer.isOpened():
            raise ValueError('Não foi possível criar vídeo')
        by_frame = defaultdict(list)
        for tid, items in grouped.items():
            for row in items:
                by_frame[row['frame']].append((tid, row))
        index = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if index >= len(times):
                raise ValueError('Vídeo e timestamps com quantidades diferentes')
            for tid, row in by_frame[index]:
                x1, y1, x2, y2 = map(round, row['box'])
                label = f'ID {tid} {row["classe"]}'
                result = results[tid]
                if result['status'] == STATUS and index >= result['disponivel_frame']:
                    label += f' ~{result["velocidade_kmh"]:.1f} km/h EXP'
                cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 1)
                tw = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, .4, 1)[0][0]
                cv2.putText(frame, label, (max(0, min(x1, 703-tw)), max(65, y1-5)),
                            cv2.FONT_HERSHEY_SIMPLEX, .4, (0, 255, 255), 1)
            for i, (a, b) in enumerate(LINES):
                color = (0, 255, 255) if i == 0 else (255, 0, 0)
                cv2.line(frame, a, b, color, 2)
                cv2.putText(frame, f'L{i+1}', (a[0], a[1]-7), 0, .5, color, 1)
            cv2.rectangle(frame, (0, 0), (704, 48), (0, 0, 0), -1)
            cv2.putText(frame, WARNING, (8, 19), 0, .55, (0, 255, 255), 1)
            cv2.putText(frame, f'Quadro {index} | tempo CSV {times[index]:.4f}s | hipotese {distance:.2f} m',
                        (8, 39), 0, .45, (255, 255, 255), 1)
            writer.write(frame)
            index += 1
        if index != len(times):
            raise ValueError('Vídeo e timestamps com quantidades diferentes')
        return index
    finally:
        cap.release()
        if writer is not None:
            writer.release()


def run(tracks, timestamps, prefix, method, video=None, max_gap=.1, distance=DISTANCE):
    if not math.isfinite(max_gap) or max_gap <= 0:
        raise ValueError('Lacuna máxima deve ser positiva e finita')
    if not math.isfinite(distance) or distance <= 0:
        raise ValueError('Distância entre as linhas deve ser positiva e finita')
    prefix = Path(prefix)
    outputs = [Path(str(prefix)+suffix) for suffix in ('_resultados.csv', '_cruzamentos.csv', '_resumo.json')]
    if video:
        outputs.append(Path(str(prefix)+'_video.mp4'))
    inputs = [Path(tracks), Path(timestamps)] + ([Path(video)] if video else [])
    if any(p.exists() or p.resolve() in {q.resolve() for q in inputs} for p in outputs):
        raise ValueError('Saída já existe ou coincide com entrada; escolha outro prefixo')
    times = load_times(timestamps)
    grouped = load_tracks(tracks, times)
    rows, crossings, all_diagnostics = [], [], Counter()
    for tid, items in grouped.items():
        found, diagnostics = scan(items, times, max_gap=max_gap)
        pair, reason = pair_crossings(found, distance)
        cutoff = max((v['confirmado_frame'] for v in found.values()), default=items[-1]['frame'])
        votes = Counter(r['classe'] for r in items if r['frame'] <= cutoff)
        winners = [k for k, v in votes.items() if v == max(votes.values())]
        cls = winners[0] if len(winners) == 1 else 'indeterminado'
        out = dict(metodo=method, track_id=tid, classe=cls, sentido='', primeira_linha='',
                   primeira_frame_antes='', primeira_frame_depois='', primeira_tempo_s='',
                   segunda_linha='', segunda_frame_antes='', segunda_frame_depois='', segunda_tempo_s='',
                   delta_t_s='', distancia_assumida_m=distance, velocidade_kmh='',
                   status=STATUS if pair else 'REJEITADA', validacao=STATUS,
                   motivo=reason, linhas_cruzadas=len(found), disponivel_frame='',
                   diagnosticos=json.dumps(dict(diagnostics), ensure_ascii=False))
        ordered = sorted(found.values(), key=lambda e: (e['confirmado_frame'], e['tempo_s']))
        for name, event in zip(('primeira', 'segunda'), ordered):
            for key in ('linha', 'frame_antes', 'frame_depois', 'tempo_s'):
                out[f'{name}_{key}'] = event[key]
            crossings.append(dict(metodo=method, track_id=tid, **event))
        if pair:
            out.update(sentido=pair['primeira']['linha']+'->'+pair['segunda']['linha'],
                       delta_t_s=pair['delta_t_s'], velocidade_kmh=pair['velocidade_kmh'],
                       disponivel_frame=pair['segunda']['confirmado_frame'])
        rows.append(out)
        all_diagnostics.update(diagnostics)
    values = [r['velocidade_kmh'] for r in rows if r['status'] == STATUS]
    summary = dict(metodo=method, validacao=STATUS, distancia_assumida_m=distance,
                   geometria={'resolucao': [704, 480], 'linhas': LINES,
                              'referencias': [[274, 246], [419, 169]]},
                   limitacao='L1 e L2 ficam a 1 ciclo do tracejado na divisoria e 0,957 ciclo no meio da faixa; o ciclo (17,13 m) foi medido no Google Earth, nao em campo; incerteza de cerca de 0,3 m.',
                   politica={'ponto': 'centro inferior da caixa', 'max_gap_s': max_gap,
                             'continuidade': 'indices consecutivos no video gravado, sem unir IDs',
                             'deduplicacao': 'primeiro cruzamento confirmado por linha/ID em toda gravacao',
                             'classe': 'moda ate confirmacao da segunda linha; empate indeterminado',
                             'relogio': 'CSV timestamps; FPS somente para codificacao do video'},
                   ids_examinados=len(rows), ids_duas_linhas=sum(r['linhas_cruzadas']==2 for r in rows),
                   velocidades_calculadas=len(values), rejeicoes=len(rows)-len(values),
                   motivos=dict(Counter(r['motivo'] for r in rows if r['motivo'])),
                   diagnosticos=dict(all_diagnostics),
                   distribuicao_kmh=({'n': len(values), 'min': min(values), 'max': max(values),
                                      'media': float(np.mean(values)), 'mediana': float(np.median(values)),
                                      'desvio_padrao_populacional': float(np.std(values)) if len(values)>1 else None}
                                     if values else None),
                   entradas_sha256={str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs})
    prefix.parent.mkdir(parents=True, exist_ok=True)
    # Reserva exclusiva de todas as saídas antes de escrever qualquer conteúdo.
    reserved = []
    try:
        for p in outputs:
            with p.open('xb'):
                pass
            reserved.append(p)
        with outputs[0].open('w', newline='', encoding='utf-8') as f:
            fields = list(rows[0]) if rows else ['metodo', 'track_id', 'status', 'motivo']
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        with outputs[1].open('w', newline='', encoding='utf-8') as f:
            fields = ['metodo', 'track_id', 'linha', 'frame_antes', 'frame_depois', 'fracao', 'tempo_s', 'confirmado_frame', 'segmento', 'sinal']
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            writer.writerows(crossings)
        if video:
            summary['quadros_video'] = render(video, outputs[3], grouped, {r['track_id']: r for r in rows}, times, distance)
        outputs[2].write_text(json.dumps(summary, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    except Exception:
        for p in reserved:
            p.unlink(missing_ok=True)
        raise
    return summary


def main():
    parser = argparse.ArgumentParser(description=WARNING+' (cam32, 704x480)')
    parser.add_argument('tracks')
    parser.add_argument('--tempos', required=True)
    parser.add_argument('--saida', required=True)
    parser.add_argument('--metodo', required=True)
    parser.add_argument('--video')
    parser.add_argument('--max-gap-s', type=float, default=.1)
    parser.add_argument('--distancia-m', type=float, default=DISTANCE, help='distância entre L1 e L2 em metros')
    args = parser.parse_args()
    print(json.dumps(run(args.tracks, args.tempos, args.saida, args.metodo, args.video, args.max_gap_s,
                         args.distancia_m), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
