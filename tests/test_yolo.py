"""Testes sem PyTorch, Internet ou download de pesos."""
import csv
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np

from rodovia.detectors.yolo import VEHICLE_CLASSES, VehicleDetection, YOLOByteTrackDetector
from rodovia.yolo_pipeline import is_inside_roi, run


class FakeYOLOModel:
    def __init__(self, cls_id=2, with_track=True):
        self.calls = []
        self.cls_id = cls_id
        self.with_track = with_track

    def track(self, frame, **kwargs):
        self.calls.append(kwargs)
        if not self.with_track:
            box = SimpleNamespace(id=None)
        else:
            box = SimpleNamespace(
                xyxy=np.array([[20, 15, 65, 65]], dtype=float),
                id=np.array([14], dtype=float),
                cls=np.array([self.cls_id], dtype=float),
                conf=np.array([0.77], dtype=float),
            )
        return [SimpleNamespace(boxes=box)]


class DetectorTest(unittest.TestCase):
    def test_coco_classes(self):
        self.assertEqual(VEHICLE_CLASSES, {2:'carro',3:'moto',5:'onibus',7:'caminhao'})

    def test_bytetrack_and_id_persistence(self):
        mock = FakeYOLOModel()
        detector = YOLOByteTrackDetector(model=mock)
        frame = np.zeros((100,100,3), dtype=np.uint8)
        first = detector.detect(frame)
        second = detector.detect(frame)
        self.assertEqual([a.track_id for a in first + second], [14,14])
        self.assertEqual(first[0].class_name, 'carro')
        self.assertAlmostEqual(first[0].confidence, .77)
        self.assertEqual(first[0].foot, (42.5, 65.0))
        self.assertTrue(all(x['persist'] is True for x in mock.calls))
        self.assertTrue(all(x['tracker'] == 'bytetrack.yaml' for x in mock.calls))
        self.assertEqual(mock.calls[0]['classes'], [2,3,5,7])

    def test_no_untracked_boxes(self):
        detector = YOLOByteTrackDetector(model=FakeYOLOModel(with_track=False))
        self.assertEqual(detector.detect(np.zeros((80,80,3), np.uint8)), [])

    def test_filter_by_foot_not_center(self):
        polygon = [[0,0],[99,0],[99,30],[0,30]]
        item = VehicleDetection(bbox=(20,10,40,60),track_id=1)
        self.assertFalse(is_inside_roi(item, polygon))
        self.assertTrue(is_inside_roi(item, None))

    def test_bad_params(self):
        with self.assertRaises(ValueError):
            YOLOByteTrackDetector(model=FakeYOLOModel(),conf=0)
        with self.assertRaises(ValueError):
            YOLOByteTrackDetector(model=FakeYOLOModel(),imgsz=0)


class PipelineTest(unittest.TestCase):
    def make_video(self, dest, frames=8):
        writer = cv2.VideoWriter(str(dest), cv2.VideoWriter_fourcc(*'mp4v'),
                                 20., (100,100))
        self.assertTrue(writer.isOpened())
        try:
            for _ in range(frames):
                writer.write(np.zeros((100,100,3), dtype=np.uint8))
        finally:
            writer.release()

    def test_full_pipeline_with_times_roi_and_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            video = p/'cam32_teste.mp4'
            self.make_video(video)
            (p/'cam32_teste_tempos.csv').write_text(
                'quadro,tempo_s\n' + ''.join(
                    f'{i},{i*.06:.3f}\n' for i in range(8)), encoding='utf8')
            roi = p/'roi.json'
            roi.write_text(json.dumps({'width':100,'height':100,
                                       'polygon':[[0,0],[99,0],[99,99],[0,99]]}))
            fake = YOLOByteTrackDetector(model=FakeYOLOModel())
            out = p/'resultado.mp4'
            info = run(video, output=out, roi_path=roi, detector=fake)
            self.assertEqual(info['frames_processados'],8)
            self.assertEqual(info['deteccoes_registradas'],8)
            self.assertEqual(info['ids_distintos_observados'],1)
            self.assertEqual(info['timestamp_origem'], 'CSV da gravacao')
            self.assertTrue(out.exists())
            with (p/'resultado_tracks.csv').open() as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(rows[1]['tempo_s'], '0.0600')
            self.assertEqual(rows[0]['classe'], 'carro')
            self.assertEqual(rows[0]['track_id'], '14')
            self.assertEqual(rows[0]['pe_y'], '65.00')

    def test_empty_roi_excludes_detection(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            video=p/'cam32_teste.mp4'
            self.make_video(video,frames=2)
            roi=p/'roi.json'
            roi.write_text(json.dumps({'width':100,'height':100,
                                       'polygon':[[0,0],[99,0],[99,25],[0,25]]}))
            fake=YOLOByteTrackDetector(model=FakeYOLOModel())
            stats=run(video,output=p/'out.mp4',roi_path=roi,detector=fake)
            self.assertEqual(stats['deteccoes_registradas'],0)

    def test_missing_roi_requires_explicit_optout(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            video=p/'cam32_teste.mp4'
            self.make_video(video, frames=2)
            with self.assertRaises(FileNotFoundError):
                run(video, roi_path=p/'none.json',
                    detector=YOLOByteTrackDetector(model=FakeYOLOModel()))

    def test_mismatched_timestamps_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            video=p/'cam32_teste.mp4'
            self.make_video(video, frames=4)
            (p/'cam32_teste_tempos.csv').write_text('quadro,tempo_s\n0,0.0\n')
            with self.assertRaises(ValueError):
                run(video,ignore_roi=True,
                    detector=YOLOByteTrackDetector(model=FakeYOLOModel()))


if __name__=='__main__':
    unittest.main()
