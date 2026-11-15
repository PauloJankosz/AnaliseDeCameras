import csv
import json
import tempfile
import unittest
from pathlib import Path

from rodovia.evaluate import assess, evaluate_files, load_manual, match_events


def event(time, ident='1', cls='carro', speed=None):
    return {'time': time, 'id': ident, 'class': cls, 'speed': speed, 'frame': 0, 'observacoes': ''}


class EvaluationTests(unittest.TestCase):
    def test_one_to_one_duplicates_and_tolerance(self):
        manual = [event(1, 'm1'), event(2, 'm2')]
        automatic = [event(1.01, 'a1'), event(1.02, 'a2'), event(2.5, 'a3')]
        self.assertEqual(match_events(manual, automatic, .1), [(0, 0)])
        metrics, details = assess(manual, automatic, .1)
        self.assertEqual(metrics['eventos']['tp'], 1)
        self.assertEqual(metrics['eventos']['fp'], 2)
        self.assertEqual(metrics['eventos']['fn'], 1)
        self.assertEqual(sum(r['situacao'] == 'automatico_sem_par' for r in details), 2)
        self.assertEqual(len(match_events(manual, automatic, .5)), 2)

    def test_matching_maximizes_cardinality_before_distance(self):
        manual = [event(0, 'm1'), event(.2, 'm2')]
        automatic = [event(.1, 'a1'), event(.3, 'a2')]
        self.assertEqual(len(match_events(manual, automatic, .11)), 2)

    def test_missing_and_empty_sets(self):
        self.assertEqual(match_events([], [event(1)], 1), [])
        metrics, _ = assess([event(1, 'm')], [], .1)
        self.assertEqual(metrics['eventos']['fn'], 1)
        self.assertIsNone(metrics['eventos']['precisao'])
        with self.assertRaises(ValueError):
            match_events([], [], -1)

    def test_indeterminate_is_not_class_correct_or_incorrect(self):
        manual = [event(1, 'm1', 'carro'), event(2, 'm2', 'indeterminado')]
        automatic = [event(1, 'a1', 'indeterminado'), event(2, 'a2', 'moto')]
        metrics, _ = assess(manual, automatic, .1)
        self.assertEqual(metrics['eventos']['tp'], 2)
        self.assertEqual(metrics['classes']['pares_com_ambas_classes_conhecidas'], 0)
        self.assertEqual(metrics['classes']['predicao_indeterminada_com_referencia'], 1)
        self.assertEqual(metrics['classes']['referencia_indeterminada'], 1)
        self.assertIsNone(metrics['classes']['por_classe']['carro']['recall'])

    def test_manual_duplicate_ids_and_inconsistent_time(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'manual.csv'
            p.write_text('id_manual,classe,frame,tempo_s\na,carro,0,0\na,moto,1,1\n')
            with self.assertRaises(ValueError): load_manual(p, [0, 1])
            p.write_text('id_manual,classe,frame,tempo_s\na,carro,0,1\n')
            with self.assertRaises(ValueError): load_manual(p, [0, 1])

    def test_reports_compare_speeds_only_same_manual_vehicle(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root/'times.csv').write_text('quadro,tempo_s\n0,0\n1,1\n2,2\n')
            (root/'manual.csv').write_text('id_manual,classe,frame,tempo_s,observacoes\nM1,carro,1,1,\nM2,moto,2,2,\n')
            (root/'a.csv').write_text('track_id,frame,tempo_s,classe,velocidade_status,velocidade_velocidade_kmh\nA,1,1,carro,experimental,50\nB,2,2,moto,experimental,40\n')
            (root/'b.csv').write_text('track_id,frame,tempo_s,classe,velocidade_status,velocidade_velocidade_kmh\nZ,1,1,carro,experimental,55\nY,2,2,moto,rejeitada,\n')
            paths = evaluate_files(root/'manual.csv', root/'times.csv', {'a':root/'a.csv','b':root/'b.csv'}, .1, root/'report')
            with paths[1].open() as f: rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]['id_manual'], 'M1')
            self.assertEqual(float(rows[0]['diferenca_2_menos_1_kmh']), 5)
            report = json.loads(paths[3].read_text())
            self.assertEqual(report['metodos']['a']['eventos']['tp'], 2)
            self.assertEqual(report['metodos']['b']['velocidade']['cobertura_nos_pares'], .5)
            with self.assertRaises(ValueError):
                evaluate_files(root/'manual.csv', root/'times.csv', {'a':root/'a.csv'}, .1, root/'report')


if __name__ == '__main__': unittest.main()
