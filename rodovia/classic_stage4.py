"""Etapa 4: experimentos MOG2 + tracking por centroide em vídeos gravados."""

import csv
import json
import re
import time
from pathlib import Path

import cv2

from .detectors.classic import ClassicDetector
from .tracker import CentroidTracker
from .classify import classify_classic


def default_roi_path(source):
    match = re.search(r'cam(\d+)', Path(source).stem, re.IGNORECASE)
    name = f'cam{match.group(1)}' if match else Path(source).stem
    return Path('config/mascaras') / f'{name}.json'


def _load_roi(path, width, height):
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    if [width, height] != [data.get('width'), data.get('height')]:
        raise ValueError(f'ROI {path}: resolução do vídeo diferente da configuração')
    polygon = data.get('polygon', [])
    if len(polygon) < 3:
        raise ValueError('A ROI precisa conter três ou mais pontos')
    return polygon


def select_roi(frame, path):
    """Clique esquerdo adiciona ponto; Enter confirma; r reinicia; Esc cancela."""
    polygon = []
    title = 'Selecionar pista: clique pontos | Enter salvar | r limpar | Esc cancelar'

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
            if polygon:
                pts = [(int(x), int(y)) for x, y in polygon]
                for p in pts:
                    cv2.circle(preview, p, 4, (0, 255, 255), -1)
                for a, b in zip(pts, pts[1:]):
                    cv2.line(preview, a, b, (0, 255, 255), 2)
                if len(pts) >= 3:
                    cv2.line(preview, pts[-1], pts[0], (0, 255, 255), 1)
            cv2.imshow(title, preview)
            key = cv2.waitKey(30) & 0xFF
            if key in (13, 10) and len(polygon) >= 3:
                path = Path(path)
                path.parent.mkdir(parents=True, exist_ok=True)
                height, width = frame.shape[:2]
                path.write_text(json.dumps({
                    'width': width, 'height': height, 'polygon': polygon
                }, indent=2), encoding='utf-8')
                return polygon
            if key == ord('r'):
                polygon.clear()
            if key == 27:
                raise RuntimeError('Seleção da região cancelada')
    finally:
        cv2.destroyWindow(title)


def load_frame_times(video_path):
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


def _annotate(frame, detections, tracker, polygon, frame_index):
    output = frame.copy()
    if polygon:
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
        show=False, show_mask=False):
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
            polygon = select_roi(first_frame, config_path)
        elif config_path.exists():
            polygon = _load_roi(config_path, width, height)
        else:
            polygon = None
            print(f'AVISO: sem máscara ROI ({config_path}); analisando a imagem inteira.')
        detector = ClassicDetector(min_area=min_area, warmup=warmup, roi_polygon=polygon)
        tracker = CentroidTracker(max_distance=max_distance, max_missing=max_missing)
        times = load_frame_times(source)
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
                overlay = _annotate(frame, detections, tracker, polygon, frame_index)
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
            'roi': str(config_path) if polygon else None,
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
