"""Mede a distância entre L1 e L2 da câmera 32 em ciclos do tracejado da divisória de faixas."""
import argparse
from pathlib import Path

import cv2
import numpy as np

from .source import VideoSource
from .two_line_speed import DISTANCE, LINES

RECORDING = 'data/clips/cam32_20261115_084329.mp4'
DASH_LINE = ((195.0, 287.0), (417.0, 170.0))
EDGE_LINE = ((315.0, 300.0), (505.0, 161.0))
CYCLES_M = {'16 m do manual do DER-SP (4 m + 12 m)': 16, f'{DISTANCE} m medidos no Google Earth': DISTANCE}


def background(source, frames=120):
    images = []
    with VideoSource(source) as video:
        for _ in range(frames):
            frame = video.read()
            if frame is None:
                break
            images.append(frame)
    if not images:
        raise ValueError('Nenhum quadro lido da fonte')
    return np.median(np.stack(images), axis=0).astype(np.uint8)


def dash_runs(gray, start, direction, length=460, step=.5, half_width=2):
    normal = np.array([-direction[1], direction[0]])
    ts = np.arange(-20, length, step)
    profile = np.array([max(cv2.getRectSubPix(gray, (1, 1), tuple(map(float, start + t * direction + o * normal)))[0, 0]
                            for o in np.arange(-half_width, half_width + step, step)) for t in ts])
    base = np.median(profile)
    bright = profile > base + .3 * (profile.max() - base)
    runs, begin = [], None
    for t, on in zip(ts, bright):
        if on and begin is None:
            begin = float(t)
        elif not on and begin is not None:
            if t - begin >= 3:
                runs.append((begin, float(t)))
            begin = None
    return runs


def intersect(p, u, q, v):
    """Parâmetro s em p + s*u onde a reta cruza q + r*v."""
    s, _ = np.linalg.solve(np.array([u, -np.asarray(v, float)]).T, np.subtract(q, p))
    return s


def fit_cycles(runs):
    """Transformação projetiva 1D pelos centros dos traços, que o borrão da imagem não desloca."""
    centers = np.array([(a + b) / 2 for a, b in runs])
    k = np.arange(len(runs), dtype=float)
    h = np.linalg.svd(np.column_stack([centers, np.ones_like(centers), -k * centers, -k]))[2][-1]

    def to_cycles(x):
        return (h[0] * x + h[1]) / (h[2] * x + h[3])

    return to_cycles, to_cycles(centers) - k


def lane_center(line, start, direction):
    """Ponto de cada linha no meio da faixa, entre a divisória e a linha de bordo."""
    a = np.asarray(line[0], float)
    u = np.subtract(line[1], line[0])
    edge = np.subtract(EDGE_LINE[1], EDGE_LINE[0])
    s = (intersect(a, u, start, direction) + intersect(a, u, EDGE_LINE[0], edge)) / 2
    return a + s * u


def measure(image, lines=LINES):
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.float32)
    start = np.array(DASH_LINE[0])
    direction = np.subtract(DASH_LINE[1], DASH_LINE[0])
    direction = direction / np.linalg.norm(direction)
    runs = dash_runs(gray, start, direction)[:4]
    if len(runs) < 4:
        raise ValueError(f'Só {len(runs)} traços encontrados; confira se é o enquadramento da gravação')
    to_cycles, residuals = fit_cycles(runs)
    on_divider = [intersect(start, direction, line[0], np.subtract(line[1], line[0])) for line in lines]
    on_center = [intersect(start, direction, lane_center(line, start, direction), (1, 0)) for line in lines]
    return dict(tracos_px=[(round(a, 1), round(b, 1)) for a, b in runs],
                residuos_ciclos=[round(float(r), 3) for r in residuals],
                fracao_traco=[round(float(to_cycles(b) - to_cycles(a)), 3) for a, b in runs],
                divisoria_ciclos=float(to_cycles(on_divider[1]) - to_cycles(on_divider[0])),
                meio_faixa_ciclos=float(to_cycles(on_center[1]) - to_cycles(on_center[0])),
                pontos=[(start + a * direction, start + b * direction) for a, b in runs])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fonte', default=RECORDING, help='gravação da câmera 32 (as linhas valem para esse enquadramento)')
    parser.add_argument('--saida', default='results/cam32_tracejado.png', help='imagem com os traços e as linhas')
    args = parser.parse_args()
    image = background(args.fonte)
    if image.shape[:2] != (480, 704):
        raise ValueError('Esperado o enquadramento 704 x 480 da câmera 32')
    result = measure(image)
    print('Traços ao longo da divisória (px):', result['tracos_px'])
    print('Resíduo do ajuste (ciclos):', result['residuos_ciclos'])
    print('Fração do ciclo ocupada pelo traço:', result['fracao_traco'])
    print(f"L1 a L2 sobre a divisória: {result['divisoria_ciclos']:.3f} ciclo")
    print(f"L1 a L2 no meio da faixa: {result['meio_faixa_ciclos']:.3f} ciclo")
    for name, meters in CYCLES_M.items():
        print(f"  com ciclo de {name}: {result['meio_faixa_ciclos'] * meters:.2f} m no meio da faixa")
    out = image.copy()
    for a, b in result['pontos']:
        cv2.line(out, tuple(np.round(a).astype(int)), tuple(np.round(b).astype(int)), (0, 0, 255), 2)
    for i, (a, b) in enumerate(LINES):
        cv2.line(out, a, b, (0, 255, 255) if i == 0 else (255, 0, 0), 1)
    Path(args.saida).parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(args.saida, out)
    print('Imagem:', args.saida)


if __name__ == '__main__':
    main()
