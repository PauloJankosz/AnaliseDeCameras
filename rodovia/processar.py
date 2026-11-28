"""Pipeline MP4: detecção/rastreamento, contagem, velocidade disponível e vídeo."""
import argparse
import csv
import json
import math
import shlex
import sys
from collections import Counter, defaultdict
from pathlib import Path

import cv2

from . import classic_pipeline, yolo_pipeline, two_line_speed
from .compare_two_line import digest
from .counting import ClassVotes, LineCounter
from .roi import load_roi
from .timestamps import load_times

ROOT = Path(__file__).resolve().parents[1]
COLORS = {'carro': (0,255,0), 'moto': (255,0,0), 'onibus': (0,255,255),
          'caminhao': (0,0,255), 'indeterminado': (180,180,180)}
DIRECTIONS = {32: ('negativo-positivo',), 34: ('negativo-positivo', 'positivo-negativo')}


def camera_config(camera, size):
    if camera not in DIRECTIONS:
        raise ValueError('Câmeras suportadas: 32 e 34')
    roi = ROOT/'config'/'mascaras'/f'cam{camera}.json'
    line = ROOT/'config'/'mascaras'/f'cam{camera}_linha.json'
    load_roi(roi, *size)
    data = json.loads(line.read_text(encoding='utf-8'))
    if data.get('resolucao') != list(size):
        raise ValueError('Resolução diferente da linha de contagem')
    for direction in DIRECTIONS[camera]:
        LineCounter(*data['pontos'], direction, 5)
    return roi, line, data


def count_tracks(tracks, times, line, directions, output):
    grouped = two_line_speed.load_tracks(tracks, times)
    votes = ClassVotes()
    counters = {d: LineCounter(*line['pontos'], d, 5) for d in directions}
    rows = sorted(((r['frame'], tid, r) for tid, items in grouped.items() for r in items),
                  key=lambda r: (r[0], r[1]))
    events = []
    for frame, tid, row in rows:
        cls = votes.update(tid, row['classe'])
        for direction, counter in counters.items():
            event = counter.update(tid, row['point'], frame, times[frame], cls)
            if event:
                events.append(dict(zip(('track_id','frame','tempo_s','sentido','classe'), event)))
    with Path(output).open('x', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=['track_id','frame','tempo_s','sentido','classe'])
        writer.writeheader()
        writer.writerows(events)
    return grouped, events


def annotate_video(video, output, grouped, events, speeds, times, line, label, warning):
    """Renderiza apenas dados calculados nesta execução, com confirmação causal."""
    cap = cv2.VideoCapture(str(video))
    writer = None
    try:
        size, fps = (int(cap.get(3)), int(cap.get(4))), cap.get(5)
        writer = cv2.VideoWriter(str(output), cv2.VideoWriter_fourcc(*'mp4v'), fps, size)
        if not cap.isOpened() or not writer.isOpened():
            raise ValueError('Não foi possível abrir vídeo/saída')
        rows, by_event = defaultdict(list), defaultdict(list)
        for tid, items in grouped.items():
            for r in items:
                rows[r['frame']].append((tid,r))
        for event in events:
            by_event[event['frame']].append(event)
        totals, classes, senses = Counter(), Counter(), {}
        votes = ClassVotes()
        index = 0
        while True:
            ok, image = cap.read()
            if not ok:
                break
            if index >= len(times):
                raise ValueError('Quadro sem tempo')
            for e in by_event[index]:
                totals[e['sentido']] += 1
                classes[e['classe']] += 1
                senses[e['track_id']] = e['sentido']
            for tid, row in rows[index]:
                cls = votes.update(tid,row['classe'])
                color = COLORS.get(cls, COLORS['indeterminado'])
                x1,y1,x2,y2 = map(round,row['box'])
                text = f'ID {tid} {cls}'
                if tid in senses:
                    text += ' '+{'negativo-positivo':'neg->pos', 'positivo-negativo':'pos->neg'}[senses[tid]]
                speed = speeds.get(tid)
                if speed and speed['status'] == two_line_speed.STATUS and index >= int(speed['disponivel_frame']):
                    text += f" ~{float(speed['velocidade_kmh']):.1f} km/h EXP"
                cv2.rectangle(image,(x1,y1),(x2,y2),color,2)
                width = cv2.getTextSize(text,0,.4,1)[0][0]
                origin = (max(0,min(x1,size[0]-width-1)), max(115,y1-5))
                cv2.putText(image,text,origin,0,.4,(0,0,0),3)
                cv2.putText(image,text,origin,0,.4,color,1)
            a,b = line['pontos']
            cv2.line(image,tuple(a),tuple(b),(255,0,255),2)
            if warning == two_line_speed.WARNING:
                for j,(a,b) in enumerate(two_line_speed.LINES):
                    col = (0,255,255) if j==0 else (255,0,0)
                    cv2.line(image,a,b,col,2)
                    cv2.putText(image,f'L{j+1}',(a[0],a[1]-6),0,.5,col,1)
            cv2.rectangle(image,(0,0),(size[0],100),(0,0,0),-1)
            lines = [f'{label} | quadro {index} | tempo {times[index]:.4f}s', warning,
                     'Eventos de linha: '+str(sum(totals.values()))+' | '+' '.join(f'{k}: {v}' for k,v in totals.items()),
                     'Classes nos eventos: '+' '.join(f'{k}: {v}' for k,v in classes.items())]
            for n,text in enumerate(lines):
                cv2.putText(image,text,(6,19+n*24),0,.43,(255,255,255),1)
            writer.write(image)
            index += 1
        if index != len(times):
            raise ValueError('Vídeo e tempos divergentes')
        return index
    finally:
        cap.release()
        if writer is not None:
            writer.release()


def run(video, camera, method, output, timestamps=None, command=None, device=None,
        distance=two_line_speed.DISTANCE):
    video, output = Path(video).resolve(), Path(output).resolve()
    if method not in ('classico','yolo','ambos'):
        raise ValueError('Método inválido')
    if not video.is_file():
        raise FileNotFoundError(video)
    if video.suffix.lower() != '.mp4':
        raise ValueError('Entrada deve ser arquivo MP4 local')
    if output.exists():
        raise FileExistsError('Diretório de saída já existe; escolha outro')
    cap = cv2.VideoCapture(str(video))
    try:
        size, fps, nframes = (int(cap.get(3)),int(cap.get(4))), cap.get(5), int(cap.get(7))
        if not cap.isOpened() or not math.isfinite(fps) or not 0<fps<=120 or nframes<1:
            raise ValueError('MP4 inválido')
    finally:
        cap.release()
    roi, line_path, line = camera_config(camera,size)
    auto_times = video.with_name(video.stem+'_tempos.csv')
    time_path = Path(timestamps).resolve() if timestamps is not None else (auto_times if auto_times.exists() else None)
    times = load_times(time_path) if time_path else [i/fps for i in range(nframes)]
    if len(times)!=nframes:
        raise ValueError('Quantidade de timestamps diferente do MP4')
    methods = ['classico','yolo'] if method=='ambos' else [method]
    model = ROOT/'yolo11n.pt'
    if 'yolo' in methods and not model.is_file():
        raise FileNotFoundError(f'Pesos locais necessários: {model}')
    summary = dict(status='EM_EXECUCAO',comando=command, video=str(video),camera=camera,
                   metodos_solicitados=methods,configuracao={'roi':str(roi),'linha':str(line_path),
                   'sentidos':DIRECTIONS[camera], 'histerese_px':5,'min_observacoes_classe':3,'concordancia_classe':.7,
                   'classico':{'min_area':150,'max_distance':65,'warmup':30,'max_missing':10},
                   'yolo':{'modelo':str(model),'conf':.15,'imgsz':640,'device':device},
                   'distancia_linhas_velocidade_m':distance if camera==32 else None},
                   timestamp_origem=str(time_path) if time_path else 'FPS nominal MP4; tempo de captura desconhecido',
                   quadros=nframes,resolucao=size,fps_reproducao=fps,
                   avisos=['Eventos de linha e IDs não são veículos corretamente identificados; nenhuma avaliação de precisão executada.',
                           'Reprodução dos vídeos usa FPS do MP4; lacunas de captura não são retemporizadas neste comando.'],
                   resultados={},entradas_sha256={str(p):digest(p) for p in [video,roi,line_path]+([time_path] if time_path else [])})
    if not time_path:
        summary['avisos'].append('Sem timestamps reais: tempos nominais apenas; velocidade desabilitada.')
    output.mkdir(parents=True, exist_ok=False)
    manifest = output/'resumo.json'
    try:
        for method in methods:
            directory = output/method
            directory.mkdir()
            stage = classic_pipeline.run if method=='classico' else yolo_pipeline.run
            kwargs = dict(output=directory/'deteccao.mp4',roi_path=roi,times_path=time_path)
            if method=='yolo':
                kwargs.update(model_path=str(model),device=device)
            detected = stage(video,**kwargs)
            tracks = Path(detected['csv_trilhas'])
            events_path = directory/'contagem_eventos.csv'
            grouped, events = count_tracks(tracks,times,line,DIRECTIONS[camera],events_path)
            speeds, speed_summary = {}, None
            if camera==32 and time_path:
                speed_summary = two_line_speed.run(tracks,time_path,directory/'velocidade',
                                                  'MOG2 + centroide' if method=='classico' else 'YOLO11 + ByteTrack',
                                                  distance=distance)
                with (directory/'velocidade_resultados.csv').open(newline='',encoding='utf-8') as f:
                    speeds = {r['track_id']:r for r in csv.DictReader(f)}
                warning = two_line_speed.WARNING
            else:
                warning = 'Velocidade indisponivel: '+('ausencia de calibracao adequada' if camera!=32 else 'sem timestamps reais')
            annotated = directory/'anotado.mp4'
            frames = annotate_video(video,annotated,grouped,events,speeds,times,line,
                                    'MOG2 + centroide' if method=='classico' else 'YOLO11 + ByteTrack',warning)
            summary['resultados'][method] = dict(quadros_processados=frames,ids_observados=len(grouped),
                eventos_contagem=len(events),contagens_por_sentido=dict(Counter(e['sentido'] for e in events)),
                classes_nos_eventos=dict(Counter(e['classe'] for e in events)),
                velocidades_calculadas=speed_summary['velocidades_calculadas'] if speed_summary else 0,
                velocidade_status=two_line_speed.STATUS if speed_summary else warning,
                trilhas=str(tracks),eventos=str(events_path),video=str(annotated),deteccao=detected)
        summary['status']='CONCLUIDO'
    except Exception as exc:
        summary.update(status='FALHOU',erro=str(exc))
        raise
    finally:
        manifest.write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return summary


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--video',required=True,type=Path)
    p.add_argument('--camera',required=True,type=int,choices=[32,34])
    p.add_argument('--metodo',choices=['classico','yolo','ambos'],default='ambos')
    p.add_argument('--tempos',type=Path)
    p.add_argument('--saida',required=True,type=Path)
    p.add_argument('--dispositivo',help='Dispositivo Ultralytics, ex.: cpu ou 0')
    p.add_argument('--distancia-m',type=float,default=two_line_speed.DISTANCE,
                   help='distância entre as linhas de velocidade da câmera 32, em metros')
    return p


def main():
    args = parser().parse_args()
    result = run(args.video,args.camera,args.metodo,args.saida,args.tempos,
                 command=shlex.join([sys.executable,'-m','rodovia.processar',*sys.argv[1:]]),device=args.dispositivo,
                 distance=args.distancia_m)
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
