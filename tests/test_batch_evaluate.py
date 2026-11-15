import csv
import json
import tempfile
import unittest
from pathlib import Path

from rodovia.batch_evaluate import run_batch


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for name in ('video.mp4', 'roi.json', 'linha.json', 'cal.json'):
            (self.root/name).write_text('{}')
        (self.root/'times.csv').write_text('quadro,tempo_s\n0,0\n1,1\n2,2\n')
        (self.root/'manual.csv').write_text('id_manual,classe,frame,tempo_s,observacoes\nM1,carro,1,1,\nM2,moto,2,2,\n')
        (self.root/'a.csv').write_text('track_id,frame,tempo_s,classe\nA,1,1,carro\nB,2,2,indeterminado\n')
        (self.root/'b.csv').write_text('track_id,frame,tempo_s,classe\nA,1,1,moto\n')
        self.base = {'id_camera': 'cam1', 'video': 'video.mp4', 'tempos': 'times.csv', 'manual': 'manual.csv',
                     'roi': 'roi.json', 'linha': 'linha.json', 'calibracao': None, 'parametros': {'origem': 'teste'}}

    def make_manifest(self, items):
        path = self.root/'manifest.json'
        path.write_text(json.dumps({'tolerancia_s': .1, 'gravacoes': items}))
        return path

    def test_aggregate_two_recordings_micro_and_indeterminate(self):
        a = {**self.base, 'id_gravacao': 'g1', 'metodos': {'classico': 'a.csv'}}
        b = {**self.base, 'id_gravacao': 'g2', 'id_camera': 'cam2', 'metodos': {'classico': 'b.csv', 'yolo': 'a.csv'}}
        out = run_batch(self.make_manifest([a,b]), self.root/'out')
        report = json.loads((out/'agregado.json').read_text())
        agg = report['agregado']['classico']
        self.assertEqual(agg['eventos']['tp'], 3)
        self.assertEqual(agg['eventos']['fn'], 1)
        self.assertEqual(agg['eventos']['f1'], 6/7)
        self.assertEqual(agg['matriz']['carro']['carro'], 1)
        self.assertEqual(agg['matriz']['carro']['moto'], 1)
        self.assertEqual(agg['predicao_indeterminada_com_referencia'], 1)
        self.assertEqual(agg['cobertura_classificacao_nos_pares'], 2/3)
        self.assertEqual(agg['cobertura_velocidade_nos_pares'], 0)
        self.assertEqual(report['agregado']['yolo']['gravacoes'], ['g2'])
        self.assertIsNone(report['gravacoes'][0]['configuracoes_e_entradas']['calibracao'])
        self.assertTrue((out/'g1_associacoes.csv').exists())
        self.assertTrue((out/'g2_relatorio.json').exists())
        self.assertEqual(len(report['manifesto']['sha256']), 64)
        with (out/'agregado.csv').open() as f: self.assertTrue(list(csv.DictReader(f)))
        with self.assertRaises(FileExistsError): run_batch(self.root/'manifest.json', out)

    def test_duplicate_ids_and_missing_ground_truth_fail_before_output(self):
        a = {**self.base, 'id_gravacao': 'g1', 'metodos': {'classico': 'a.csv'}}
        with self.assertRaises(ValueError): run_batch(self.make_manifest([a,a]), self.root/'out')
        self.assertFalse((self.root/'out').exists())
        b = {**a, 'id_gravacao': 'g2', 'manual': 'ausente.csv'}
        with self.assertRaises(FileNotFoundError): run_batch(self.make_manifest([a,b]), self.root/'out')
        self.assertFalse((self.root/'out').exists())

    def test_speed_without_declared_calibration_rejected(self):
        (self.root/'speed.csv').write_text('track_id,frame,tempo_s,classe,velocidade_status,velocidade_velocidade_kmh\nA,1,1,carro,experimental,40\n')
        a = {**self.base, 'id_gravacao': 'g1', 'metodos': {'classico': 'speed.csv'}}
        with self.assertRaises(ValueError): run_batch(self.make_manifest([a]), self.root/'out')
        self.assertFalse((self.root/'out').exists())


if __name__ == '__main__': unittest.main()
