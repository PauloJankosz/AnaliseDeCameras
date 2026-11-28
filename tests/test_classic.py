import csv
import json
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from rodovia.classic_pipeline import default_roi_path, load_frame_times, run
from rodovia.detectors.classic import ClassicDetector
from rodovia.models import Detection
from rodovia.tracker import CentroidTracker
from rodovia.classify import classify_classic


class ClassificationTests(unittest.TestCase):
    def test_conservative_geometry(self):
        self.assertEqual(classify_classic((200, 150, 290, 195), (704, 480)), 'carro')
        self.assertEqual(classify_classic((200, 150, 220, 185), (704, 480)), 'moto')
        self.assertEqual(classify_classic((100, 120, 300, 220), (704, 480)), 'indeterminado')
        self.assertEqual(classify_classic((200, 20, 270, 65), (704, 480)), 'indeterminado')
        self.assertEqual(classify_classic((0, 0, 0, 10), (704, 480)), 'indeterminado')


class TrackerTests(unittest.TestCase):
    def test_id_persists_for_nearby_detections(self):
        tr = CentroidTracker(max_distance=30, max_missing=2)
        first = tr.update([Detection((20, 20, 40, 40))], 0)
        second = tr.update([Detection((23, 20, 43, 40))], 1)
        self.assertEqual(first[0].track_id, second[0].track_id)
        self.assertEqual(tr.next_id, 2)

    def test_drop_after_timeout(self):
        tr = CentroidTracker(max_distance=30, max_missing=1)
        tr.update([Detection((20, 20, 40, 40))], 0)
        tr.update([], 1)
        self.assertIn(1, tr.tracks)
        tr.update([], 2)
        self.assertNotIn(1, tr.tracks)

    def test_invalid_arguments(self):
        with self.assertRaises(ValueError):
            CentroidTracker(max_distance=0)


class DetectorTests(unittest.TestCase):
    @staticmethod
    def image(x=None):
        img = np.full((150, 220, 3), 55, dtype=np.uint8)
        if x is not None:
            cv2.rectangle(img, (x, 65), (x + 30, 100), (235, 235, 235), -1)
        return img

    def test_detects_after_warmup(self):
        det = ClassicDetector(min_area=100, warmup=5)
        for _ in range(7):
            det.detect(self.image())
        items = det.detect(self.image(80))
        self.assertTrue(items)
        self.assertIsNotNone(det.last_mask)

    def test_roi_excludes_outside(self):
        det = ClassicDetector(min_area=100, warmup=5,
                              roi_polygon=[[0, 0], [90, 0], [90, 149], [0, 149]])
        for _ in range(7):
            det.detect(self.image())
        self.assertFalse(det.detect(self.image(160)))


class PipelineTests(unittest.TestCase):
    def test_uses_cam_prefix_for_roi(self):
        self.assertEqual(default_roi_path('data/clips/cam32_20261115_084329.mp4').as_posix(),
                         'config/mascaras/cam32.json')

    def test_csv_timestamps(self):
        with tempfile.TemporaryDirectory() as td:
            video = Path(td) / 'cam32_test.mp4'
            p = Path(td) / 'cam32_test_tempos.csv'
            p.write_text('quadro,tempo_s\n0,0.0\n1,0.041\n2,0.121\n')
            self.assertEqual(load_frame_times(video), [0.0, 0.041, 0.121])

    def test_csv_invalid_sequence(self):
        with tempfile.TemporaryDirectory() as td:
            video = Path(td) / 'clip.mp4'
            (Path(td) / 'clip_tempos.csv').write_text('quadro,tempo_s\n0,0.0\n1,0.0\n')
            with self.assertRaises(ValueError):
                load_frame_times(video)

    def test_full_pipeline(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            path = td / 'teste.mp4'
            writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*'mp4v'), 20, (220, 150))
            self.assertTrue(writer.isOpened())
            try:
                for n in range(50):
                    img = DetectorTests.image(None if n < 10 else (35 + n))
                    writer.write(img)
            finally:
                writer.release()
            dst = td / 'resultado.mp4'
            stats = run(path, output=dst, warmup=5, min_area=100, max_frames=45)
            self.assertEqual(stats['frames_processados'], 45)
            self.assertGreater(stats['deteccoes_registradas'], 0)
            self.assertTrue(dst.exists())
            with open(dst.with_name('resultado_resumo.json')) as f:
                summary = json.load(f)
            self.assertEqual(summary['etapa'], 4)
            with dst.with_name('resultado_tracks.csv').open() as f:
                rows = list(csv.DictReader(f))
            self.assertTrue(rows)
            self.assertTrue(set(['track_id', 'centro_x', 'centro_y']).issubset(rows[0]))
            self.assertTrue(all(row['classe'] in ('carro', 'moto', 'indeterminado') for row in rows))


if __name__ == '__main__':
    unittest.main()
