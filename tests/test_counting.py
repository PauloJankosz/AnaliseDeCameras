import unittest
import csv
import json
import tempfile
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

from rodovia.counting import ClassVotes, LineCounter, draw_count_panel, run


class CountingTests(unittest.TestCase):
    def test_valid_and_single_count(self):
        c = LineCounter((0, 0), (100, 0), hysteresis=2)
        self.assertIsNone(c.update('7', (50, -10), 0, '0.0', 'carro'))
        event = c.update('7', (50, 10), 1, '0.1', 'carro')
        self.assertEqual(event, ('7', 1, '0.1', 'negativo-positivo', 'carro'))
        c.update('7', (50, -10), 2, '0.2')
        self.assertIsNone(c.update('7', (50, 10), 3, '0.3'))
        self.assertEqual(c.total, 1)
        self.assertEqual(c.classes['carro'], 1)

    def test_reverse_direction(self):
        c = LineCounter((0, 0), (100, 0), hysteresis=2)
        c.update('1', (50, 10), 0, 0)
        self.assertIsNone(c.update('1', (50, -10), 1, 1))
        self.assertEqual(c.total, 0)

    def test_hysteresis(self):
        c = LineCounter((0, 0), (100, 0), hysteresis=5)
        for i, y in enumerate((-10, -2, 3, -1, 4)):
            self.assertIsNone(c.update('1', (50, y), i, i))
        self.assertIsNotNone(c.update('1', (50, 8), 5, 5))

    def test_crossing_outside_segment(self):
        c = LineCounter((0, 0), (100, 0), hysteresis=0)
        c.update('1', (150, -10), 0, 0)
        self.assertIsNone(c.update('1', (150, 10), 1, 1))

    def test_configured_reverse(self):
        c = LineCounter((0, 0), (100, 0), 'positivo-negativo')
        c.update('1', (50, 10), 0, 0)
        self.assertIsNotNone(c.update('1', (50, -10), 1, 1))

    def test_pipeline_detects_class_availability_from_csv(self):
        for class_value, expected in [(None, False), ('', False), ('desconhecido', False), ('carro', True)]:
            with self.subTest(class_value=class_value), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                video, tracks, line, output = (root / n for n in ('in.mp4', 'tracks.csv', 'line.json', 'out.mp4'))
                writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*'mp4v'), 10, (320, 240))
                self.assertTrue(writer.isOpened())
                for _ in range(2):
                    writer.write(np.zeros((240, 320, 3), dtype=np.uint8))
                writer.release()
                line.write_text(json.dumps({'pontos': [[0, 100], [300, 100]], 'resolucao': [320, 240]}))
                fields = ['frame', 'tempo_s', 'track_id', 'x1', 'y1', 'x2', 'y2']
                if class_value is not None:
                    fields.append('classe')
                with tracks.open('w', newline='') as f:
                    w = csv.DictWriter(f, fieldnames=fields)
                    w.writeheader()
                    for i, y in enumerate((80, 120)):
                        row = dict(frame=i, tempo_s=i / 10, track_id=7, x1=40, y1=y-20, x2=60, y2=y)
                        if class_value is not None:
                            row['classe'] = class_value
                        w.writerow(row)
                with patch('rodovia.counting.draw_count_panel', wraps=draw_count_panel) as panel:
                    total, events = run(video, tracks, line, output, 'negativo-positivo', 5)
                self.assertEqual(total, 1)
                self.assertTrue(output.exists())
                self.assertEqual([call.args[2] for call in panel.call_args_list], [expected, expected])
                with events.open(newline='') as f:
                    event = list(csv.DictReader(f))
                self.assertEqual(len(event), 1)
                self.assertEqual(event[0]['classe'], '' if class_value is None else 'indeterminado')

    def test_vote_tie_and_insufficient_evidence(self):
        votes = ClassVotes(2, 0.5)
        self.assertEqual(votes.update('1', 'carro'), 'indeterminado')
        self.assertEqual(votes.update('1', 'indeterminado'), 'indeterminado')
        self.assertEqual(votes.update('1', 'moto'), 'indeterminado')
        self.assertEqual(votes.update('2', ''), 'indeterminado')

    def test_vote_changes_only_after_sufficient_new_evidence(self):
        votes = ClassVotes(2, 0.7)
        self.assertEqual([votes.update('1', x) for x in ('carro', 'carro', 'moto', 'moto', 'moto', 'moto', 'moto')],
                         ['indeterminado', 'carro', 'indeterminado', 'indeterminado',
                          'indeterminado', 'indeterminado', 'moto'])

    def test_crossing_does_not_use_future_votes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            video, tracks, line, output = (root / n for n in ('in.mp4', 'tracks.csv', 'line.json', 'out.mp4'))
            writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*'mp4v'), 10, (320, 240))
            self.assertTrue(writer.isOpened())
            for _ in range(5):
                writer.write(np.zeros((240, 320, 3), dtype=np.uint8))
            writer.release()
            line.write_text(json.dumps({'pontos': [[0, 100], [300, 100]], 'resolucao': [320, 240]}))
            with tracks.open('w', newline='') as f:
                w = csv.writer(f)
                w.writerow(['frame', 'tempo_s', 'track_id', 'x1', 'y1', 'x2', 'y2', 'classe'])
                for i, label in enumerate(('indeterminado', 'indeterminado', 'carro', 'carro', 'carro')):
                    y = 80 if i == 0 else 120
                    w.writerow([i, i / 10, 7, 40, y - 20, 60, y, label])
            total, events = run(video, tracks, line, output, 'negativo-positivo', 5)
            with events.open(newline='') as f:
                event = list(csv.DictReader(f))
            self.assertEqual(total, 1)
            self.assertEqual(event[0]['frame'], '1')
            self.assertEqual(event[0]['classe'], 'indeterminado')

    def test_vote_parameter_validation(self):
        for minimum, agreement in ((0, 0.7), (1, 0.4), (1, 1.1)):
            with self.assertRaises(ValueError):
                ClassVotes(minimum, agreement)

    def test_panel_content_and_opaque_background(self):
        c = LineCounter((0, 0), (100, 0))
        c.total = 12
        c.classes['carro'] = 2
        for has_classes, expected in [(False, 'Classificação: indisponível'), (True, 'carro: 2')]:
            frame = np.full((100, 600, 3), 255, dtype=np.uint8)
            with patch('rodovia.counting.ImageDraw.ImageDraw.text', autospec=True) as draw_text:
                draw_count_panel(frame, c, has_classes)
            texts = [call.args[2] for call in draw_text.call_args_list]
            self.assertEqual(texts[0], 'Total: 12')
            self.assertIn(expected, texts[1])
            self.assertTrue(np.array_equal(frame[0, 0], [0, 0, 0]))


if __name__ == '__main__':
    unittest.main()
