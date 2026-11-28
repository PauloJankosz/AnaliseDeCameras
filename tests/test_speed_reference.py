import csv
import json
import tempfile
import unittest
from pathlib import Path

from rodovia.speed_reference import evaluate, match, reference_bounds, reference_row
from rodovia.two_line_speed import STATUS


def write_csv(path, rows):
    with open(path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def estimate(track, t1, delta, status=STATUS, first='L1'):
    return dict(track_id=track, status=status, primeira_linha=first, primeira_tempo_s=t1, delta_t_s=delta)


class SpeedReferenceTests(unittest.TestCase):
    def setUp(self):
        self.times = [i * 0.04 for i in range(200)]

    def test_bounds_follow_frame_interval(self):
        speed, low, high = reference_bounds(10, 30, self.times, 10)
        self.assertAlmostEqual(speed, 3.6 * 10 / 0.8)
        self.assertAlmostEqual(low, 3.6 * 10 / 0.84)
        self.assertAlmostEqual(high, 3.6 * 10 / 0.76)
        with self.assertRaises(ValueError):
            reference_bounds(0, 30, self.times, 10)
        with self.assertRaises(ValueError):
            reference_bounds(30, 10, self.times, 10)

    def test_match_is_one_to_one_by_nearest_l1(self):
        refs = [dict(tempo_l1_s=1.0), dict(tempo_l1_s=1.3)]
        ests = [dict(tempo_l1_s=1.25), dict(tempo_l1_s=1.05), dict(tempo_l1_s=3.0)]
        pairs = match(refs, ests, .5)
        self.assertEqual([(r['tempo_l1_s'], e['tempo_l1_s']) for r, e in pairs], [(1.0, 1.05), (1.3, 1.25)])

    def test_evaluate_uses_same_distance_for_both_sides(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            times = root / 'tempos.csv'
            write_csv(times, [dict(quadro=i, tempo_s=t) for i, t in enumerate(self.times)])
            refs = root / 'ref.csv'
            write_csv(refs, [reference_row(1, 10, 30, self.times), reference_row(2, 100, 125, self.times)])
            auto = root / 'auto.csv'
            write_csv(auto, [estimate('7', 0.41, 0.84), estimate('9', 4.0, 1.0),
                             estimate('3', 0.4, 0.8, status='REJEITADA')])
            pares, resumo = evaluate(refs, times, {'yolo': auto}, root / 'saida', distance=10)
            summary = json.loads(resumo.read_text(encoding='utf-8'))['metodos']['yolo']
            self.assertEqual((summary['pares'], summary['referencias_sem_par'], summary['estimativas_sem_par']), (2, 0, 0))
            self.assertEqual(summary['dentro_da_faixa_ref'], 2)
            with pares.open(encoding='utf-8') as f:
                rows = list(csv.DictReader(f))
            self.assertEqual([r['track_id'] for r in rows], ['7', '9'])
            self.assertAlmostEqual(float(rows[0]['erro_kmh']), 3.6 * 10 / 0.84 - 45, places=2)
            with self.assertRaises(FileExistsError):
                evaluate(refs, times, {'yolo': auto}, root / 'saida', distance=10)


if __name__ == '__main__':
    unittest.main()
