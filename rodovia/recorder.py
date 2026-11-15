import csv
import json
from datetime import datetime
from pathlib import Path

import cv2

from .source import VideoSource, find_camera

CLIPS_DIR = Path('data/clips')


def default_output(source):
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    name = f'cam{source}' if str(source).isdigit() else Path(str(source)).stem
    return CLIPS_DIR / f'{name}_{stamp}.mp4'


def timestamps_path(video_path):
    video_path = Path(video_path)
    return video_path.with_name(f'{video_path.stem}_tempos.csv')


def record(source, output=None, seconds=180, show=False):
    if seconds <= 0:
        raise ValueError('A duração deve ser positiva.')
    output = Path(output) if output else default_output(source)
    output.parent.mkdir(parents=True, exist_ok=True)

    started_at = datetime.now()
    times = []
    writer = None
    with VideoSource(source) as video:
        fps = video.fps
        try:
            while not times or times[-1] - times[0] < seconds * 1000:
                frame = video.read()
                if frame is None:
                    break
                if writer is None:
                    h, w = frame.shape[:2]
                    writer = cv2.VideoWriter(str(output), cv2.VideoWriter_fourcc(*'mp4v'), fps, (w, h))
                    if not writer.isOpened():
                        raise RuntimeError(f'Não foi possível criar {output}')
                writer.write(frame)
                times.append(video.time_ms)
                if show:
                    cv2.imshow('Gravando (q para parar)', frame)
                    if cv2.waitKey(1) & 0xFF == ord('q'):
                        break
        except KeyboardInterrupt:
            print('Gravação interrompida.')
        finally:
            if writer is not None:
                writer.release()
            if show:
                cv2.destroyAllWindows()
        reconnections = video.reconnections

    if not times:
        output.unlink(missing_ok=True)
        raise RuntimeError('Nenhum quadro foi gravado.')

    with timestamps_path(output).open('w', newline='', encoding='utf-8') as f:
        rows = csv.writer(f)
        rows.writerow(['quadro', 'tempo_s'])
        rows.writerows((i, round((t - times[0]) / 1000, 4)) for i, t in enumerate(times))

    duration_s = (times[-1] - times[0]) / 1000
    expected = round(duration_s * fps) + 1
    info = {
        'video': output.name,
        'fonte': str(source),
        'camera': find_camera(source) if str(source).isdigit() else None,
        'inicio': started_at.isoformat(timespec='seconds'),
        'resolucao': [w, h],
        'quadros': len(times),
        'duracao_s': round(duration_s, 2),
        'fps_nominal': fps,
        'fps_efetivo': round((len(times) - 1) / duration_s, 2) if duration_s > 0 else None,
        'quadros_perdidos': max(0, expected - len(times)),
        'reconexoes': reconnections,
    }
    output.with_suffix('.json').write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding='utf-8')
    return info
