"""Anotação manual independente dos detectores, quadro a quadro."""
import csv
import json
from pathlib import Path

import cv2

from .timestamps import load_times


FIELDS = ['id_manual', 'classe', 'frame', 'tempo_s', 'observacoes']
CLASSES = {'1': 'carro', '2': 'moto', '3': 'onibus', '4': 'caminhao', '5': 'indeterminado'}


def annotate(video, times_path, line_path, output):
    output = Path(output)
    if output.exists():
        raise FileExistsError(f'Arquivo já existe: {output}. Escolha outro nome.')
    times = load_times(times_path)
    line = json.loads(Path(line_path).read_text(encoding='utf-8'))
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise ValueError('Vídeo não pôde ser aberto')
    size = [int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))]
    if line['resolucao'] != size:
        cap.release()
        raise ValueError('Resolução da linha diferente do vídeo')
    title = 'Anotacao manual'
    annotations = []
    index = 0
    print('Setas esq/dir ou A/D: quadro; J/L: 10 quadros; 1 carro, 2 moto, 3 onibus, 4 caminhao, 5 indeterminado; U desfaz ultima anotacao; S salva; Esc cancela.')
    try:
        cv2.namedWindow(title, cv2.WINDOW_NORMAL)
        while True:
            cap.set(cv2.CAP_PROP_POS_FRAMES, index)
            ok, frame = cap.read()
            if not ok:
                raise ValueError(f'Não foi possível ler o quadro {index}')
            cv2.line(frame, *[tuple(p) for p in line['pontos']], (0, 255, 255), 2)
            cv2.rectangle(frame, (0, 0), (size[0], 64), (0, 0, 0), -1)
            cv2.putText(frame, f'Quadro {index} tempo {times[index]:.4f} s | anotados {len(annotations)}', (8, 20), cv2.FONT_HERSHEY_SIMPLEX, .5, (255,255,255), 1)
            cv2.putText(frame, 'A/D: quadro  J/L: 10  1-5: classe  U: desfaz  S: salvar  Esc: cancelar', (8, 46), cv2.FONT_HERSHEY_SIMPLEX, .4, (255,255,255), 1)
            cv2.imshow(title, frame)
            key = cv2.waitKeyEx(0)
            if key == 27 or cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) < 1:
                return None
            if key in (ord('a'), 2424832, 65361):
                index = max(0, index - 1)
            elif key in (ord('d'), 2555904, 65363):
                index = min(len(times)-1, index + 1)
            elif key == ord('j'):
                index = max(0, index - 10)
            elif key == ord('l'):
                index = min(len(times)-1, index + 10)
            elif key == ord('u') and annotations:
                print('Removida:', annotations.pop())
            elif key in map(ord, CLASSES):
                label = CLASSES[chr(key)]
                item = {'id_manual': f'M{len(annotations)+1:03d}', 'classe': label,
                        'frame': index, 'tempo_s': f'{times[index]:.4f}', 'observacoes': ''}
                annotations.append(item)
                print('Anotado:', item)
            elif key == ord('s'):
                output.parent.mkdir(parents=True, exist_ok=True)
                with output.open('x', newline='', encoding='utf-8') as f:
                    writer = csv.DictWriter(f, fieldnames=FIELDS)
                    writer.writeheader()
                    writer.writerows(annotations)
                return output
    finally:
        cap.release()
        cv2.destroyAllWindows()


def review_classes(video, annotations_path, line_path, output):
    """Revê apenas a classe; grava novo CSV após confirmar todas as linhas."""
    source, output = Path(annotations_path), Path(output)
    if source.resolve() == output.resolve() or output.exists():
        raise FileExistsError(f'Saída já existe ou coincide com a entrada: {output}')
    with source.open(newline='', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames
        if not fields or len(fields) != len(set(fields)) or not {'id_manual', 'classe', 'frame', 'tempo_s'}.issubset(fields):
            raise ValueError('CSV manual deve conter id_manual, classe, frame e tempo_s')
        annotations = list(reader)
    if not annotations:
        raise ValueError('CSV manual não contém anotações')
    ids = [row['id_manual'] for row in annotations]
    if any(not ident.strip() for ident in ids) or len(set(ids)) != len(ids):
        raise ValueError('IDs manuais devem ser únicos e não vazios')
    try:
        frames = [int(row['frame']) for row in annotations]
    except (ValueError, TypeError) as exc:
        raise ValueError('Todos os frames devem ser inteiros') from exc
    if any(frame < 0 for frame in frames):
        raise ValueError('Frames não podem ser negativos')
    line = json.loads(Path(line_path).read_text(encoding='utf-8'))
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise ValueError('Vídeo não pôde ser aberto')
    size = [int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))]
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if line['resolucao'] != size or total_frames <= 0 or max(frames) >= total_frames:
        cap.release()
        raise ValueError('Resolução incompatível ou frame fora do vídeo')
    title = 'Revisao manual de classes'
    reviewed = set()
    index, displayed = 0, frames[0]
    print('1 carro, 2 moto, 3 onibus, 4 caminhao, 5 indeterminado; '
          'N/P anotacao seguinte/anterior; A/D quadro anterior/seguinte; '
          'J/L dez quadros; R retorna ao quadro anotado; S salva quando todas revisadas; Esc cancela.')
    try:
        cv2.namedWindow(title, cv2.WINDOW_NORMAL)
        while True:
            cap.set(cv2.CAP_PROP_POS_FRAMES, displayed)
            ok, frame = cap.read()
            if not ok:
                raise ValueError(f'Não foi possível ler o quadro {displayed}')
            cv2.line(frame, *[tuple(p) for p in line['pontos']], (0, 255, 255), 2)
            cv2.rectangle(frame, (0, 0), (size[0]-1, 76), (0, 0, 0), -1)
            row = annotations[index]
            text = f"{index+1}/{len(annotations)} ID {row['id_manual']} | classe {row['classe']} | {'REVISADO' if index in reviewed else 'PENDENTE'}"
            cv2.putText(frame, text, (8, 19), cv2.FONT_HERSHEY_SIMPLEX, .45, (255,255,255), 1)
            cv2.putText(frame, f"Anotacao: quadro {row['frame']} tempo {row['tempo_s']} s | quadro exibido: {displayed}", (8, 39), cv2.FONT_HERSHEY_SIMPLEX, .42, (255,255,255), 1)
            cv2.putText(frame, '1-5 classe | N/P anotacao | A/D quadro | J/L +-10 | R original | S salva | Esc cancela', (8, 60), cv2.FONT_HERSHEY_SIMPLEX, .36, (255,255,255), 1)
            cv2.imshow(title, frame)
            key = cv2.waitKeyEx(0)
            if key == 27 or cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) < 1:
                return None
            if key in (ord('n'), 65364, 2621440):
                index = min(index + 1, len(annotations)-1); displayed = frames[index]
            elif key in (ord('p'), 65362, 2490368):
                index = max(index - 1, 0); displayed = frames[index]
            elif key in (ord('a'), 65361, 2424832):
                displayed = max(0, displayed - 1)
            elif key in (ord('d'), 65363, 2555904):
                displayed = min(total_frames - 1, displayed + 1)
            elif key == ord('j'):
                displayed = max(0, displayed - 10)
            elif key == ord('l'):
                displayed = min(total_frames - 1, displayed + 10)
            elif key == ord('r'):
                displayed = frames[index]
            elif key in map(ord, CLASSES):
                annotations[index]['classe'] = CLASSES[chr(key)]
                reviewed.add(index)
                print(f"Revisado {row['id_manual']}: {row['classe']} ({len(reviewed)}/{len(annotations)})")
                if index < len(annotations)-1:
                    index += 1; displayed = frames[index]
            elif key == ord('s'):
                if len(reviewed) != len(annotations):
                    print(f'Confirme a classe de todas as anotações antes de salvar: {len(reviewed)}/{len(annotations)}.')
                    continue
                output.parent.mkdir(parents=True, exist_ok=True)
                with output.open('x', newline='', encoding='utf-8') as f:
                    writer = csv.DictWriter(f, fieldnames=fields)
                    writer.writeheader()
                    writer.writerows(annotations)
                return output
    finally:
        cap.release()
        cv2.destroyAllWindows()
