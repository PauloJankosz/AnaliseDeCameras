"""Leitura dos instantes reais de cada quadro gravados pelo comando gravar."""
import csv
import math


def load_times(path):
    times = []
    with open(path, newline='', encoding='utf-8-sig') as f:
        for expected, row in enumerate(csv.DictReader(f)):
            t = float(row['tempo_s'])
            if int(row['quadro']) != expected or not math.isfinite(t) or (times and t <= times[-1]):
                raise ValueError('CSV de tempos deve ter quadros sequenciais e tempos finitos estritamente crescentes')
            times.append(t)
    if not times:
        raise ValueError('CSV de tempos vazio')
    return times
