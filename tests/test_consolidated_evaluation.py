import csv
import json
import tempfile
import unittest
from pathlib import Path

from rodovia.consolidated_evaluation import evaluate_consolidated


class ConsolidatedTests(unittest.TestCase):
    def test_explicit_exception_only_for_identified_pair_and_uniform_unmatched(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p/'t').write_text('quadro,tempo_s\n0,0\n1,0.2\n2,0.6\n')
            (p/'m').write_text('id_manual,classe,frame,tempo_s\nM1,carro,0,0\nM2,moto,1,0.2\n')
            (p/'a').write_text('track_id,frame,tempo_s,sentido,classe\nA,0,0,a,moto\nB,2,0.6,b,carro\n')
            changes = [dict(metodo='x', id_manual='M1', arquivo_origem=str(p/'a'), linha_origem=3,
                            track_id='B', frame=2, confirmacao='inspeção humana',
                            excecao_temporal={'delta_s': .6, 'justificativa': 'confirmação visual específica'}),
                       dict(metodo='x', id_manual='M2', arquivo_origem=str(p/'a'), linha_origem=2,
                            track_id='A', frame=0, confirmacao='inspeção humana')]
            (p/'c').write_text(json.dumps(changes))
            paths = evaluate_consolidated(p/'m', p/'t', {'x': [p/'a']}, .5, p/'audit', p/'c')
            report = json.loads(paths[-1].read_text(encoding='utf-8'))
            self.assertEqual(report['metodos']['x']['eventos']['tp'], 2)
            self.assertIn('exceção temporal', report['criterios']['protocolo'])
            changes[0].pop('excecao_temporal')
            (p/'c').write_text(json.dumps(changes))
            with self.assertRaises(ValueError):
                evaluate_consolidated(p/'m', p/'t', {'x': [p/'a']}, .5, p/'reject', p/'c')
            changes[0]['sem_par'] = True
            (p/'c').write_text(json.dumps(changes))
            paths = evaluate_consolidated(p/'m', p/'t', {'x': [p/'a']}, .5, p/'uniform', p/'c')
            result = json.loads(paths[-1].read_text(encoding='utf-8'))['metodos']['x']['eventos']
            self.assertEqual((result['tp'], result['fp'], result['fn']), (1, 1, 1))
            with paths[1].open() as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(sum(r['situacao'] == 'automatico_sem_par' for r in rows), 1)

    def test_human_confirmed_swap_checks_identity_and_tolerance(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p/'t').write_text('quadro,tempo_s\n0,0\n1,0.1\n2,0.2\n')
            (p/'m').write_text('id_manual,classe,frame,tempo_s\nM1,carro,1,0.1\nM2,moto,2,0.2\n')
            (p/'a').write_text('track_id,frame,tempo_s,sentido,classe\nA,1,0.1,a,moto\nB,2,0.2,b,carro\n')
            changes = [dict(metodo='x', id_manual='M1', arquivo_origem=str(p/'a'), linha_origem=3,
                            track_id='B', frame=2, confirmacao='Revisão visual humana'),
                       dict(metodo='x', id_manual='M2', arquivo_origem=str(p/'a'), linha_origem=2,
                            track_id='A', frame=1, confirmacao='Revisão visual humana')]
            (p/'c').write_text(json.dumps(changes))
            paths = evaluate_consolidated(p/'m', p/'t', {'x': [p/'a']}, .2, p/'out', p/'c')
            result = json.loads(paths[-1].read_text(encoding='utf-8'))
            matrix = result['metodos']['x']['classes']['matriz_referencia_por_predicao']
            self.assertEqual((matrix['carro']['carro'], matrix['moto']['moto']), (1, 1))
            self.assertEqual(len(result['correcoes_confirmadas']), 2)
            with paths[1].open() as f:
                pairs = {r['id_manual']: r['id_automatico'] for r in csv.DictReader(f)}
            self.assertEqual(pairs, {'M1': 'B', 'M2': 'A'})
            with self.assertRaises(ValueError):
                evaluate_consolidated(p/'m', p/'t', {'x': [p/'a']}, .01, p/'invalid', p/'c')
            changes[1]['linha_origem'] = 3
            (p/'c').write_text(json.dumps(changes))
            with self.assertRaises(ValueError):
                evaluate_consolidated(p/'m', p/'t', {'x': [p/'a']}, .2, p/'invalid2', p/'c')

    def test_opposite_directions_simultaneous_events_and_unmatched(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root/'times.csv').write_text('quadro,tempo_s\n0,0\n1,1\n2,2\n3,3\n')
            (root/'manual.csv').write_text('id_manual,classe,frame,tempo_s\nM1,carro,1,1\nM2,moto,1,1\nM3,caminhao,3,3\n')
            (root/'a.csv').write_text('track_id,frame,tempo_s,sentido,classe,extra\n7,1,1,positivo-negativo,carro,x\n9,0,0,positivo-negativo,carro,z\n')
            (root/'b.csv').write_text('track_id,frame,tempo_s,sentido,classe,extra\n7,1,1,negativo-positivo,moto,y\n')
            paths = evaluate_consolidated(root/'manual.csv', root/'times.csv',
                                          {'teste': [root/'a.csv', root/'b.csv']}, .1, root/'out')
            with paths[0].open() as f:
                events = list(csv.DictReader(f))
            self.assertEqual([r['extra'] for r in events], ['x', 'z', 'y'])
            self.assertEqual([r['classe'] for r in events], ['carro', 'carro', 'moto'])
            with paths[1].open() as f:
                pairs = list(csv.DictReader(f))
            matched = [r for r in pairs if r['situacao'] == 'pareado']
            self.assertEqual(len(matched), 2)
            self.assertEqual(len({r['id_manual'] for r in matched}), 2)
            self.assertEqual(len({(r['arquivo_origem'], r['linha_origem']) for r in matched}), 2)
            self.assertEqual({r['sentido'] for r in matched}, {'positivo-negativo', 'negativo-positivo'})
            self.assertEqual(sum(r['situacao'] == 'manual_sem_par' for r in pairs), 1)
            self.assertEqual(sum(r['situacao'] == 'automatico_sem_par' for r in pairs), 1)
            report = json.loads(paths[5].read_text(encoding='utf-8'))['metodos']['teste']
            self.assertEqual((report['eventos']['tp'], report['eventos']['fp'], report['eventos']['fn']), (2, 1, 1))
            self.assertEqual(report['ambiguidades_sentidos_distintos'], 2)
            self.assertEqual(report['duplicidades_candidatas_mesmo_id'], 1)
            with self.assertRaises(ValueError):
                evaluate_consolidated(root/'manual.csv', root/'times.csv', {'teste': [root/'a.csv']}, .1, root/'out')

    def test_no_matches(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p/'t').write_text('quadro,tempo_s\n0,0\n1,1\n')
            (p/'m').write_text('id_manual,classe,frame,tempo_s\nM,moto,1,1\n')
            (p/'a').write_text('track_id,frame,tempo_s,sentido,classe\nA,0,0,negativo-positivo,indeterminado\n')
            paths = evaluate_consolidated(p/'m', p/'t', {'x': [p/'a']}, .1, p/'out')
            result = json.loads(paths[-1].read_text(encoding='utf-8'))['metodos']['x']
            self.assertEqual((result['eventos']['tp'], result['eventos']['fp'], result['eventos']['fn']), (0, 1, 1))
            self.assertIsNone(result['classes']['cobertura_predicao_nos_pares'])


if __name__ == '__main__':
    unittest.main()
