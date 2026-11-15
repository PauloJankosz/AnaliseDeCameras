import json
from pathlib import Path

import cv2
import numpy as np

from .source import VideoSource

CALIB_DIR = Path('config/calibracao')
POINT_NAMES = ['longe, esquerda', 'longe, direita', 'perto, direita', 'perto, esquerda']
PX_PER_M = 12


class Calibration:
    def __init__(self, homography):
        self.homography = np.asarray(homography, dtype=np.float64)
        if self.homography.shape != (3, 3) or not np.isfinite(self.homography).all():
            raise ValueError('Homografia inválida.')

    @classmethod
    def from_points(cls, image_points, world_points):
        if len(image_points) != len(world_points) or len(image_points) < 4:
            raise ValueError('São necessários pelo menos quatro pares de pontos.')
        h, _ = cv2.findHomography(np.float32(image_points), np.float32(world_points))
        if h is None or abs(np.linalg.det(h)) < 1e-12:
            raise ValueError('Não foi possível calcular a homografia. Verifique se há três pontos alinhados.')
        return cls(h)

    @classmethod
    def load(cls, name_or_path):
        path = Path(name_or_path)
        if not path.suffix:
            path = CALIB_DIR / f'{name_or_path}.json'
        return cls(json.loads(path.read_text(encoding='utf-8'))['homografia'])

    def to_world(self, points):
        pts = np.asarray(points, dtype=np.float64).reshape(-1, 1, 2)
        return cv2.perspectiveTransform(pts, self.homography).reshape(-1, 2)

    def distance(self, p1, p2):
        a, b = self.to_world([p1, p2])
        return float(np.linalg.norm(a - b))

    def area(self, contour):
        return float(cv2.contourArea(self.to_world(contour).astype(np.float32)))

    def top_view(self, frame, bounds, px_per_m=PX_PER_M):
        x0, y0, x1, y1 = bounds
        scale = np.array([[px_per_m, 0, -x0 * px_per_m],
                          [0, px_per_m, -y0 * px_per_m],
                          [0, 0, 1]])
        size = (int((x1 - x0) * px_per_m), int((y1 - y0) * px_per_m))
        return cv2.warpPerspective(frame, scale @ self.homography, size)


def rectangle(width_m, length_m):
    return [(0, 0), (width_m, 0), (width_m, length_m), (0, length_m)]


def view_bounds(width_m, length_m):
    margin = 2 * width_m
    return (-margin, -length_m, width_m + margin, 1.5 * length_m)


def background_frame(source, samples=60, step=5):
    frames = []
    with VideoSource(source) as video:
        for i in range(samples * step):
            frame = video.read()
            if frame is None:
                break
            if i % step == 0:
                frames.append(frame)
    if not frames:
        raise RuntimeError(f'Nenhum quadro lido de {source}')
    return np.median(np.stack(frames), axis=0).astype(np.uint8)


def calibration_name(source):
    source = str(source)
    if source.isdigit():
        return f'cam{source}'
    info = Path(source).with_suffix('.json')
    if info.exists():
        fonte = json.loads(info.read_text(encoding='utf-8')).get('fonte', '')
        if fonte.isdigit():
            return f'cam{fonte}'
    return Path(source).stem


class PointPicker:
    def __init__(self, frame, width_m, length_m):
        self.frame = frame
        self.world = rectangle(width_m, length_m)
        self.bounds = view_bounds(width_m, length_m)
        self.points = []
        self.measures = []
        self.calibration = None

    def on_mouse(self, event, x, y, *_):
        if event == cv2.EVENT_LBUTTONDOWN:
            if len(self.points) < 4:
                self.points.append((x, y))
            else:
                self.measures.append((x, y))
        elif event == cv2.EVENT_RBUTTONDOWN:
            if self.measures:
                self.measures.pop()
            elif self.points:
                self.points.pop()
        else:
            return
        self._update()

    def _update(self):
        self.calibration = None
        if len(self.points) == 4:
            try:
                self.calibration = Calibration.from_points(self.points, self.world)
            except ValueError:
                pass

    def render(self):
        img = self.frame.copy()
        if len(self.points) > 1:
            closed = len(self.points) == 4
            cv2.polylines(img, [np.int32(self.points)], closed, (0, 255, 255), 1)
        for i, p in enumerate(self.points):
            cv2.circle(img, p, 4, (0, 0, 255), -1)
            cv2.putText(img, str(i + 1), (p[0] + 6, p[1] - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
        for p in self.measures:
            cv2.circle(img, p, 3, (255, 128, 0), -1)
        if self.calibration:
            for a, b in zip(self.measures[0::2], self.measures[1::2]):
                cv2.line(img, a, b, (255, 128, 0), 2)
                cv2.putText(img, f'{self.calibration.distance(a, b):.2f} m', (b[0] + 6, b[1]),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 128, 0), 2)
        if len(self.points) < 4:
            status = f'Ponto {len(self.points) + 1}: {POINT_NAMES[len(self.points)]}'
        elif self.calibration:
            status = 'Enter salva | cliques medem distancias | botao direito desfaz'
        else:
            status = 'Pontos invalidos, desfaca com o botao direito'
        cv2.rectangle(img, (0, img.shape[0] - 26), (img.shape[1], img.shape[0]), (0, 0, 0), -1)
        cv2.putText(img, status, (8, img.shape[0] - 8),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        return img

    def render_top_view(self):
        view = self.calibration.top_view(self.frame, self.bounds)
        x0, y0 = self.bounds[:2]
        corners = [(int((x - x0) * PX_PER_M), int((y - y0) * PX_PER_M)) for x, y in self.world]
        cv2.polylines(view, [np.int32(corners)], True, (0, 255, 255), 1)
        return view


def pick_points(frame, width_m, length_m):
    picker = PointPicker(frame, width_m, length_m)
    window = 'Calibracao'
    cv2.namedWindow(window)
    cv2.setMouseCallback(window, picker.on_mouse)
    top_open = False
    try:
        while True:
            cv2.imshow(window, picker.render())
            if picker.calibration:
                cv2.imshow('Vista de cima', picker.render_top_view())
                top_open = True
            elif top_open:
                cv2.destroyWindow('Vista de cima')
                top_open = False
            key = cv2.waitKey(30) & 0xFF
            if key in (13, ord('s')) and picker.calibration:
                return picker
            if key in (27, ord('q')) or cv2.getWindowProperty(window, cv2.WND_PROP_VISIBLE) < 1:
                return None
    finally:
        cv2.destroyAllWindows()


def calibrate(source, width_m, length_m, name=None):
    name = name or calibration_name(source)
    print('Calculando a imagem de fundo (mediana dos quadros)...')
    frame = background_frame(source)
    print(f'Marque um retângulo de {width_m} m de largura por {length_m} m de comprimento na pista,')
    print('na ordem: ' + '; '.join(f'{i + 1} {n}' for i, n in enumerate(POINT_NAMES)) + '.')
    picker = pick_points(frame, width_m, length_m)
    if picker is None:
        print('Calibração cancelada.')
        return None

    CALIB_DIR.mkdir(parents=True, exist_ok=True)
    path = CALIB_DIR / f'{name}.json'
    data = {
        'fonte': str(source),
        'resolucao': [frame.shape[1], frame.shape[0]],
        'largura_m': width_m,
        'comprimento_m': length_m,
        'pontos_imagem': [list(map(int, p)) for p in picker.points],
        'pontos_mundo_m': [list(map(float, p)) for p in picker.world],
        'homografia': picker.calibration.homography.tolist(),
    }
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    cv2.imwrite(str(CALIB_DIR / f'{name}_pontos.jpg'), picker.render())
    cv2.imwrite(str(CALIB_DIR / f'{name}_vista_cima.jpg'), picker.render_top_view())
    return path
