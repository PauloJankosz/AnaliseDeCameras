import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

from rodovia.manual_annotation import review_classes


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.video = self.root/'video.mp4'
        writer = cv2.VideoWriter(str(self.video), cv2.VideoWriter_fourcc(*'mp4v'), 10, (100, 100))
        self.assertTrue(writer.isOpened())
        for i in range(8):
            writer.write(np.full((100, 100, 3), i * 20, np.uint8))
        writer.release()
        self.source = self.root/'manual.csv'
        self.source.write_text('id_manual,classe,frame,tempo_s,observacoes,extra\nM001,carro,2,0.1234,primeiro,x\nM002,carro,5,0.5678,segundo,y\n')
        self.line = self.root/'linha.json'
        self.line.write_text(json.dumps({'resolucao': [100,100], 'pontos': [[10,60],[90,60]]}))
        self.output = self.root/'revisado.csv'

    def test_review_preserves_metadata_and_nearby_navigation(self):
        original = self.source.read_bytes()
        # Early save must not write; nearby frame, choose moto, return and
        # change first to onibus, then confirm second as indeterminado.
        keys = [ord('s'), ord('d'), ord('2'), ord('p'), ord('3'), ord('5'), ord('s')]
        with patch('rodovia.manual_annotation.cv2.namedWindow'), patch('rodovia.manual_annotation.cv2.imshow'), patch('rodovia.manual_annotation.cv2.getWindowProperty', return_value=1), patch('rodovia.manual_annotation.cv2.waitKeyEx', side_effect=keys), patch('rodovia.manual_annotation.cv2.destroyAllWindows'):
            self.assertEqual(review_classes(self.video, self.source, self.line, self.output), self.output)
        self.assertEqual(self.source.read_bytes(), original)
        with self.output.open(newline='') as f:
            rows = list(csv.DictReader(f))
        self.assertEqual([r['classe'] for r in rows], ['onibus', 'indeterminado'])
        self.assertEqual([(r['id_manual'], r['frame'], r['tempo_s'], r['observacoes'], r['extra']) for r in rows],
                         [('M001', '2', '0.1234', 'primeiro', 'x'), ('M002', '5', '0.5678', 'segundo', 'y')])

    def test_cancel_or_existing_output_never_overwrites(self):
        original = self.source.read_bytes()
        with patch('rodovia.manual_annotation.cv2.namedWindow'), patch('rodovia.manual_annotation.cv2.imshow'), patch('rodovia.manual_annotation.cv2.getWindowProperty', return_value=1), patch('rodovia.manual_annotation.cv2.waitKeyEx', return_value=27), patch('rodovia.manual_annotation.cv2.destroyAllWindows'):
            self.assertIsNone(review_classes(self.video, self.source, self.line, self.output))
        self.assertFalse(self.output.exists())
        with self.assertRaises(FileExistsError):
            review_classes(self.video, self.source, self.line, self.source)
        self.assertEqual(self.source.read_bytes(), original)
        self.output.write_text('preservar')
        with self.assertRaises(FileExistsError):
            review_classes(self.video, self.source, self.line, self.output)
        self.assertEqual(self.output.read_text(), 'preservar')

    def test_invalid_frame_or_line_is_rejected(self):
        self.source.write_text('id_manual,classe,frame,tempo_s\nM1,carro,9,1\n')
        with self.assertRaisesRegex(ValueError, 'frame fora'):
            review_classes(self.video, self.source, self.line, self.output)
        self.assertFalse(self.output.exists())


if __name__ == '__main__':
    unittest.main()
