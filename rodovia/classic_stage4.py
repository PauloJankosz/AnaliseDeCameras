"""Etapa 4: experimentos MOG2 + tracking por centroide em vídeos gravados."""

import csv
import json
import re
import time
from pathlib import Path

import cv2
import numpy as np

from .detectors.classic import ClassicDetector
from .tracker import CentroidTracker
from .classify import classify_classic
from .roi import load_roi, roi_mask, validate_polygon


def default_roi_path(source):
    match = re.search(r'cam(\d+)', Path(source).stem, re.IGNORECASE)
    name = f'cam{match.group(1)}' if match else Path(source).stem
    return Path('config/mascaras') / f'{name}.json'


def _load_roi(path, width, height):
    return load_roi(path, width, height)


def select_roi(frame, path, num_polygons=1):
    """Enter confirma cada região; grava somente após todas serem validadas."""
    if num_polygons < 1:
        raise ValueError('A quantidade de regiões deve ser positiva')
    polygons, polygon = [], []
    message = ''
    title = 'ROI: clique | Enter confirma | direito desfaz | r limpa | u anterior | Esc cancela'

    def on_mouse(event, x, y, _flags, _userdata):
        if event == cv2.EVENT_LBUTTONDOWN:
            polygon.append([x, y])
        elif event == cv2.EVENT_RBUTTONDOWN and polygon:
            polygon.pop()

    cv2.namedWindow(title, cv2.WINDOW_NORMAL)
    cv2.setMouseCallback(title, on_mouse)
    try:
        while True:
            preview = frame.copy()
            for completed in polygons:
                pts = np.asarray(completed, dtype=np.int32)
                cv2.polylines(preview, [pts], True, (0, 255, 0), 2)
            if polygon:
                pts = [(int(x), int(y)) for x, y in polygon]
                for p in pts:
                    cv2.circle(preview, p, 4, (0, 255, 255), -1)
                for a, b in zip(pts, pts[1:]):
                    cv2.line(preview, a, b, (0, 255, 255), 2)
                if len(pts) >= 3:
                    cv2.line(preview, pts[-1], pts[0], (0, 255, 255), 1)
            cv2.rectangle(preview, (0, 0), (preview.shape[1] - 1, 44), (0, 0, 0), -1)
            cv2.putText(preview, f'Regiao {len(polygons)+1}/{num_polygons} | Enter confirma | Esc cancela',
                        (5, 17), cv2.FONT_HERSHEY_SIMPLEX, .42, (255, 255, 255), 1)
            cv2.putText(preview, message, (5, 36), cv2.FONT_HERSHEY_SIMPLEX, .4, (0, 180, 255), 1)
            cv2.imshow(title, preview)
            key = cv2.waitKey(30) & 0xFF
            if key in (13, 10):
                height, width = frame.shape[:2]
                try:
                    validated = validate_polygon(polygon, width, height)
                except ValueError as exc:
                    message = 'Poligono invalido: veja terminal'
                    print(f'Polígono {len(polygons)+1} inválido: {exc}')
                    continue
                polygons.append(validated)
                polygon.clear()
                message = ''
                if len(polygons) == num_polygons:
                    path = Path(path)
                    path.parent.mkdir(parents=True, exist_ok=True)
                    data = {'width': width, 'height': height}
                    data['polygon' if num_polygons == 1 else 'polygons'] = polygons[0] if num_polygons == 1 else polygons
                    path.write_text(json.dumps(data, indent=2), encoding='utf-8')
                    return polygons
            if key == ord('r'):
                polygon.clear()
                message = ''
            if key == ord('u') and polygons:
                if polygon:
                    message = 'Limpe a regiao atual com r antes de voltar'
                else:
                    polygon[:] = polygons.pop()
                    message = ''
            if key == 27 or cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) < 1:
                raise RuntimeError('Seleção da região cancelada')
    finally:
        cv2.destroyWindow(title)


def load_frame_times(video_path, times_path=None):
    if times_path is not None:
        from .speed import load_times
        return load_times(times_path)
    path = Path(video_path)
    csv_path = path.with_name(f'{path.stem}_tempos.csv')
    if not csv_path.exists():
        return None
    times = []
    with csv_path.open(newline='', encoding='utf-8') as file:
        for expected, row in enumerate(csv.DictReader(file)):
            if int(row['quadro']) != expected:
                raise ValueError(f'{csv_path}: índice de quadro inesperado na linha {expected + 2}')
            t = float(row['tempo_s'])
            if times and t <= times[-1]:
                raise ValueError(f'{csv_path}: timestamps não crescentes')
            times.append(t)
    if not times:
        raise ValueError(f'{csv_path}: sem timestamps')
    return times


def _annotate(frame, detections, tracker, polygons, frame_index):
    output = frame.copy()
    for polygon in polygons or []:
        points = [(int(x), int(y)) for x, y in polygon]
        for a, b in zip(points, points[1:] + points[:1]):
            cv2.line(output, a, b, (0, 220, 255), 2)
    for det in detections:
        x1, y1, x2, y2 = det.bbox
        cv2.rectangle(output, (x1, y1), (x2, y2), (40, 240, 70), 2)
        label = f'ID {det.track_id} {classify_classic(det.bbox, (frame.shape[1], frame.shape[0]))}'
        cv2.putText(output, label, (x1, max(17, y1 - 5)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.48, (255, 255, 255), 2)
        cv2.putText(output, label, (x1, max(17, y1 - 5)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.48, (20, 90, 20), 1)
        path = tracker.tracks[det.track_id].path
        for a, b in zip(path, path[1:]):
            cv2.line(output, tuple(map(int, a)), tuple(map(int, b)), (255, 160, 20), 2)
    cv2.rectangle(output, (0, 0), (240, 51), (0, 0, 0), -1)
    cv2.putText(output, f'MOG2 + centroide | frame {frame_index}', (7, 19),
                cv2.FONT_HERSHEY_SIMPLEX, 0.43, (255, 255, 255), 1)
    cv2.putText(output, f'Deteccoes no quadro: {len(detections)}', (7, 41),
                cv2.FONT_HERSHEY_SIMPLEX, 0.48, (255, 255, 255), 1)
    return output


def run(source, output=None, roi_path=None, choose_roi=False, min_area=150,
        max_distance=65, warmup=30, max_missing=10, max_frames=None,
        show=False, show_mask=False, num_rois=1, times_path=None):
    source = Path(source)
    if not source.is_file():
        raise FileNotFoundError(f'Vídeo não encontrado: {source}')
    if max_frames is not None and max_frames < 1:
        raise ValueError('max_frames deve ser positivo')
    cap = cv2.VideoCapture(str(source))
    if not cap.isOpened():
        raise RuntimeError(f'Não foi possível abrir o vídeo: {source}')
    writer = None
    rows = 0
    frame_index = 0
    start = time.perf_counter()
    try:
        ok, first_frame = cap.read()
        if not ok:
            raise RuntimeError(f'Vídeo sem quadros: {source}')
        height, width = first_frame.shape[:2]
        fps = float(cap.get(cv2.CAP_PROP_FPS))
        if fps <= 0 or fps > 120:
            raise ValueError('FPS inválido no vídeo; informe um arquivo MP4 válido')
        config_path = Path(roi_path) if roi_path else default_roi_path(source)
        if choose_roi:
            polygons = select_roi(first_frame, config_path, num_rois)
        elif config_path.exists():
            polygons = _load_roi(config_path, width, height)
        else:
            polygons = None
            print(f'AVISO: sem máscara ROI ({config_path}); analisando a imagem inteira.')
        detector = ClassicDetector(min_area=min_area, warmup=warmup,
                                   roi_polygon=polygons[0] if polygons else None)
        if polygons and len(polygons) > 1:
            # Fornece ao detector a união já rasterizada usando o cache existente;
            # o código de detecção permanece inalterado.
            detector._roi_mask = roi_mask(polygons, width, height)
            detector._roi_shape = (height, width)
        tracker = CentroidTracker(max_distance=max_distance, max_missing=max_missing)
        times = load_frame_times(source, times_path)
        out = Path(output) if output else Path('results') / f'{source.stem}_classico.mp4'
        out.parent.mkdir(parents=True, exist_ok=True)
        csv_path = out.with_name(out.stem + '_tracks.csv')
        summary_path = out.with_name(out.stem + '_resumo.json')
        writer = cv2.VideoWriter(str(out), cv2.VideoWriter_fourcc(*'mp4v'), fps, (width, height))
        if not writer.isOpened():
            raise RuntimeError(f'Não foi possível criar o vídeo: {out}')
        seen_detection_frames = 0
        with csv_path.open('w', newline='', encoding='utf-8') as f:
            log = csv.writer(f)
            log.writerow(['frame', 'tempo_s', 'track_id', 'x1', 'y1', 'x2', 'y2', 'centro_x', 'centro_y', 'classe'])
            frame = first_frame
            while frame is not None and (max_frames is None or frame_index < max_frames):
                if times is not None and frame_index >= len(times):
                    raise ValueError('O vídeo possui mais quadros do que o CSV de timestamps')
                timestamp = times[frame_index] if times is not None else frame_index / fps
                detections = tracker.update(detector.detect(frame), frame_index)
                if detections:
                    seen_detection_frames += 1
                for item in detections:
                    x1, y1, x2, y2 = item.bbox
                    cx, cy = item.center
                    log.writerow([frame_index, f'{timestamp:.4f}', item.track_id,
                                  x1, y1, x2, y2, f'{cx:.2f}', f'{cy:.2f}',
                                  classify_classic(item.bbox, (width, height))])
                    rows += 1
                overlay = _annotate(frame, detections, tracker, polygons, frame_index)
                writer.write(overlay)
                if show:
                    cv2.imshow('Etapa 4 - rastreamento classico (q = sair)', overlay)
                    if show_mask:
                        cv2.imshow('MOG2 - mascara', detector.last_mask)
                    if cv2.waitKey(1) & 0xFF == ord('q'):
                        frame_index += 1
                        break
                frame_index += 1
                ok, frame = cap.read()
                if not ok:
                    frame = None
        if times is not None and max_frames is None and frame_index != len(times):
            raise ValueError(f'Divergência: {frame_index} quadros processados; '
                             f'{len(times)} timestamps disponíveis')
        summary = {
            'etapa': 4, 'metodo': 'MOG2 + centroide', 'fonte': str(source),
            'frames_processados': frame_index, 'resolucao': [width, height],
            'fps_mp4': fps, 'timestamp_origem': 'CSV da gravação' if times is not None else 'FPS nominal do MP4',
            'fps_processamento': round(frame_index / max(time.perf_counter() - start, 1e-9), 2),
            'deteccoes_registradas': rows, 'quadros_com_deteccao': seen_detection_frames,
            'ids_criados': tracker.next_id - 1,
            'roi': str(config_path) if polygons else None,
            'video_saida': str(out), 'csv_trilhas': str(csv_path),
            'aviso': 'IDs não equivalem a veículos contados. Classes são heurísticas experimentais; '
                     'caixas ambíguas são indeterminadas. Não produz velocidade.'
        }
        summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
        summary['resumo'] = str(summary_path)
        return summary
    finally:
        cap.release()
        if writer is not None:
            writer.release()
        if show:
            cv2.destroyAllWindows()
