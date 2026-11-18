"""Gera pranchas para revisão humana; não modifica eventos nem associações."""
import csv
import json
from pathlib import Path

import cv2

VIDEO = Path('data/clips/cam34_20261118_111459.mp4')
LINE = Path('config/mascaras/cam34_linha.json')
TIMES = Path('data/clips/cam34_20261118_111459_tempos.csv')
OUT = Path('results/cam34_auditoria_visual')
CASES = {
    'm033_m034_yolo': ('results/cam34_yolo_tracks.csv', ['594', '701'], [2089, 2099, 2104, 2107, 2111, 2121]),
    'm033_m034_classico': ('results/cam34_classico_tracks.csv', ['372', '377'], [2089, 2099, 2104, 2107, 2111, 2121]),
    'classico_173': ('results/cam34_classico_tracks.csv', ['173'], [1167, 1177, 1178, 1188, 1198, 1208]),
    'classico_371': ('results/cam34_classico_tracks.csv', ['371'], [1931, 1941, 1942, 1946, 1951, 1961]),
}
COLORS = [(0, 220, 255), (255, 100, 255)]


def main():
    if OUT.exists():
        raise ValueError(f'Diretório já existe: {OUT}; preserve ou renomeie antes de repetir')
    with TIMES.open(newline='', encoding='utf-8-sig') as f:
        times = {int(r['quadro']): r['tempo_s'] for r in csv.DictReader(f)}
    line = json.loads(LINE.read_text())['pontos']
    capture = cv2.VideoCapture(str(VIDEO))
    if not capture.isOpened():
        raise ValueError(f'Não foi possível abrir {VIDEO}')
    OUT.mkdir(parents=True)
    try:
        for name, (path, ids, frames) in CASES.items():
            tracks = {ident: {} for ident in ids}
            with open(path, newline='', encoding='utf-8-sig') as f:
                for r in csv.DictReader(f):
                    if r['track_id'] in tracks:
                        tracks[r['track_id']][int(r['frame'])] = r
            tiles = []
            for frame in frames:
                if frame not in times:
                    raise ValueError(f'Timestamp ausente no quadro {frame}')
                capture.set(cv2.CAP_PROP_POS_FRAMES, frame)
                ok, image = capture.read()
                if not ok:
                    raise ValueError(f'Quadro {frame} indisponível')
                cv2.line(image, tuple(line[0]), tuple(line[1]), (0, 0, 255), 3)
                labels = []
                for ident, color in zip(ids, COLORS):
                    rows = tracks[ident]
                    points = []
                    for f in sorted(rows):
                        if frame - 30 <= f <= frame:
                            r = rows[f]
                            points.append(((int(r['x1']) + int(r['x2'])) // 2, int(r['y2'])))
                    for p, q in zip(points, points[1:]):
                        cv2.line(image, p, q, color, 2)
                    r = rows.get(frame)
                    if r:
                        p, q = (int(r['x1']), int(r['y1'])), (int(r['x2']), int(r['y2']))
                        cv2.rectangle(image, p, q, color, 3)
                        cv2.putText(image, ident, (p[0], max(25, p[1]-7)), cv2.FONT_HERSHEY_SIMPLEX, .8, color, 2)
                    labels.append(f'{ident}: {"presente" if r else "ausente"}')
                cv2.rectangle(image, (0, 0), (1280, 40), (0, 0, 0), -1)
                text = f'Frame {frame}  t={times[frame]} s  ' + ' | '.join(labels)
                cv2.putText(image, text, (12, 27), cv2.FONT_HERSHEY_SIMPLEX, .7, (255, 255, 255), 2)
                tiles.append(cv2.resize(image, (640, 512)))
            sheet = cv2.vconcat([cv2.hconcat(tiles[i:i+2]) for i in range(0, len(tiles), 2)])
            if not cv2.imwrite(str(OUT / f'{name}.png'), sheet):
                raise ValueError('Falha ao escrever prancha')
            print(OUT / f'{name}.png')
    finally:
        capture.release()


if __name__ == '__main__':
    main()
