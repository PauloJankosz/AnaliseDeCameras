import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from rodovia.compare_two_line import run, realtime_indices


class ComparisonTests(unittest.TestCase):
    def test_causal_mapping_holds_gaps_and_never_anticipates_events(self):
        times = [0, .0799, .1199, .1599]
        mapping = realtime_indices(times, 25)
        self.assertEqual(mapping, [0, 0, 1, 2, 3])
        for k, source in enumerate(mapping):
            self.assertLessEqual(times[source], k/25)
            if source+1 < len(times):
                self.assertGreater(times[source+1], k/25)
        # Evento confirmado no índice 2 só aparece após seu timestamp real.
        self.assertEqual(next(k for k,i in enumerate(mapping) if i >= 2), 3)
        self.assertLess(len(mapping)/25-times[-1], 2/25)

    def test_real_time_video_preserves_panels_and_event_frames(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inputs = self.fixture(root)
            result = run(*inputs, root/'out.mp4', real_time=True)
            self.assertEqual(result['indices_originais_por_quadro_saida'], [0,1,1,2])
            self.assertEqual(result['quadros'], 4)
            self.assertAlmostEqual(result['duracao_player_s'], .16)
            self.assertLessEqual(result['duracao_player_s']-.12, .08)
            # Decodificação verifica que repetições preservam ambos os painéis.
            cap = cv2.VideoCapture(str(root/'out.mp4'))
            frames = []
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                frames.append(frame)
            cap.release()
            self.assertEqual(len(frames), 4)
            self.assertLess(np.abs(frames[1].astype(float)-frames[2]).mean(), 1)
            self.assertGreater(np.abs(frames[0].astype(float)-frames[1]).mean(), .05)

    def fixture(self, root, order=(0,1,2), fps=25):
        paths = [root/'left.mp4', root/'right.mp4']
        for panel, path in enumerate(paths):
            writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*'mp4v'), fps, (704,480))
            for i in (range(3) if panel == 0 else order):
                frame = np.full((480,704,3), (40,160)[panel], np.uint8)
                frame[:64] = 0
                cv2.putText(frame, f'Frame {i}', (10,30), 0, .6, (255,255,255), 1)
                writer.write(frame)
            writer.release()
        times = root/'times.csv'
        times.write_text('quadro,tempo_s\n0,0\n1,.04\n2,.12\n')
        return *paths, times

    def test_sync_layout_and_preservation(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inputs = self.fixture(root)
            before = [p.read_bytes() for p in inputs]
            result = run(*inputs, root/'out.mp4')
            self.assertEqual(result['quadros'], 3)
            self.assertEqual(result['resolucao'], [1408,528])
            self.assertEqual(result['paineis_temporais_verificados'], 3)
            self.assertEqual(before, [p.read_bytes() for p in inputs])
            cap = cv2.VideoCapture(str(root/'out.mp4'))
            ok, frame = cap.read()
            cap.release()
            self.assertTrue(ok)
            self.assertLess(frame[200,200].mean(), frame[200,904].mean())
            saved = (root/'out.mp4').read_bytes()
            with self.assertRaises(ValueError):
                run(*inputs, root/'out.mp4')
            self.assertEqual(saved, (root/'out.mp4').read_bytes())

    def test_temporal_shift_is_rejected_and_cleaned(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inputs = self.fixture(root, order=(1,2,0))
            with self.assertRaisesRegex(ValueError, 'temporais divergentes'):
                run(*inputs, root/'out.mp4')
            self.assertFalse((root/'out.mp4').exists())
            self.assertFalse((root/'out.json').exists())

    def test_short_input_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inputs = self.fixture(root, order=(0,1))
            with self.assertRaisesRegex(ValueError, 'Quantidades'):
                run(*inputs, root/'out.mp4')
            self.assertFalse((root/'out.mp4').exists())

    def test_timestamps_count_is_checked(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inputs = self.fixture(root)
            inputs[2].write_text('quadro,tempo_s\n0,0\n1,.04\n2,.12\n3,.16\n')
            with self.assertRaisesRegex(ValueError, 'timestamps'):
                run(*inputs, root/'out.mp4')


if __name__ == '__main__':
    unittest.main()
