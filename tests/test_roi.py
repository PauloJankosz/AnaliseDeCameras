import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

from rodovia.classic_pipeline import run as run_classic, select_roi
from rodovia.detectors.classic import ClassicDetector
from rodovia.detectors.yolo import VehicleDetection
from rodovia.roi import contains, load_roi, roi_mask, validate_polygon
from rodovia.yolo_pipeline import is_inside_roi, run as run_yolo


REGIONS = [[[0, 0], [29, 0], [29, 99], [0, 99]],
           [[70, 0], [99, 0], [99, 99], [70, 99]]]


class ROITests(unittest.TestCase):
    def test_legacy_cam32_and_invalid_cam15(self):
        original = json.loads(Path('config/mascaras/cam32.json').read_text())
        self.assertEqual(load_roi('config/mascaras/cam32.json', 704, 480), [original['polygon']])
        bowtie = [[158, 75], [201, 68], [200, 67], [381, 160], [572, 285], [698, 389],
                  [549, 479], [158, 76], [249, 66], [260, 64], [371, 95], [519, 145],
                  [700, 238], [694, 309], [572, 219], [466, 163], [390, 130],
                  [334, 106], [297, 92], [267, 80], [236, 69]]
        with self.assertRaisesRegex(ValueError, 'autointerseção'):
            validate_polygon(bowtie, 704, 480)

    def test_reject_degenerate_self_touch_and_out_of_bounds(self):
        for points in ([[0, 0], [9, 9], [0, 9], [9, 0]],
                       [[0, 0], [9, 0], [4, 0], [4, 9]],
                       [[0, 0], [2, 2], [4, 4]],
                       [[0, 0], [0, 9], [9, 9], [0, 0]],
                       [[0, 0], [9, 0], [10, 9]]):
            with self.subTest(points=points), self.assertRaises(ValueError):
                validate_polygon(points, 10, 10)

    def test_union_including_overlap_is_not_bridge(self):
        regions = REGIONS + [[[10, 10], [40, 10], [40, 30], [10, 30]]]
        mask = roi_mask(regions, 100, 100)
        for p in ((15, 20), (35, 20), (85, 20)):
            self.assertEqual(mask[p[1], p[0]], 255)
            self.assertTrue(contains(regions, p))
        self.assertEqual(mask[50, 50], 0)
        self.assertFalse(contains(regions, (50, 50)))

    def test_selector_saves_only_after_both_valid_regions(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'cam15.json'
            path.write_text('original')
            state = {}
            def register(title, callback):
                state['callback'] = callback
            def key():
                polygon = REGIONS[state.get('index', 0)]
                for x, y in polygon:
                    state['callback'](cv2.EVENT_LBUTTONDOWN, x, y, None, None)
                state['index'] = state.get('index', 0) + 1
                if state['index'] == 2:
                    self.assertEqual(path.read_text(), 'original')
                return 13
            with patch('rodovia.classic_pipeline.cv2.namedWindow'), patch('rodovia.classic_pipeline.cv2.setMouseCallback', side_effect=register), patch('rodovia.classic_pipeline.cv2.imshow'), patch('rodovia.classic_pipeline.cv2.waitKey', side_effect=lambda _: key()), patch('rodovia.classic_pipeline.cv2.getWindowProperty', return_value=1), patch('rodovia.classic_pipeline.cv2.destroyWindow'):
                result = select_roi(np.zeros((100,100,3), np.uint8), path, 2)
            self.assertEqual(result, REGIONS)
            self.assertEqual(load_roi(path, 100, 100), REGIONS)

    def test_selector_cancel_preserves_existing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'cam15.json'; path.write_text('original')
            with patch('rodovia.classic_pipeline.cv2.namedWindow'), patch('rodovia.classic_pipeline.cv2.setMouseCallback'), patch('rodovia.classic_pipeline.cv2.imshow'), patch('rodovia.classic_pipeline.cv2.waitKey', return_value=27), patch('rodovia.classic_pipeline.cv2.destroyWindow'):
                with self.assertRaises(RuntimeError):
                    select_roi(np.zeros((100,100,3), np.uint8), path, 2)
            self.assertEqual(path.read_text(), 'original')

    def test_selector_rejects_self_intersection_without_saving(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'cam15.json'; path.write_text('original')
            state = {}
            def register(title, callback):
                state['callback'] = callback
            def key(_):
                if not state.get('entered'):
                    for x, y in ((5, 5), (80, 80), (5, 80), (80, 5)):
                        state['callback'](cv2.EVENT_LBUTTONDOWN, x, y, None, None)
                    state['entered'] = True
                    return 13
                self.assertEqual(path.read_text(), 'original')
                return 27
            with patch('rodovia.classic_pipeline.cv2.namedWindow'), patch('rodovia.classic_pipeline.cv2.setMouseCallback', side_effect=register), patch('rodovia.classic_pipeline.cv2.imshow'), patch('rodovia.classic_pipeline.cv2.waitKey', side_effect=key), patch('rodovia.classic_pipeline.cv2.getWindowProperty', return_value=1), patch('rodovia.classic_pipeline.cv2.destroyWindow'):
                with self.assertRaises(RuntimeError):
                    select_roi(np.zeros((100,100,3), np.uint8), path, 2)
            self.assertEqual(path.read_text(), 'original')

    def test_both_pipelines_use_two_regions(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp); video = p/'cam15.mp4'; roi = p/'roi.json'
            roi.write_text(json.dumps({'width': 100, 'height': 100, 'polygons': REGIONS}))
            writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*'mp4v'), 10, (100, 100))
            self.assertTrue(writer.isOpened())
            for i in range(10):
                frame = np.full((100, 100, 3), 30, np.uint8)
                if i >= 5:
                    for x in (8, 43, 78):
                        cv2.rectangle(frame, (x, 20), (x+12, 40), (240,240,240), -1)
                writer.write(frame)
            writer.release()
            detectors = []
            def make_detector(**kwargs):
                result = ClassicDetector(**kwargs); detectors.append(result); return result
            with patch('rodovia.classic_pipeline.ClassicDetector', side_effect=make_detector):
                run_classic(video, output=p/'classic.mp4', roi_path=roi, warmup=5, min_area=30)
            mask = detectors[0]._roi_mask
            self.assertEqual((int(mask[30, 15]), int(mask[30, 50]), int(mask[30, 85])), (255, 0, 255))
            with (p/'classic_tracks.csv').open() as f:
                classic = list(csv.DictReader(f))
            self.assertTrue(any(float(row['centro_x']) < 30 for row in classic))
            self.assertTrue(any(float(row['centro_x']) > 70 for row in classic))
            self.assertFalse(any(30 < float(row['centro_x']) < 70 for row in classic))
            class FakeDetector:
                def detect(self, frame):
                    return [VehicleDetection(bbox=(x, 20, x+10, 40), track_id=i, class_name='carro')
                            for i, x in enumerate((10, 45, 80), 1)]
            run_yolo(video, output=p/'yolo.mp4', roi_path=roi, detector=FakeDetector())
            with (p/'yolo_tracks.csv').open() as f:
                yolo = list(csv.DictReader(f))
            self.assertEqual({row['track_id'] for row in yolo}, {'1', '3'})
            for x, expected in ((15, True), (50, False), (85, True)):
                det = VehicleDetection(bbox=(x-5, 20, x+5, 40))
                self.assertEqual(is_inside_roi(det, REGIONS), expected)


if __name__ == '__main__':
    unittest.main()
