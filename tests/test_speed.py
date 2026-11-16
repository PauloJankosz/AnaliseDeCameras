import csv
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from rodovia.speed import estimate, internal_segments, load_times, project, run
import cv2


class SpeedTests(unittest.TestCase):
    def test_minimum_pairs_and_preliminary_dispersion(self):
        obs = [(t, np.array([10*t, 0])) for t in (0, .1, .2, .3, .5)]
        legacy = estimate(obs)
        self.assertEqual(legacy['pares'], 1)
        self.assertEqual(legacy['qualidade_estimativa'], 'preliminar')
        self.assertEqual(legacy['dispersao_kmh'], '')
        self.assertAlmostEqual(legacy['velocidade_kmh'], 36)
        strict = estimate(obs, min_pairs=2)
        self.assertEqual(strict['motivo'], 'pares_insuficientes')
        self.assertEqual(strict['pares'], 1)
        self.assertEqual(strict['velocidade_kmh'], '')
        self.assertEqual(strict['qualidade_estimativa'], 'indisponivel')
        for value in (0, -1, True, 1.5):
            with self.assertRaises(ValueError):
                estimate(obs, min_pairs=value)

    def test_three_pairs_have_numeric_dispersion(self):
        obs = [(t, np.array([10*t, 0])) for t in (0, .1, .2, .3, .8)]
        result = estimate(obs, min_pairs=3)
        self.assertGreaterEqual(result['pares'], 3)
        self.assertEqual(result['qualidade_estimativa'], 'politica_atendida')
        self.assertIsInstance(result['dispersao_kmh'], float)

    def test_two_pairs_remain_preliminary_when_policy_allows(self):
        obs = [(t, np.array([5*t, 0])) for t in (0, .1, .2, .3, .65)]
        result = estimate(obs, min_pairs=2)
        self.assertEqual(result['pares'], 2)
        self.assertEqual(result['status'], 'experimental')
        self.assertEqual(result['qualidade_estimativa'], 'preliminar')
        self.assertEqual(result['dispersao_kmh'], '')
        self.assertEqual(estimate(obs, min_pairs=3)['motivo'], 'pares_insuficientes')

    def test_internal_segments_break_on_outside_and_gap(self):
        hull = cv2.convexHull(np.float32([[0,0],[100,0],[100,100],[0,100]]))
        times = [0, .2, .4, .6, .8, 1.0, 1.2, 1.4, 1.6, 1.8, 2.0, 2.8]
        items = [(i, (20., 20.) if i != 5 else (120., 20.), {}) for i in range(12)]
        segments = internal_segments(items, times, hull)
        self.assertEqual([[x[0] for x in segment] for segment in segments],
                         [list(range(5)), list(range(6, 11)), [11]])
        self.assertEqual(internal_segments([(0, (120., 20.), {})], times, hull), [])

    def test_partial_track_uses_one_contiguous_segment(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root/'times.csv').write_text('quadro,tempo_s\n' + ''.join(f'{i},{i * .2}\n' for i in range(11)))
            (root/'cal.json').write_text(json.dumps({'homografia': np.eye(3).tolist(), 'pontos_imagem': [[0,0],[100,0],[100,100],[0,100]]}))
            with (root/'tracks.csv').open('w', newline='') as f:
                w = csv.writer(f)
                w.writerow(['frame','track_id','x1','y1','x2','y2'])
                for i in range(11):
                    x = 120 if i == 5 else i
                    w.writerow([i, '1', x, 0, x+2, 10])
            (root/'events.csv').write_text('track_id,frame,tempo_s,sentido,classe\n1,3,0.6,x,carro\n')
            track, event, _ = run(root/'tracks.csv', root/'times.csv', root/'cal.json', root/'out', root/'events.csv')
            with track.open() as f:
                row = next(csv.DictReader(f))
            self.assertEqual(row['status'], 'experimental')
            self.assertEqual(row['descartados_fora'], '1')
            self.assertEqual(row['trechos_internos'], '2')
            self.assertEqual(row['n'], '5')
            with event.open() as f:
                row = next(csv.DictReader(f))
            self.assertEqual(row['velocidade_motivo'], 'observacoes_insuficientes')

    def test_known_velocity_irregular_times_and_missing_frames(self):
        times = [0, 0.12, 0.29, 0.47, 0.72, 0.91]
        obs = [(t, np.array([10 * t, 0])) for t in times]
        result = estimate(obs)
        self.assertEqual(result['status'], 'experimental')
        self.assertAlmostEqual(result['velocidade_kmh'], 36)
        self.assertAlmostEqual(result['dispersao_kmh'], 0)

    def test_noise_and_outlier(self):
        times = np.arange(20) * 0.1
        obs = [(t, np.array([5*t + (0.04 if i % 2 else -0.04), 0])) for i, t in enumerate(times)]
        obs[10] = (times[10], np.array([40., 0]))
        self.assertAlmostEqual(estimate(obs)['velocidade_kmh'], 18, delta=0.6)

    def test_invalid_or_insufficient_data(self):
        self.assertEqual(estimate([(0, [0, 0]), (0.1, [1, 0])])['motivo'], 'observacoes_insuficientes')
        self.assertEqual(estimate([(t, [t, 0]) for t in [0, .1, .2, .3, 1.0]])['motivo'], 'lacuna_temporal_excessiva')
        self.assertEqual(estimate([(t, [t, 0]) for t in [0, .1, .1, .3, .8]])['motivo'], 'timestamps_ou_projecoes_invalidos')
        self.assertIsNone(project([[1, 0, 0], [0, 1, 0], [1, 0, -1]], (1, 2)))

    def test_real_timestamps_required_and_ordered(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / 'times.csv'
            path.write_text('quadro,tempo_s\n0,0\n1,0\n')
            with self.assertRaises(ValueError):
                load_times(path)
            path.write_text('quadro,tempo_s\n0,0\n2,1\n')
            with self.assertRaises(ValueError):
                load_times(path)

    def test_pipeline_events_use_only_history_and_reject_outside(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root/'times.csv').write_text('quadro,tempo_s\n' + ''.join(f'{i},{i * .2}\n' for i in range(7)))
            (root/'cal.json').write_text(json.dumps({'homografia': np.eye(3).tolist(), 'pontos_imagem': [[0,0],[100,0],[100,100],[0,100]]}))
            with (root/'tracks.csv').open('w', newline='') as f:
                w = csv.writer(f)
                w.writerow(['frame','track_id','x1','y1','x2','y2'])
                for i in range(7):
                    w.writerow([i,'1',i,0,i+2,10])
                w.writerow([0,'2',200,0,202,10])
            (root/'events.csv').write_text('track_id,frame,tempo_s,sentido,classe\n1,2,0.4,x,carro\n')
            tracks, events, _ = run(root/'tracks.csv', root/'times.csv', root/'cal.json', root/'out', root/'events.csv')
            with tracks.open() as f:
                rows = {r['track_id']: r for r in csv.DictReader(f)}
            self.assertEqual(rows['1']['status'], 'experimental')
            self.assertEqual(rows['2']['motivo'], 'sem_observacoes_internas')
            with events.open() as f:
                event = next(csv.DictReader(f))
            self.assertEqual(event['velocidade_motivo'], 'observacoes_insuficientes')
            self.assertEqual(event['velocidade_velocidade_kmh'], '')


if __name__ == '__main__':
    unittest.main()
