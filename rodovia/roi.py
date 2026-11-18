"""Carregamento, validação e união de regiões de interesse independentes."""
import json
import math
from pathlib import Path

import cv2
import numpy as np


def _orientation(a, b, c):
    value = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    return (value > 0) - (value < 0)


def _on_segment(a, b, p):
    return (min(a[0], b[0]) <= p[0] <= max(a[0], b[0]) and
            min(a[1], b[1]) <= p[1] <= max(a[1], b[1]))


def _intersects(a, b, c, d):
    o1, o2, o3, o4 = (_orientation(a, b, c), _orientation(a, b, d),
                      _orientation(c, d, a), _orientation(c, d, b))
    return ((o1 * o2 < 0 and o3 * o4 < 0) or
            (o1 == 0 and _on_segment(a, b, c)) or
            (o2 == 0 and _on_segment(a, b, d)) or
            (o3 == 0 and _on_segment(c, d, a)) or
            (o4 == 0 and _on_segment(c, d, b)))


def validate_polygon(polygon, width, height):
    if not isinstance(polygon, list) or len(polygon) < 3:
        raise ValueError('Cada polígono precisa de pelo menos três vértices')
    points = []
    for point in polygon:
        if (not isinstance(point, (list, tuple)) or len(point) != 2 or
                any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
                    or int(v) != v for v in point)):
            raise ValueError('Vértices devem conter coordenadas inteiras finitas')
        x, y = map(int, point)
        if not (0 <= x < width and 0 <= y < height):
            raise ValueError('Vértice fora da imagem')
        points.append((x, y))
    if len(set(points)) != len(points):
        raise ValueError('Polígono contém vértices repetidos')
    n = len(points)
    for i in range(n):
        a, b = points[i], points[(i + 1) % n]
        c = points[(i + 2) % n]
        if _orientation(a, b, c) == 0 and (a[0]-b[0])*(c[0]-b[0]) + (a[1]-b[1])*(c[1]-b[1]) > 0:
            raise ValueError('Polígono contém arestas consecutivas sobrepostas')
        for j in range(i + 1, n):
            if j == i + 1 or (i == 0 and j == n - 1):
                continue
            if _intersects(a, b, points[j], points[(j + 1) % n]):
                raise ValueError('Polígono contém autointerseção ou contato entre arestas')
    area_twice = sum(points[i][0] * points[(i+1)%n][1] - points[(i+1)%n][0] * points[i][1] for i in range(n))
    if area_twice == 0:
        raise ValueError('Polígono tem área nula')
    return [list(p) for p in points]


def load_roi(path, width, height):
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    if [width, height] != [data.get('width'), data.get('height')]:
        raise ValueError(f'ROI {path}: resolução do vídeo diferente da configuração')
    if ('polygon' in data) == ('polygons' in data):
        raise ValueError('ROI deve conter exatamente um dos campos polygon ou polygons')
    polygons = [data['polygon']] if 'polygon' in data else data['polygons']
    if not isinstance(polygons, list) or not polygons:
        raise ValueError('ROI precisa conter pelo menos um polígono')
    try:
        return [validate_polygon(poly, width, height) for poly in polygons]
    except ValueError as exc:
        raise ValueError(f'ROI {path}: {exc}') from exc


def roi_mask(polygons, width, height):
    mask = np.zeros((height, width), dtype=np.uint8)
    # Preenchimento individual implementa união mesmo quando regiões se sobrepõem.
    for polygon in polygons:
        cv2.fillPoly(mask, [np.asarray(polygon, dtype=np.int32)], 255)
    return mask


def contains(polygons, point):
    return any(cv2.pointPolygonTest(np.asarray(poly, dtype=np.float32), point, False) >= 0
               for poly in polygons)
