"""Etapa 6: vídeo YOLO11 + ByteTrack, sem contagem ou velocidade."""

import csv
import json
import time
from collections import defaultdict, deque
from pathlib import Path

import cv2
import numpy as np

from .classic_stage4 import default_roi_path, _load_roi, load_frame_times
from .detectors.yolo import YOLOByteTrackDetector
from .roi import contains


def is_inside_roi(det, polygon):
    """Usa o contato estimado com o asfalto (centro da base), não o centro da caixa."""
    if polygon is None:
        return True
    # Aceita também o formato legado usado diretamente por clientes externos.
    polygons = [polygon] if len(polygon) and isinstance(polygon[0][0], (int, float)) else polygon
    x, y = det.foot
    return contains(polygons, (float(x), float(y) - 1.0))


def annotate(frame, detections, polygon, paths, frame_index):
    out = frame.copy()
    if polygon is not None:
        for region in polygon:
            pts = np.asarray(region, dtype=np.int32).reshape((-1, 1, 2))
            cv2.polylines(out, [pts], True, (0, 220, 255), 2)
    for det in detections:
        x1, y1, x2, y2 = det.bbox
        cv2.rectangle(out, (x1, y1), (x2, y2), (40, 230, 65), 2)
        label = f'ID {det.track_id} {det.class_name} {det.confidence:.2f}'
        cv2.putText(out, label, (x1, max(15, y1 - 6)),
                    cv2.FONT_HERSHEY_SIMPLEX, .43, (10, 10, 10), 3)
        cv2.putText(out, label, (x1, max(15, y1 - 6)),
                    cv2.FONT_HERSHEY_SIMPLEX, .43, (255, 255, 255), 1)
        foot = (round(det.foot[0]), round(det.foot[1] - 1))
        cv2.circle(out, foot, 3, (230, 90, 255), -1)
        points = list(paths[det.track_id])
        for a, b in zip(points, points[1:]):
            cv2.line(out, a, b, (255, 170, 40), 2)
    cv2.rectangle(out, (0, 0), (250, 54), (0, 0, 0), -1)
    cv2.putText(out, f'YOLO11 + ByteTrack | frame {frame_index}', (6, 19),
                cv2.FONT_HERSHEY_SIMPLEX, .43, (255, 255, 255), 1)
    cv2.putText(out, f'Deteccoes na ROI: {len(detections)}', (6, 42),
                cv2.FONT_HERSHEY_SIMPLEX, .45, (255, 255, 255), 1)
    return out


def run(source, output=None, roi_path=None, ignore_roi=False, model_path='yolo11n.pt',
        conf=0.15, imgsz=640, device=None, max_frames=None, show=False,
        detector=None, times_path=None):
    source = Path(source)
    if not source.is_file():
        raise FileNotFoundError(f'Vídeo não encontrado: {source}')
    if max_frames is not None and max_frames < 1:
        raise ValueError('max_frames deve ser positivo')
    if roi_path and ignore_roi:
        raise ValueError('Escolha --roi ou --ignorar-roi, não ambos')
    cap = cv2.VideoCapture(str(source))
    if not cap.isOpened():
        raise RuntimeError(f'Não foi possível abrir o vídeo: {source}')
    writer = None
    count = 0
    seen_ids = set()
    counts_by_class = defaultdict(int)
    paths = defaultdict(lambda: deque(maxlen=30))
    start = time.perf_counter()
    inference_seconds = 0.0
    rows = 0
    try:
        ok, frame = cap.read()
        if not ok:
            raise RuntimeError(f'Vídeo sem quadros: {source}')
        height, width = frame.shape[:2]
        fps = float(cap.get(cv2.CAP_PROP_FPS))
        if not (0 < fps <= 120):
            raise ValueError('FPS nominal inválido no MP4')
        config = Path(roi_path) if roi_path else default_roi_path(source)
        if ignore_roi:
            polygon = None
        elif config.is_file():
            polygon = _load_roi(config, width, height)
        else:
            raise FileNotFoundError(
                f'ROI não encontrada em {config}. Use a mesma ROI do MOG2 '
                'ou --ignorar-roi para processar a imagem inteira.'
            )
        timestamps = load_frame_times(source, times_path)
        if timestamps is not None and max_frames is None:
            nframes = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            if nframes > 0 and len(timestamps) != nframes:
                raise ValueError(f'Divergência: {nframes} quadros no MP4 e '
                                 f'{len(timestamps)} timestamps no CSV')
        detector = detector or YOLOByteTrackDetector(
            model_path=model_path, conf=conf, imgsz=imgsz, device=device
        )
        out = Path(output) if output else Path('results') / f'{source.stem}_yolo11.mp4'
        out.parent.mkdir(parents=True, exist_ok=True)
        csv_out = out.with_name(out.stem + '_tracks.csv')
        summary_out = out.with_name(out.stem + '_resumo.json')
        writer = cv2.VideoWriter(str(out), cv2.VideoWriter_fourcc(*'mp4v'),
                                 fps, (width, height))
        if not writer.isOpened():
            raise RuntimeError(f'Não foi possível criar o vídeo: {out}')
        with csv_out.open('w', newline='', encoding='utf-8') as file:
            csv_writer = csv.writer(file)
            csv_writer.writerow([
                'frame', 'tempo_s', 'track_id', 'classe', 'classe_coco',
                'confianca', 'x1', 'y1', 'x2', 'y2',
                'centro_x', 'centro_y', 'pe_x', 'pe_y',
            ])
            while frame is not None and (max_frames is None or count < max_frames):
                if timestamps is not None and count >= len(timestamps):
                    raise ValueError('Mais quadros no vídeo do que timestamps no CSV')
                timestamp = (timestamps[count] if timestamps is not None
                             else count / fps)
                started = time.perf_counter()
                all_detections = detector.detect(frame)
                inference_seconds += time.perf_counter() - started
                detections = [det for det in all_detections
                              if is_inside_roi(det, polygon)]
                for det in detections:
                    seen_ids.add(det.track_id)
                    counts_by_class[det.class_name] += 1  # ocorrências por quadro
                    paths[det.track_id].append(
                        (round(det.foot[0]), round(det.foot[1] - 1))
                    )
                    x1, y1, x2, y2 = det.bbox
                    cx, cy = det.center
                    fx, fy = det.foot
                    csv_writer.writerow([
                        count, f'{timestamp:.4f}', det.track_id,
                        det.class_name, det.class_id, f'{det.confidence:.4f}',
                        x1, y1, x2, y2, f'{cx:.2f}', f'{cy:.2f}',
                        f'{fx:.2f}', f'{fy:.2f}',
                    ])
                    rows += 1
                annotated = annotate(frame, detections, polygon, paths, count)
                writer.write(annotated)
                if show:
                    cv2.imshow('Etapa 6 - YOLO11 + ByteTrack (q encerra)', annotated)
                    if cv2.waitKey(1) & 0xff == ord('q'):
                        count += 1
                        break
                count += 1
                ok, frame = cap.read()
                if not ok:
                    frame = None
        if timestamps is not None and max_frames is None and count != len(timestamps):
            raise ValueError(f'Divergência: {count} quadros processados, '
                             f'{len(timestamps)} timestamps')
        elapsed = max(time.perf_counter() - start, 1e-9)
        summary = {
            'etapa': 6, 'metodo': 'YOLO11 + ByteTrack',
            'modelo': model_path, 'conf': conf, 'imgsz': imgsz,
            'dispositivo_solicitado': device or 'automatico',
            'fonte': str(source), 'frames_processados': count,
            'resolucao': [width, height], 'fps_mp4': fps,
            'timestamp_origem': ('CSV da gravacao' if timestamps is not None
                                 else 'FPS nominal do MP4 (fallback)'),
            'fps_processamento': round(count / elapsed, 2),
            'fps_inferencia': round(count / max(inference_seconds, 1e-9), 2),
            'deteccoes_registradas': rows,
            'ids_distintos_observados': len(seen_ids),
            'observacoes_por_classe': dict(counts_by_class),
            'roi': None if ignore_roi else str(config),
            'video_saida': str(out), 'csv_trilhas': str(csv_out),
            'aviso': 'IDs e ocorrencias NAO representam contagem de veiculos. '
                     'Ainda nao ha linha de contagem, ground truth ou velocidade.',
        }
        summary_out.write_text(json.dumps(summary, indent=2, ensure_ascii=False),
                               encoding='utf-8')
        summary['resumo'] = str(summary_out)
        return summary
    finally:
        cap.release()
        if writer is not None:
            writer.release()
        if show:
            cv2.destroyAllWindows()
