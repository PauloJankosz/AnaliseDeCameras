"""Velocidade de referência por anotação manual dos cruzamentos de L1 e L2."""
import csv
import json
import math
from pathlib import Path

import cv2
import numpy as np

from .timestamps import load_times
from .two_line_speed import DISTANCE, LINES, STATUS

FIELDS = ['id_manual', 'frame_l1', 'tempo_l1_s', 'frame_l2', 'tempo_l2_s', 'delta_t_s']
COLORS = ((0, 255, 255), (255, 0, 0))


def annotate(video, times_path, output, lines=LINES):
    """Marca, para cada veículo, o primeiro quadro em que o mesmo ponto dele passa de L1 e de L2."""
    output = Path(output)
    if output.exists():
        raise FileExistsError(f'Arquivo já existe: {output}. Escolha outro nome.')
    times = load_times(times_path)
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise ValueError('Vídeo não pôde ser aberto')
    title = 'Referencia de velocidade'
    vehicles, current, index = [], {}, 0
    print('A/D: quadro; J/L: 10 quadros; 1: cruzou L1; 2: cruzou L2; U: desfaz; S: salva; Esc: cancela.')
    try:
        cv2.namedWindow(title, cv2.WINDOW_NORMAL)
        while True:
            cap.set(cv2.CAP_PROP_POS_FRAMES, index)
            ok, frame = cap.read()
            if not ok:
                raise ValueError(f'Não foi possível ler o quadro {index}')
            for i, (a, b) in enumerate(lines):
                cv2.line(frame, a, b, COLORS[i], 1)
                cv2.putText(frame, f'L{i+1}', (a[0], a[1] - 6), cv2.FONT_HERSHEY_SIMPLEX, .5, COLORS[i], 1)
            pending = ' '.join(f'L{k}: quadro {v}' for k, v in sorted(current.items())) or 'nenhuma linha marcada'
            cv2.rectangle(frame, (0, 0), (frame.shape[1], 64), (0, 0, 0), -1)
            cv2.putText(frame, f'Quadro {index} tempo {times[index]:.4f} s | veiculos {len(vehicles)} | atual: {pending}',
                        (8, 20), cv2.FONT_HERSHEY_SIMPLEX, .45, (255, 255, 255), 1)
            cv2.putText(frame, 'A/D quadro  J/L 10  1 cruzou L1  2 cruzou L2  U desfaz  S salva  Esc cancela',
                        (8, 46), cv2.FONT_HERSHEY_SIMPLEX, .4, (255, 255, 255), 1)
            cv2.imshow(title, frame)
            key = cv2.waitKeyEx(0)
            if key == 27 or cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) < 1:
                return None
            if key in (ord('a'), 2424832, 65361):
                index = max(0, index - 1)
            elif key in (ord('d'), 2555904, 65363):
                index = min(len(times) - 1, index + 1)
            elif key == ord('j'):
                index = max(0, index - 10)
            elif key == ord('l'):
                index = min(len(times) - 1, index + 10)
            elif key in (ord('1'), ord('2')):
                current[int(chr(key))] = index
                if len(current) == 2:
                    vehicles.append(reference_row(len(vehicles) + 1, current[1], current[2], times))
                    print('Anotado:', vehicles[-1])
                    current = {}
            elif key == ord('u'):
                if current:
                    current = {}
                elif vehicles:
                    print('Removido:', vehicles.pop())
            elif key == ord('s'):
                output.parent.mkdir(parents=True, exist_ok=True)
                with output.open('x', newline='', encoding='utf-8') as f:
                    writer = csv.DictWriter(f, fieldnames=FIELDS)
                    writer.writeheader()
                    writer.writerows(vehicles)
                return output
    finally:
        cap.release()
        cv2.destroyAllWindows()


def reference_row(number, frame_l1, frame_l2, times):
    return {'id_manual': f'V{number:03d}', 'frame_l1': frame_l1, 'tempo_l1_s': f'{times[frame_l1]:.4f}',
            'frame_l2': frame_l2, 'tempo_l2_s': f'{times[frame_l2]:.4f}',
            'delta_t_s': f'{times[frame_l2] - times[frame_l1]:.4f}'}


def reference_bounds(frame_l1, frame_l2, times, distance):
    """Faixa de velocidade compatível com a anotação: cada cruzamento ocorreu entre o quadro anterior e o marcado."""
    if min(frame_l1, frame_l2) < 1:
        raise ValueError('Cruzamento marcado no primeiro quadro não tem quadro anterior')
    shortest = times[frame_l2 - 1] - times[frame_l1]
    longest = times[frame_l2] - times[frame_l1 - 1]
    delta = times[frame_l2] - times[frame_l1]
    if delta <= 0:
        raise ValueError('L2 deve ser marcada depois de L1')
    fastest = 3.6 * distance / shortest if shortest > 0 else math.inf
    return 3.6 * distance / delta, 3.6 * distance / longest, fastest


def load_references(path, times, distance):
    with open(path, newline='', encoding='utf-8-sig') as f:
        rows = list(csv.DictReader(f))
    refs = []
    for row in rows:
        f1, f2 = int(row['frame_l1']), int(row['frame_l2'])
        if not (0 <= f1 < len(times) and 0 <= f2 < len(times)):
            raise ValueError(f"{row['id_manual']}: quadro fora do CSV de tempos")
        speed, low, high = reference_bounds(f1, f2, times, distance)
        refs.append(dict(id_manual=row['id_manual'], tempo_l1_s=times[f1], delta_t_s=times[f2] - times[f1],
                         velocidade_kmh=speed, velocidade_min_kmh=low, velocidade_max_kmh=high))
    return refs


def load_estimates(path, distance):
    with open(path, newline='', encoding='utf-8-sig') as f:
        rows = [r for r in csv.DictReader(f) if r['status'] == STATUS and r['primeira_linha'] == 'L1']
    return [dict(track_id=r['track_id'], tempo_l1_s=float(r['primeira_tempo_s']),
                 delta_t_s=float(r['delta_t_s']), velocidade_kmh=3.6 * distance / float(r['delta_t_s']))
            for r in rows]


def match(refs, estimates, tolerance):
    """Associação um a um pelo instante de L1, começando pelos pares mais próximos."""
    candidates = sorted((abs(r['tempo_l1_s'] - e['tempo_l1_s']), i, j)
                        for i, r in enumerate(refs) for j, e in enumerate(estimates)
                        if abs(r['tempo_l1_s'] - e['tempo_l1_s']) <= tolerance)
    used_r, used_e, pairs = set(), set(), []
    for _, i, j in candidates:
        if i not in used_r and j not in used_e:
            used_r.add(i)
            used_e.add(j)
            pairs.append((refs[i], estimates[j]))
    return sorted(pairs, key=lambda p: p[0]['tempo_l1_s'])


def statistics(errors, percents):
    if not errors:
        return None
    errors = np.asarray(errors)
    return dict(erro_medio_kmh=float(errors.mean()), erro_absoluto_medio_kmh=float(np.abs(errors).mean()),
                rmse_kmh=float(np.sqrt(np.mean(errors ** 2))), erro_absoluto_max_kmh=float(np.abs(errors).max()),
                erro_percentual_absoluto_medio=float(np.mean(np.abs(percents))))


def evaluate(reference_path, times_path, methods, output_prefix, distance=DISTANCE, tolerance=.5):
    if not math.isfinite(distance) or distance <= 0:
        raise ValueError('Distância entre as linhas deve ser positiva e finita')
    prefix = Path(output_prefix)
    outputs = [Path(f'{prefix}_pares.csv'), Path(f'{prefix}_resumo.json')]
    if any(p.exists() for p in outputs):
        raise FileExistsError('Saída já existe; escolha outro prefixo')
    times = load_times(times_path)
    refs = load_references(reference_path, times, distance)
    rows, summary = [], dict(distancia_m=distance, tolerancia_s=tolerance, referencias=len(refs), metodos={})
    for name, path in methods.items():
        estimates = load_estimates(path, distance)
        pairs = match(refs, estimates, tolerance)
        errors, percents, inside = [], [], 0
        for ref, est in pairs:
            error = est['velocidade_kmh'] - ref['velocidade_kmh']
            within = ref['velocidade_min_kmh'] <= est['velocidade_kmh'] <= ref['velocidade_max_kmh']
            errors.append(error)
            percents.append(100 * error / ref['velocidade_kmh'])
            inside += within
            rows.append(dict(metodo=name, id_manual=ref['id_manual'], track_id=est['track_id'],
                             tempo_l1_ref_s=f"{ref['tempo_l1_s']:.4f}", tempo_l1_auto_s=f"{est['tempo_l1_s']:.4f}",
                             delta_t_ref_s=f"{ref['delta_t_s']:.4f}", delta_t_auto_s=f"{est['delta_t_s']:.4f}",
                             velocidade_ref_kmh=f"{ref['velocidade_kmh']:.2f}",
                             velocidade_ref_min_kmh=f"{ref['velocidade_min_kmh']:.2f}",
                             velocidade_ref_max_kmh=f"{ref['velocidade_max_kmh']:.2f}",
                             velocidade_auto_kmh=f"{est['velocidade_kmh']:.2f}", erro_kmh=f'{error:.2f}',
                             erro_percentual=f'{percents[-1]:.1f}', dentro_da_faixa_ref=int(within)))
        summary['metodos'][name] = dict(estimativas=len(estimates), pares=len(pairs),
                                        referencias_sem_par=len(refs) - len(pairs),
                                        estimativas_sem_par=len(estimates) - len(pairs),
                                        dentro_da_faixa_ref=inside, **(statistics(errors, percents) or {}))
    prefix.parent.mkdir(parents=True, exist_ok=True)
    fields = ['metodo', 'id_manual', 'track_id', 'tempo_l1_ref_s', 'tempo_l1_auto_s', 'delta_t_ref_s',
              'delta_t_auto_s', 'velocidade_ref_kmh', 'velocidade_ref_min_kmh', 'velocidade_ref_max_kmh',
              'velocidade_auto_kmh', 'erro_kmh', 'erro_percentual', 'dentro_da_faixa_ref']
    with outputs[0].open('x', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    with outputs[1].open('x', encoding='utf-8') as f:
        f.write(json.dumps(summary, ensure_ascii=False, indent=2) + '\n')
    return outputs
