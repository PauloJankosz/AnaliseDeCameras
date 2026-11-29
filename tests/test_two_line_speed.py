import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

from rodovia.two_line_speed import DISTANCE, STATUS, intersection, load_tracks, pair_crossings, run, scan


LINES = (((0, 10), (10, 10)), ((0, 20), (10, 20)))


def observations(ys, x=5, frames=None):
    return [dict(frame=f, point=(x, y), classe='carro')
            for f, y in zip(frames if frames is not None else range(len(ys)), ys)]


class TwoLineTests(unittest.TestCase):
    def test_forward_interpolation_and_real_clock(self):
        events, _ = scan(observations([5, 15, 25]), [0, .04, .12], LINES)
        pair, reason = pair_crossings(events, lines=LINES)
        self.assertEqual(reason, '')
        self.assertEqual(pair['primeira']['linha'], 'L1')
        self.assertAlmostEqual(events[0]['tempo_s'], .02)
        self.assertAlmostEqual(events[1]['tempo_s'], .08)
        self.assertAlmostEqual(pair['delta_t_s'], .06)
        self.assertAlmostEqual(pair['velocidade_kmh'], 3.6*DISTANCE/.06)

    def test_reverse(self):
        events, _ = scan(observations([25, 15, 5]), [0, .04, .08], LINES)
        pair, _ = pair_crossings(events, lines=LINES)
        self.assertEqual(pair['primeira']['linha'], 'L2')
        self.assertEqual(pair['segunda']['linha'], 'L1')

    def test_only_one_line(self):
        events, _ = scan(observations([5, 15]), [0, .04], LINES)
        self.assertEqual(pair_crossings(events, lines=LINES)[1], 'falta_L2')

    def test_ambiguous_motion_along_line_is_not_interpolated(self):
        events, diag = scan(observations([5, 10, 10, 15]), [0, .04, .08, .12], LINES)
        self.assertFalse(events)
        self.assertEqual(diag['contato_colinear_ambiguo'], 1)

    def test_incompatible_directions_not_repaired_by_later_crossings(self):
        events, _ = scan(observations([15, 5, 15, 25]), [0, .04, .08, .12], LINES)
        self.assertEqual(pair_crossings(events, lines=LINES)[1], 'sentidos_de_cruzamento_incompativeis')

    def test_video_does_not_show_future_estimate(self):
        from rodovia.two_line_speed import render
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            video = root/'input.mp4'
            writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*'mp4v'), 25, (704,480))
            for _ in range(3):
                writer.write(np.zeros((480,704,3), np.uint8))
            writer.release()
            grouped = {'1': [dict(frame=i, box=[10,100,40,140], classe='carro') for i in range(3)]}
            labels = []
            original = cv2.putText
            def capture(img, text, *args):
                if text.startswith('ID '):
                    labels.append(text)
                return original(img, text, *args)
            with patch('rodovia.two_line_speed.cv2.putText', side_effect=capture):
                render(video, root/'out.mp4', grouped,
                       {'1': dict(status=STATUS, disponivel_frame=2, velocidade_kmh=50)}, [0,.04,.08])
            self.assertNotIn('km/h', labels[0])
            self.assertNotIn('km/h', labels[1])
            self.assertIn('~50.0 km/h EXP', labels[2])

    def test_finite_segment_and_collinear(self):
        events, diagnostics = scan(observations([5, 15, 25], x=11), [0, .04, .08], LINES)
        self.assertEqual(events, {})
        self.assertEqual(diagnostics['cruzamento_fora_segmento'], 2)
        self.assertIsNone(intersection((0, 10), (10, 10), LINES[0]))
        self.assertEqual(intersection((0, 5), (0, 15), LINES[0]), .5)

    def test_deduplication_and_touch_confirmation(self):
        events, diag = scan(observations([5, 15, 5, 15, 25, 15, 25]),
                            [i*.04 for i in range(7)], LINES)
        self.assertEqual(len(events), 2)
        self.assertAlmostEqual(events[0]['tempo_s'], .02)
        self.assertEqual(diag['cruzamento_deduplicado'], 4)
        events, _ = scan(observations([5, 10, 5]), [0, .04, .08], LINES)
        self.assertEqual(events, {})
        events, _ = scan(observations([5, 10, 15, 25]), [0, .04, .08, .12], LINES)
        self.assertAlmostEqual(events[0]['tempo_s'], .04)
        self.assertEqual(events[0]['confirmado_frame'], 2)

    def test_missing_tracking_or_large_time_gap(self):
        events, diag = scan(observations([5, 25], frames=[0, 2]), [0, .04, .08], LINES)
        self.assertFalse(events)
        self.assertEqual(diag['interrupcao_trajetoria'], 1)
        events, _ = scan(observations([5, 15, 16, 25]), [0, .04, 1, 1.04], LINES)
        self.assertEqual(pair_crossings(events, lines=LINES)[1], 'interrupcao_entre_linhas')

    def test_invalid_elapsed_time(self):
        events, _ = scan(observations([5, 15, 25]), [0, .04, .08], LINES)
        events[1]['tempo_s'] = events[0]['tempo_s']
        self.assertEqual(pair_crossings(events, lines=LINES)[1], 'intervalo_temporal_invalido')
        events[1]['tempo_s'] = -1
        self.assertEqual(pair_crossings(events, lines=LINES)[1], 'intervalo_temporal_invalido')

    def fixture(self, root, split=False):
        times = root/'times.csv'
        times.write_text('quadro,tempo_s\n0,0\n1,.04\n2,.12\n3,.16\n')
        tracks = root/'tracks.csv'
        # tempo_s propositalmente incompatível: relógio válido vem do sidecar.
        tracks.write_text('frame,tempo_s,track_id,x1,y1,x2,y2,classe\n'+
                          ''.join(f'{i},999,{2 if split and i>=2 else 1},4,{y-2},6,{y},carro\n'
                                  for i, y in enumerate([5, 15, 16, 25])))
        return tracks, times

    def test_run_fragmented_ids_and_outputs(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            tracks, times = self.fixture(root, split=True)
            # Patch boundaries only; the public workflow still groups by ID.
            from rodovia.two_line_speed import scan as original_scan, pair_crossings as original_pair
            with patch('rodovia.two_line_speed.scan', side_effect=lambda a,b,**k: original_scan(a,b,LINES,**k)), \
                 patch('rodovia.two_line_speed.pair_crossings', side_effect=lambda e, d: original_pair(e, d, lines=LINES)):
                summary = run(tracks, times, root/'out', 'teste')
            self.assertEqual(summary['ids_examinados'], 2)
            self.assertEqual(summary['velocidades_calculadas'], 0)
            self.assertEqual(summary['motivos'], {'falta_L2': 1, 'falta_L1': 1})

    def test_preserve_existing_results_and_inputs(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            tracks, times = self.fixture(root)
            protected = root/'out_resumo.json'
            protected.write_bytes(b'resultado anterior')
            before = {p: p.read_bytes() for p in (tracks, times, protected)}
            with self.assertRaises(ValueError):
                run(tracks, times, root/'out', 'teste')
            self.assertEqual(before, {p: p.read_bytes() for p in before})
            self.assertFalse((root/'out_resultados.csv').exists())

    def test_bad_timestamps_and_duplicate_frames_fail_before_outputs(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            tracks, times = self.fixture(root)
            for invalid in ['quadro,tempo_s\n0,0\n1,0\n', 'quadro,tempo_s\n0,1\n1,0\n']:
                times.write_text(invalid)
                with self.assertRaises(ValueError):
                    run(tracks, times, root/'out', 'teste')
                self.assertFalse((root/'out_resultados.csv').exists())
            tracks.write_text('frame,track_id,x1,y1,x2,y2\n0,a,0,0,2,2\n0,a,0,0,2,2\n')
            with self.assertRaises(ValueError):
                load_tracks(tracks, [0])

    def test_video_frame_count_resolution_and_failure_cleanup(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            tracks, times = self.fixture(root)
            video = root/'input.mp4'
            writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*'mp4v'), 25, (704,480))
            for _ in range(4):
                writer.write(np.zeros((480,704,3), np.uint8))
            writer.release()
            run(tracks, times, root/'out', 'teste', video)
            cap = cv2.VideoCapture(str(root/'out_video.mp4'))
            self.assertEqual((cap.get(3), cap.get(4), cap.get(7)), (704,480,4))
            cap.release()
            broken = root/'broken.mp4'
            broken.write_bytes(b'invalid video')
            with self.assertRaises(ValueError):
                run(tracks, times, root/'bad', 'teste', broken)
            self.assertEqual(list(root.glob('bad*')), [])


if __name__ == '__main__':
    unittest.main()
