"""Anotação manual independente dos detectores, quadro a quadro."""
import csv
import json
from pathlib import Path

import cv2

from .speed import load_times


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
