import csv
import json
import tempfile
import unittest
from pathlib import Path, PureWindowsPath
from unittest.mock import patch

import cv2
import numpy as np

from rodovia import processar
from rodovia.classic_pipeline import load_frame_times


class ProcessarTests(unittest.TestCase):
    def fixture(self, root, camera=32, with_times=True):
        size = (704,480) if camera==32 else (1280,1024)
        video = root/'video com espacos.mp4'
        writer = cv2.VideoWriter(str(video),cv2.VideoWriter_fourcc(*'mp4v'),25,size)
        for _ in range(4):
            writer.write(np.zeros((size[1],size[0],3),np.uint8))
        writer.release()
        times = root/'tempos explicitos.csv'
        if with_times:
            times.write_text('quadro,tempo_s\n0,0\n1,.04\n2,.12\n3,.16\n')
        return video, times if with_times else None

    def stage(self, source, output, roi_path, times_path=None, **kwargs):
        tracks = output.with_name(output.stem+'_tracks.csv')
        with tracks.open('w',newline='') as f:
            w=csv.writer(f)
            w.writerow(['frame','track_id','x1','y1','x2','y2','classe'])
            for i,(x,y) in enumerate([(240,300),(300,230),(450,180),(490,140)]):
                w.writerow([i,1,x-10,y-10,x+10,y,'carro'])
        return {'csv_trilhas':str(tracks),'frames_processados':4}

    def test_cli_choices_and_path_spaces(self):
        args=processar.parser().parse_args(['--video','a b.mp4','--camera','32','--metodo','yolo','--saida','out dir'])
        self.assertEqual(args.video,Path('a b.mp4'))
        self.assertEqual(args.metodo,'yolo')
        for extra in [['--metodo','outro'],['--camera','15']]:
            with self.assertRaises(SystemExit):
                processar.parser().parse_args(['--video','a.mp4','--camera','32','--saida','out',*extra])
        # O argparse preserva caminhos nativos, sem dividir ou reconstruir strings.
        windows=r'C:\Videos com espacos\cam32.mp4'
        args=processar.parser().parse_args(['--video',windows,'--camera','32','--saida','out'])
        self.assertEqual(str(args.video),windows)
        self.assertEqual(PureWindowsPath(str(args.video)).name,'cam32.mp4')

    def test_config_and_resolution(self):
        roi,line,data=processar.camera_config(32,(704,480))
        self.assertTrue(roi.is_file())
        self.assertEqual(data['resolucao'],[704,480])
        self.assertEqual(processar.camera_config(34,(1280,1024))[2]['resolucao'],[1280,1024])
        with self.assertRaises(ValueError):
            processar.camera_config(32,(1280,1024))

    def test_missing_file_creates_nothing(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            with self.assertRaises(FileNotFoundError):
                processar.run(root/'missing.mp4',32,'ambos',root/'out')
            self.assertFalse((root/'out').exists())

    def test_camera32_order_and_new_intermediates(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); video,times=self.fixture(root); order=[]
            count=processar.count_tracks; speed=processar.two_line_speed.run
            def stage(*a,**kw):
                order.append('detectar');return self.stage(*a,**kw)
            def counter(*a,**kw):
                order.append('contar');return count(*a,**kw)
            def estimator(*a,**kw):
                order.append('velocidade');return speed(*a,**kw)
            with patch.object(processar.classic_pipeline,'run',side_effect=stage), \
                 patch.object(processar.yolo_pipeline,'run',side_effect=stage), \
                 patch.object(processar,'count_tracks',side_effect=counter), \
                 patch.object(processar.two_line_speed,'run',side_effect=estimator):
                result=processar.run(video,32,'ambos',root/'out',times,command='teste')
            self.assertEqual(order,['detectar','contar','velocidade']*2)
            self.assertEqual(set(result['resultados']),{'classico','yolo'})
            for m in ['classico','yolo']:
                self.assertEqual(result['resultados'][m]['velocidade_status'],processar.two_line_speed.STATUS)
                self.assertTrue((root/'out'/m/'velocidade_resultados.csv').is_file())
                self.assertTrue((root/'out'/m/'contagem_eventos.csv').is_file())
                c=cv2.VideoCapture(str(root/'out'/m/'anotado.mp4'))
                self.assertEqual(c.get(7),4);c.release()
            self.assertEqual(json.load(open(root/'out'/'resumo.json'))['status'],'CONCLUIDO')

    def test_camera34_has_no_speed(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);video,times=self.fixture(root,34)
            with patch.object(processar.yolo_pipeline,'run',side_effect=self.stage) as stage, \
                 patch.object(processar.two_line_speed,'run') as speed:
                result=processar.run(video,34,'yolo',root/'out',times)
            stage.assert_called_once();speed.assert_not_called()
            self.assertEqual(result['resultados']['yolo']['velocidades_calculadas'],0)
            self.assertIn('calibracao',result['resultados']['yolo']['velocidade_status'])
            self.assertEqual(len(result['configuracao']['sentidos']),2)

    def test_no_real_times_disables_speed(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);video,_=self.fixture(root,with_times=False)
            with patch.object(processar.classic_pipeline,'run',side_effect=self.stage), \
                 patch.object(processar.two_line_speed,'run') as speed:
                result=processar.run(video,32,'classico',root/'out')
            speed.assert_not_called()
            self.assertIn('FPS nominal',result['timestamp_origem'])

    def test_explicit_timestamps_override_autodiscovery(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);video,times=self.fixture(root)
            video.with_name(video.stem+'_tempos.csv').write_text('quadro,tempo_s\n0,100\n')
            self.assertEqual(load_frame_times(video,times),[0,.04,.12,.16])

    def test_existing_directory_preserved(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);video,times=self.fixture(root)
            out=root/'out';out.mkdir();protected=out/'dados.csv';protected.write_text('original')
            with self.assertRaises(FileExistsError):
                processar.run(video,32,'classico',out,times)
            self.assertEqual(protected.read_text(),'original')

    def test_bad_timestamps_fail_before_detection(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);video,times=self.fixture(root)
            times.write_text('quadro,tempo_s\n0,0\n1,0\n')
            with patch.object(processar.classic_pipeline,'run') as stage:
                with self.assertRaises(ValueError):
                    processar.run(video,32,'classico',root/'out',times)
            stage.assert_not_called()
            self.assertFalse((root/'out').exists())

    def test_failure_manifest_preserves_partial_artifacts(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);video,times=self.fixture(root)
            with patch.object(processar.classic_pipeline,'run',side_effect=RuntimeError('falha detector')):
                with self.assertRaises(RuntimeError):
                    processar.run(video,32,'classico',root/'out',times)
            self.assertEqual(json.load(open(root/'out'/'resumo.json'))['status'],'FALHOU')

    def test_real_classic_stage_from_raw_video(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);video,times=self.fixture(root)
            result=processar.run(video,32,'classico',root/'out',times)
            self.assertEqual(result['resultados']['classico']['quadros_processados'],4)
            self.assertTrue((root/'out'/'classico'/'deteccao_tracks.csv').is_file())

    def test_final_overlay_does_not_anticipate_speed(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);video,times_path=self.fixture(root)
            times=[0,.04,.12,.16]
            grouped={'a':[dict(frame=i,box=[10,140,40,170],point=[25,170],classe='carro') for i in range(4)]}
            speeds={'a':dict(status=processar.two_line_speed.STATUS,disponivel_frame='2',velocidade_kmh='70')}
            labels=[]
            original=cv2.putText
            def capture(image,text,*args):
                if text.startswith('ID '):labels.append(text)
                return original(image,text,*args)
            with patch.object(processar.cv2,'putText',side_effect=capture):
                processar.annotate_video(video,root/'out.mp4',grouped,[],speeds,times,
                    {'pontos':[[449,201],[349,168]]},'teste',processar.two_line_speed.WARNING)
            # Cada legenda é desenhada duas vezes (contorno e preenchimento).
            self.assertTrue(all('km/h' not in s for s in labels[:4]))
            self.assertTrue(all('~70.0 km/h EXP' in s for s in labels[4:]))


if __name__=='__main__':
    unittest.main()
