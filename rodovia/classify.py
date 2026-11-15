"""Heurística experimental para caixas MOG2, sem calibração métrica."""


def classify_classic(bbox, frame_size):
    """Retorna rótulo aproximado ou indeterminado; limiares não validados.

    Limita-se à banda onde as dimensões foram definidas experimentalmente.
    A caixa de primeiro plano pode conter partes de veículo ou vários veículos.
    """
    x1, y1, x2, y2 = bbox
    width, height = frame_size
    if width <= 0 or height <= 0 or not (0 <= x1 < x2 <= width and 0 <= y1 < y2 < height):
        return 'indeterminado'
    w, h = (x2 - x1) / width, (y2 - y1) / height
    area, ratio = w * h, w / h
    if not 0.35 <= y2 / height <= 0.80:
        return 'indeterminado'
    if 0.001 <= area <= 0.004 and 0.35 <= ratio <= 0.75:
        return 'moto'
    if 0.006 <= area <= 0.035 and 1.15 <= ratio <= 2.0:
        return 'carro'
    # Ônibus e caminhões não são distinguíveis com segurança por caixa isolada.
    return 'indeterminado'
