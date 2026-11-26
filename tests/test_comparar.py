import json
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from rodovia.comparar import run, parser


class CompararTests(unittest.TestCase):
    def fixture(self, root, size=(704,480), shifted=False, times=None):
        times=times or [0,.04,.12]
        paths=[root/'classico.mp4',root/'yolo.mp4']
        for path,label,background in zip(paths,('MOG2 + centroide','YOLO11 + ByteTrack'),(40,160)):
            w=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*'mp4v'),25,size)
            for i in range(3):
                frame=np.full((size[1],size[0],3),background,np.uint8)
                frame[:100]=0
                j=(i+1)%3 if shifted and path==paths[1] else i
                cv2.putText(frame,f'{label} | quadro {j} | tempo {times[j]:.4f}s',(6,19),0,.43,(255,255,255),1)
                cv2.putText(frame,'Aviso original | eventos 2 | ID 4 carro',(6,43),0,.43,(255,255,255),1)
                w.write(frame)
            w.release()
        timestamps=root/'tempos.csv'
        timestamps.write_text('quadro,tempo_s\n'+''.join(f'{i},{t}\n' for i,t in enumerate(times)))
        return *paths,timestamps

    def test_explicit_inputs_camera32_retain_content_and_time(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);left,right,times=self.fixture(root)
            before=[p.read_bytes() for p in (left,right,times)]
            r=run(root/'out.mp4',left=left,right=right,timestamps=times,real_time=True)
            self.assertEqual(r['resolucao'],[1408,528])
            self.assertEqual(r['indices_originais_por_quadro_saida'],[0,1,1,2])
            self.assertEqual(r['quadros'],4)
            cap=cv2.VideoCapture(str(root/'out.mp4'));ok,f=cap.read();cap.release()
            self.assertTrue(ok)
            self.assertLess(f[300,300].mean(),f[300,1000].mean())
            self.assertGreater(f[80:100,:704].max(),200)  # aviso preservado
            self.assertEqual(before,[p.read_bytes() for p in (left,right,times)])
            with self.assertRaises(ValueError):
                run(root/'out.mp4',left=left,right=right,timestamps=times)

    def test_manifest_camera34_native_resolution(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);left,right,times=self.fixture(root,(1280,1024))
            (root/'resumo.json').write_text(json.dumps(dict(status='CONCLUIDO',camera=34,quadros=3,
                timestamp_origem=str(times),resultados={'classico':{'video':str(left)},'yolo':{'video':str(right)}})))
            r=run(root/'out.mp4',results=root,real_time=True)
            self.assertEqual(r['resolucao'],[2560,1072])
            self.assertEqual(r['paineis_temporais_verificados'],3)
            self.assertAlmostEqual(r['duracao_player_s'],.16)

    def test_short_capture_intervals_raise_output_fps_without_losing_frames(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);left,right,times=self.fixture(root,times=[0,.01,.02])
            r=run(root/'out.mp4',left=left,right=right,timestamps=times,real_time=True)
            self.assertEqual(set(r['indices_originais_por_quadro_saida']),{0,1,2})
            self.assertEqual(r['fps_entrada'],25)
            self.assertEqual(r['fps_reproducao'],100)

    def test_shifted_input_fails_without_partial_output(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);left,right,times=self.fixture(root,shifted=True)
            with self.assertRaisesRegex(ValueError,'temporais divergentes'):
                run(root/'out.mp4',left=left,right=right,timestamps=times)
            self.assertFalse((root/'out.mp4').exists())
            self.assertFalse((root/'out.json').exists())

    def test_cli_and_incomplete_input_modes(self):
        args=parser().parse_args(['--resultados','results/run','--tempo-real','--saida','out.mp4'])
        self.assertTrue(args.tempo_real)
        self.assertEqual(args.resultados,Path('results/run'))
        with self.assertRaises(ValueError):
            run('out.mp4',left='left.mp4')
        with self.assertRaises(ValueError):
            run('out.mp4',results='run',left='left.mp4')

    def test_manifest_missing_method_and_changed_timestamps(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);left,right,times=self.fixture(root)
            m=dict(status='CONCLUIDO',camera=32,quadros=3,timestamp_origem=str(times),
                   resultados={'classico':{'video':str(left)}})
            p=root/'resumo.json';p.write_text(json.dumps(m))
            with self.assertRaisesRegex(ValueError,'ambos'):
                run(root/'out.mp4',results=root)
            m['resultados']['yolo']={'video':str(right)}
            m['entradas_sha256']={str(times):'hash incorreto'};p.write_text(json.dumps(m))
            with self.assertRaisesRegex(ValueError,'alterados'):
                run(root/'out.mp4',results=root)
            self.assertFalse((root/'out.mp4').exists())


if __name__=='__main__':
    unittest.main()
