import tempfile
import unittest
from pathlib import Path

from rodovia.timestamps import load_times


class TimestampTests(unittest.TestCase):
    def test_reads_sequential_times(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / 'times.csv'
            path.write_text('quadro,tempo_s\n0,0\n1,0.04\n2,0.12\n', encoding='utf-8')
            self.assertEqual(load_times(path), [0, 0.04, 0.12])

    def test_real_timestamps_required_and_ordered(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / 'times.csv'
            path.write_text('quadro,tempo_s\n0,0\n1,0\n', encoding='utf-8')
            with self.assertRaises(ValueError):
                load_times(path)
            path.write_text('quadro,tempo_s\n0,0\n2,1\n', encoding='utf-8')
            with self.assertRaises(ValueError):
                load_times(path)
            path.write_text('quadro,tempo_s\n', encoding='utf-8')
            with self.assertRaises(ValueError):
                load_times(path)


if __name__ == '__main__':
    unittest.main()
