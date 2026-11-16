"""Velocidade experimental por ID usando tempos reais e homografia existente."""
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np


def load_times(path):
    times = []
    with open(path, newline='', encoding='utf-8-sig') as f:
        for expected, row in enumerate(csv.DictReader(f)):
            t = float(row['tempo_s'])
            if int(row['quadro']) != expected or not math.isfinite(t) or (times and t <= times[-1]):
                raise ValueError('CSV de tempos deve ter quadros sequenciais e tempos finitos estritamente crescentes')
            times.append(t)
    if not times:
        raise ValueError('CSV de tempos vazio')
    return times


def project(homography, point):
    p = np.array([point[0], point[1], 1.0], dtype=float)
    h = np.asarray(homography, dtype=float)
    if h.shape != (3, 3) or not np.isfinite(h).all() or not np.isfinite(p).all():
        return None
    q = h @ p
    # Escala independente da normalização arbitrária da homografia.
    denominator_scale = np.linalg.norm(h[2]) * np.linalg.norm(p)
    if denominator_scale == 0 or abs(q[2]) / denominator_scale < 1e-6:
        return None
    world = q[:2] / q[2]
    return world if np.isfinite(world).all() else None


def estimate(observations, min_points=5, min_span=0.5, max_gap=0.5, min_pairs=1):
    """Mediana das velocidades vetoriais entre pares separados >= min_span.

    São necessários pelo menos cinco pontos, intervalo total mínimo e ausência
    de lacunas grandes. MAD vetorial mede dispersão, não precisão metrológica.
    """
    if isinstance(min_pairs, bool) or not isinstance(min_pairs, int) or min_pairs < 1:
        raise ValueError('Mínimo de pares deve ser inteiro positivo')
    result = dict(status='rejeitada', motivo='', n=len(observations), duracao_s='',
                  velocidade_kmh='', dispersao_kmh='', pares=0, maior_lacuna_s='',
                  qualidade_estimativa='indisponivel', minimo_pares=min_pairs)
    if len(observations) < min_points:
        result['motivo'] = 'observacoes_insuficientes'
        return result
    t = np.asarray([o[0] for o in observations], dtype=float)
    p = np.asarray([o[1] for o in observations], dtype=float)
    if not np.isfinite(t).all() or not np.isfinite(p).all() or np.any(np.diff(t) <= 0):
        result['motivo'] = 'timestamps_ou_projecoes_invalidos'
        return result
    span, gap = t[-1] - t[0], np.max(np.diff(t))
    result.update(duracao_s=float(span), maior_lacuna_s=float(gap))
    if span < min_span:
        result['motivo'] = 'intervalo_insuficiente'
        return result
    if gap > max_gap:
        result['motivo'] = 'lacuna_temporal_excessiva'
        return result
    slopes = np.asarray([(p[j] - p[i]) / (t[j] - t[i]) for i in range(len(t))
                         for j in range(i + 1, len(t)) if t[j] - t[i] >= min_span])
    result['pares'] = len(slopes)
    if len(slopes) < min_pairs:
        result['motivo'] = 'pares_insuficientes'
        return result
    v = np.median(slopes, axis=0)
    result.update(status='experimental', velocidade_kmh=float(np.linalg.norm(v) * 3.6),
                  dispersao_kmh=(float(np.median(np.linalg.norm(slopes - v, axis=1)) * 3.6)
                                 if len(slopes) >= 3 else ''),
                  qualidade_estimativa=('preliminar' if len(slopes) < 3 else 'politica_atendida'))
    return result


def internal_segments(items, times, hull, max_gap=0.5, allow_extrapolation=False):
    """Separa por excursão externa e por lacuna, sem interpolar pontos."""
    segments, current = [], []
    for item in sorted(items, key=lambda o: o[0]):
        frame, point, _ = item
        inside = cv2.pointPolygonTest(hull, point, False) >= 0
        if not inside and not allow_extrapolation:
            if current:
                segments.append(current)
                current = []
            continue
        if current and times[frame] - times[current[-1][0]] > max_gap:
            segments.append(current)
            current = []
        current.append(item)
    if current:
        segments.append(current)
    return segments


def run(tracks, times_path, calibration_path, output_prefix, events_path=None,
        video_path=None, allow_extrapolation=False, min_pairs=1):
    if isinstance(min_pairs, bool) or not isinstance(min_pairs, int) or min_pairs < 1:
        raise ValueError('Mínimo de pares deve ser inteiro positivo')
    prefix = Path(output_prefix)
    track_out = prefix.with_name(prefix.name + '_trajetorias.csv')
    event_out = prefix.with_name(prefix.name + '_eventos.csv') if events_path else None
    video_out = prefix.with_name(prefix.name + '_video.mp4') if video_path else None
    outputs = [p for p in (track_out, event_out, video_out) if p]
    inputs = {Path(p).resolve() for p in (tracks, times_path, calibration_path, events_path, video_path) if p}
    if any(p.resolve() in inputs or p.exists() for p in outputs):
        raise ValueError('Saída já existe ou coincide com uma entrada; escolha outro prefixo')
    times = load_times(times_path)
    data = json.loads(Path(calibration_path).read_text(encoding='utf-8'))
    h = np.asarray(data['homografia'], dtype=float)
    if h.shape != (3, 3) or not np.isfinite(h).all() or np.linalg.matrix_rank(h) != 3:
        raise ValueError('Homografia inválida')
    hull = cv2.convexHull(np.asarray(data['pontos_imagem'], dtype=np.float32))
    if len(hull) < 3 or cv2.contourArea(hull) <= 0:
        raise ValueError('Região de ajuste degenerada')
    grouped, by_frame = defaultdict(list), defaultdict(list)
    with open(tracks, newline='', encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            frame = int(row['frame'])
            if frame < 0 or frame >= len(times):
                raise ValueError('Quadro da trajetória sem timestamp real')
            point = ((float(row['x1']) + float(row['x2'])) / 2, float(row['y2']))
            if not all(math.isfinite(x) for x in point):
                raise ValueError('Caixa contém coordenada não finita')
            grouped[row['track_id']].append((frame, point, row))
            by_frame[frame].append((row['track_id'], point, row))
    def evaluate(items, until=None):
        selected = [o for o in items if until is None or o[0] <= until]
        frames = [o[0] for o in selected]
        extra = sum(cv2.pointPolygonTest(hull, point, False) < 0 for _, point, _ in selected)
        base = {'observacoes_total': len(selected), 'fora_regiao': extra,
                'descartados_fora': 0 if allow_extrapolation else extra,
                'trechos_internos': 0, 'trecho_inicio_frame': '', 'trecho_fim_frame': ''}
        if len(frames) != len(set(frames)):
            return {**base, **dict(status='rejeitada', motivo='quadro_duplicado', n=0, duracao_s='', velocidade_kmh='', dispersao_kmh='', pares=0, maior_lacuna_s='', qualidade_estimativa='indisponivel', minimo_pares=min_pairs)}
        selected.sort(key=lambda o: o[0])
        segments = internal_segments(selected, times, hull, allow_extrapolation=allow_extrapolation)
        base['trechos_internos'] = len(segments)
        candidates = []
        for segment in segments:
            obs, denominator_sign, error = [], None, ''
            for frame, point, _ in segment:
                resolution = data.get('resolucao')
                if resolution and not (0 <= point[0] < resolution[0] and 0 <= point[1] < resolution[1]):
                    error = 'ponto_fora_imagem'
                    break
                world = project(h, point)
                if world is None:
                    error = 'projecao_invalida'
                    break
                sign = np.sign(h[2] @ np.array([*point, 1.0]))
                if denominator_sign is not None and sign != denominator_sign:
                    error = 'cruzamento_horizonte_projetivo'
                    break
                denominator_sign = sign
                obs.append((times[frame], world))
            result = estimate(obs, min_pairs=min_pairs)
            if error:
                result.update(status='rejeitada', motivo=error, velocidade_kmh='', dispersao_kmh='', qualidade_estimativa='indisponivel')
            candidates.append((segment, result))
        if not candidates:
            return {**base, **dict(status='rejeitada', motivo='sem_observacoes_internas', n=0, duracao_s='', velocidade_kmh='', dispersao_kmh='', pares=0, maior_lacuna_s='', qualidade_estimativa='indisponivel', minimo_pares=min_pairs)}
        # Para eventos/vídeo, prefere o trecho válido mais recente; para o CSV
        # por trajetória, escolhe o válido de maior duração. Nunca os conecta.
        valid = [c for c in candidates if c[1]['status'] == 'experimental']
        if valid:
            chosen = max(valid, key=(lambda c: c[0][-1][0]) if until is not None
                         else (lambda c: (c[1]['duracao_s'], c[0][-1][0])))
        else:
            chosen = max(candidates, key=lambda c: (len(c[0]), c[0][-1][0]))
        segment, result = chosen
        base.update(trecho_inicio_frame=segment[0][0], trecho_fim_frame=segment[-1][0])
        return {**base, **result}
    fields = ['track_id', 'status', 'qualidade_estimativa', 'motivo', 'observacoes_total', 'fora_regiao', 'descartados_fora', 'trechos_internos', 'trecho_inicio_frame', 'trecho_fim_frame', 'n', 'duracao_s', 'maior_lacuna_s', 'pares', 'minimo_pares', 'velocidade_kmh', 'dispersao_kmh']
    prefix.parent.mkdir(parents=True, exist_ok=True)
    results = {track_id: evaluate(items) for track_id, items in grouped.items()}
    with track_out.open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for track_id, result in results.items():
            writer.writerow({'track_id': track_id, **result})
    if events_path:
        with open(events_path, newline='', encoding='utf-8-sig') as source, event_out.open('w', newline='', encoding='utf-8') as dest:
            reader = csv.DictReader(source)
            writer = csv.DictWriter(dest, fieldnames=reader.fieldnames + [f'velocidade_{k}' for k in fields[1:]])
            writer.writeheader()
            for row in reader:
                result = evaluate(grouped.get(row['track_id'], []), int(row['frame']))
                writer.writerow({**row, **{f'velocidade_{k}': result[k] for k in fields[1:]}})
    if video_path:
        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            raise ValueError('Vídeo não pôde ser aberto')
        fps = cap.get(cv2.CAP_PROP_FPS)
        size = (int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))
        if fps <= 0 or list(size) != data.get('resolucao'):
            cap.release()
            raise ValueError('FPS ou resolução incompatível com a calibração')
        writer = cv2.VideoWriter(str(video_out), cv2.VideoWriter_fourcc(*'mp4v'), fps, size)
        if not writer.isOpened():
            cap.release()
            raise ValueError('Não foi possível criar vídeo')
        try:
            index = 0
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                for track_id, point, row in by_frame.get(index, []):
                    result = evaluate(grouped[track_id], index)
                    speed = result['velocidade_kmh']
                    label = f'ID {track_id}: {speed:.1f} km/h EXP' if speed != '' else f'ID {track_id}: sem estimativa'
                    x1, y1, x2, y2 = (int(float(row[k])) for k in ('x1', 'y1', 'x2', 'y2'))
                    cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
                    cv2.putText(frame, label, (x1, max(15, y1 - 5)), cv2.FONT_HERSHEY_SIMPLEX, .45, (0, 255, 255), 2)
                writer.write(frame)
                index += 1
            if by_frame and max(by_frame) >= index:
                raise ValueError('CSV de trilhas contém quadro fora do vídeo')
        finally:
            cap.release()
            writer.release()
    return track_out, event_out, video_out
