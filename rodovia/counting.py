"""Contagem por cruzamento de segmento, independente dos detectores."""
import csv
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont


VEHICLE_CLASSES = ('carro', 'moto', 'onibus', 'caminhao')


class ClassVotes:
    """Votos causais por ID; rótulos ausentes ou indeterminados não votam."""
    def __init__(self, min_observations=3, min_agreement=0.7):
        if min_observations < 1 or not 0.5 <= min_agreement <= 1:
            raise ValueError('Mínimo de observações deve ser positivo e concordância estar entre 0,5 e 1')
        self.min_observations = min_observations
        self.min_agreement = min_agreement
        self.votes = defaultdict(Counter)

    def update(self, track_id, label):
        label = (label or '').strip()
        if label in VEHICLE_CLASSES:
            self.votes[track_id][label] += 1
        votes = self.votes[track_id]
        total = sum(votes.values())
        if total < self.min_observations:
            return 'indeterminado'
        ranked = votes.most_common()
        label, count = ranked[0]
        if count * 2 <= total or count / total < self.min_agreement:
            return 'indeterminado'
        return label


def draw_count_panel(frame, counter, has_classes):
    """Desenha texto Unicode sobre um painel preto opaco."""
    lines = [f'Total: {counter.total}']
    if has_classes:
        lines.append('  '.join(f'{label}: {counter.classes[key]}' for key, label in
                              zip(VEHICLE_CLASSES, ('carro', 'moto', 'ônibus', 'caminhão'))))
        if counter.classes['indeterminado']:
            lines.append(f"indeterminado: {counter.classes['indeterminado']}")
    else:
        lines.append('Classificação: indisponível')
    font = ImageFont.load_default()
    probe = ImageDraw.Draw(Image.new('RGB', (1, 1)))
    boxes = [probe.textbbox((0, 0), line, font=font) for line in lines]
    line_height = max(b[3] - b[1] for b in boxes) + 8
    width = min(frame.shape[1], max(b[2] - b[0] for b in boxes) + 20)
    height = min(frame.shape[0], line_height * len(lines) + 10)
    panel = Image.new('RGB', (width, height), (0, 0, 0))
    draw = ImageDraw.Draw(panel)
    for i, line in enumerate(lines):
        draw.text((10, 5 + i * line_height), line, font=font, fill=(255, 255, 0))
    frame[:height, :width] = cv2.cvtColor(np.asarray(panel), cv2.COLOR_RGB2BGR)


class LineCounter:
    def __init__(self, a, b, direction='negativo-positivo', hysteresis=5):
        self.a, self.b = tuple(a), tuple(b)
        self.length = math.dist(a, b)
        if not self.length or hysteresis < 0:
            raise ValueError('Linha inválida ou histerese negativa')
        if direction not in ('negativo-positivo', 'positivo-negativo'):
            raise ValueError('Sentido inválido')
        self.direction, self.hysteresis = direction, hysteresis
        self.states, self.counted = {}, set()
        self.total, self.classes = 0, Counter()

    def update(self, track_id, point, frame, timestamp, class_name=''):
        x, y = point
        ax, ay = self.a
        dx, dy = self.b[0] - ax, self.b[1] - ay
        distance = (dx * (y - ay) - dy * (x - ax)) / self.length
        side = 1 if distance > self.hysteresis else -1 if distance < -self.hysteresis else 0
        if not side:
            return None
        previous = self.states.get(track_id)
        self.states[track_id] = (side, point, distance)
        if previous is None or previous[0] == side or track_id in self.counted:
            return None
        old_side, old_point, old_distance = previous
        t = old_distance / (old_distance - distance)
        cross = (old_point[0] + t * (x - old_point[0]), old_point[1] + t * (y - old_point[1]))
        along = ((cross[0] - ax) * dx + (cross[1] - ay) * dy) / self.length**2
        sense = 'negativo-positivo' if old_side < side else 'positivo-negativo'
        if not 0 <= along <= 1 or sense != self.direction:
            return None
        self.counted.add(track_id)
        self.total += 1
        if class_name:
            self.classes[class_name] += 1
        return (track_id, frame, timestamp, sense, class_name)


def choose_line(video, output):
    cap = cv2.VideoCapture(str(video))
    ok, frame = cap.read()
    cap.release()
    if not ok:
        raise ValueError('Não foi possível ler o primeiro quadro')
    points = []
    def mouse(event, x, y, *_):
        if event == cv2.EVENT_LBUTTONDOWN and len(points) < 2:
            points.append((x, y))
        elif event == cv2.EVENT_RBUTTONDOWN and points:
            points.pop()
    name = 'Linha: dois cliques; Enter salva; direito desfaz; Esc cancela'
    cv2.namedWindow(name)
    cv2.setMouseCallback(name, mouse)
    try:
        while True:
            view = frame.copy()
            for p in points:
                cv2.circle(view, p, 4, (0, 0, 255), -1)
            if len(points) == 2:
                cv2.arrowedLine(view, points[0], points[1], (0, 255, 255), 2)
            cv2.imshow(name, view)
            key = cv2.waitKey(30) & 255
            if key == 27 or cv2.getWindowProperty(name, cv2.WND_PROP_VISIBLE) < 1:
                return False
            if key in (10, 13) and len(points) == 2 and points[0] != points[1]:
                path = Path(output)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps({'pontos': points, 'resolucao': [frame.shape[1], frame.shape[0]]}, indent=2), encoding='utf-8')
                return True
    finally:
        cv2.destroyWindow(name)


def run(video, tracks, line_file, output, direction, hysteresis,
        min_observations=3, min_agreement=0.7):
    out = Path(output)
    events = out.with_name(out.stem + '_eventos.csv')
    inputs = {Path(p).resolve() for p in (video, tracks, line_file)}
    if out.resolve() in inputs or events.resolve() in inputs:
        raise ValueError('Os arquivos de saída não podem sobrescrever as entradas')
    config = json.loads(Path(line_file).read_text(encoding='utf-8'))
    counter = LineCounter(*config['pontos'], direction, hysteresis)
    votes = ClassVotes(min_observations, min_agreement)
    rows = defaultdict(list)
    has_classes = False
    with open(tracks, newline='', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        required = {'frame', 'tempo_s', 'track_id', 'x1', 'y1', 'x2', 'y2'}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError('CSV de trajetórias sem colunas obrigatórias')
        class_column = 'classe' in reader.fieldnames
        for row in reader:
            has_classes |= (row.get('classe') or '').strip() in VEHICLE_CLASSES
            rows[int(row['frame'])].append(row)
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise ValueError('Não foi possível abrir o vídeo')
    fps = cap.get(cv2.CAP_PROP_FPS)
    width, height = int(cap.get(3)), int(cap.get(4))
    if fps <= 0 or config.get('resolucao') != [width, height]:
        cap.release()
        raise ValueError('FPS inválido ou resolução diferente da linha')
    out.parent.mkdir(parents=True, exist_ok=True)
    writer = cv2.VideoWriter(str(out), cv2.VideoWriter_fourcc(*'mp4v'), fps, (width, height))
    if not writer.isOpened():
        cap.release()
        raise ValueError('Não foi possível criar o vídeo de saída')
    try:
        with events.open('w', newline='', encoding='utf-8') as f:
            log = csv.writer(f)
            log.writerow(['track_id', 'frame', 'tempo_s', 'sentido', 'classe'])
            index = 0
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                for row in rows.pop(index, []):
                    x1, y1, x2, y2 = (float(row[k]) for k in ('x1', 'y1', 'x2', 'y2'))
                    point = ((x1 + x2) / 2, y2)
                    cls = row.get('classe', '')
                    aggregate = votes.update(row['track_id'], cls) if class_column else ''
                    event = counter.update(row['track_id'], point, index, row['tempo_s'], aggregate)
                    if event:
                        log.writerow(event)
                    cv2.rectangle(frame, (int(x1), int(y1)), (int(x2), int(y2)), (0, 255, 0), 2)
                    cv2.circle(frame, tuple(map(round, point)), 3, (0, 0, 255), -1)
                    cv2.putText(frame, f"ID {row['track_id']} {aggregate}", (int(x1), max(15, int(y1)-5)), cv2.FONT_HERSHEY_SIMPLEX, .5, (0, 255, 0), 1)
                cv2.arrowedLine(frame, tuple(config['pontos'][0]), tuple(config['pontos'][1]), (0, 255, 255), 2)
                draw_count_panel(frame, counter, has_classes)
                writer.write(frame)
                index += 1
            if rows:
                raise ValueError('CSV contém quadros fora do vídeo')
    finally:
        writer.release()
        cap.release()
    return counter.total, events
