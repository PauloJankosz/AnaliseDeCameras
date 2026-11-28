"""Composição sem reamostragem dos demonstrativos alinhados de two_line_speed."""
import argparse
import hashlib
import json
import math
from bisect import bisect_right
from pathlib import Path

import cv2
import numpy as np

from .timestamps import load_times


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def realtime_indices(times, fps):
    """Amostragem causal: último quadro disponível em k/fps, sem antecipação.

    Inclui um slot no/apos último timestamp para preservar o último quadro.
    A duração inclui a exposição final de 1/fps (erro menor que 2/fps).
    """
    duration = times[-1] - times[0]
    return [bisect_right(times, times[0] + k/fps) - 1
            for k in range(math.ceil(duration*fps) + 1)]


def processar_header_matches(frame, index, times, label):
    """Confere o cabeçalho rasterizado do processar, tolerando compressão MP4.

    Além de similaridade, exige melhor ajuste ao índice esperado que aos seus
    vizinhos. Não é um sincronizador/OCR genérico para vídeos arbitrários.
    """
    observed = frame[:24, :, 0] > 128
    def error(i):
        template = np.zeros_like(frame[:24])
        cv2.putText(template, f'{label} | quadro {i} | tempo {times[i]:.4f}s',
                    (6, 19), 0, .43, (255,255,255), 1)
        expected = template[:, :, 0] > 128
        return np.count_nonzero(observed != expected), np.count_nonzero(observed | expected)
    mismatch, union = error(index)
    return (union > 0 and mismatch / union < .05 and
            all(mismatch < error(i)[0] for i in (index-1, index+1) if 0 <= i < len(times)))


def run(left, right, timestamps, output, real_time=False, *, processar_layout=False):
    output = Path(output)
    report = output.with_suffix('.json')
    inputs = [Path(left), Path(right), Path(timestamps)]
    if output.suffix.lower() != '.mp4':
        raise ValueError('Saída deve ser MP4')
    if any(p.exists() or p.resolve() in {q.resolve() for q in inputs} for p in (output, report)):
        raise ValueError('Saída existente ou igual a entrada; escolha outro nome')
    times = load_times(timestamps)
    caps = [cv2.VideoCapture(str(p)) for p in inputs[:2]]
    writer, reserved = None, []
    try:
        if not all(c.isOpened() for c in caps):
            raise ValueError('Vídeo não pôde ser aberto')
        sizes = [(int(c.get(3)), int(c.get(4))) for c in caps]
        fps = [c.get(5) for c in caps]
        valid_sizes = sizes[0] == sizes[1] and sizes[0] in ((704,480), (1280,1024)) if processar_layout else sizes == [(704,480), (704,480)]
        if not valid_sizes or not all(math.isfinite(f) and f > 0 for f in fps) or abs(fps[0]-fps[1]) > 1e-6:
            raise ValueError('Resolução ou FPS incompatíveis')
        width, height = sizes[0]
        output_size = (2*width, height+48)
        output_fps = fps[0]
        mapping = realtime_indices(times, output_fps) if real_time else list(range(len(times)))
        if processar_layout and real_time and len(set(mapping)) < len(times):
            # Alguns intervalos de captura podem ser menores que 1/FPS nominal.
            # Aumentar a grade preserva todos os quadros sem antecipar nenhum.
            output_fps = max(2*output_fps, math.ceil(1/min(np.diff(times))))
            mapping = realtime_indices(times, output_fps)
            if len(set(mapping)) != len(times):
                raise ValueError('Grade temporal não representa todos os quadros')
        output.parent.mkdir(parents=True, exist_ok=True)
        for p in (output, report):
            with p.open('xb'):
                pass
            reserved.append(p)
        writer = cv2.VideoWriter(str(output), cv2.VideoWriter_fourcc(*'mp4v'), output_fps, output_size)
        if not writer.isOpened():
            raise ValueError('Não foi possível criar MP4')
        repetitions = np.bincount(mapping, minlength=len(times))
        index = 0
        while True:
            pairs = [c.read() for c in caps]
            if not any(ok for ok, _ in pairs):
                break
            if not all(ok for ok, _ in pairs) or index >= len(times):
                raise ValueError('Quantidades de quadros incompatíveis')
            frames = [frame for _, frame in pairs]
            # Painel do gerador contém índice e timestamp; ambos têm de ser iguais.
            # Mesmo codec/configuração: os blocos superiores são idênticos.
            if processar_layout:
                aligned = all(processar_header_matches(frame, index, times, label)
                              for frame, label in zip(frames, ('MOG2 + centroide', 'YOLO11 + ByteTrack')))
            else:
                aligned = np.array_equal(frames[0][:48], frames[1][:48])
            if not aligned:
                raise ValueError(f'Painéis temporais divergentes no quadro {index}')
            canvas = np.zeros((height+48, 2*width, 3), np.uint8)
            canvas[48:, :width] = frames[0]
            canvas[48:, width:] = frames[1]
            for x, label in [(12, 'MOG2 + centroide'), (width+12, 'YOLO11 + ByteTrack')]:
                cv2.putText(canvas, label, (x, 31), 0, .85, (255,255,255), 2)
            for _ in range(int(repetitions[index])):
                writer.write(canvas)
            index += 1
        if index != len(times):
            raise ValueError('Quantidade de quadros diferente dos timestamps')
        writer.release()
        writer = None
        # Decodificação completa da saída para detectar truncamento ou erro de codec.
        check = cv2.VideoCapture(str(output))
        try:
            decoded = 0
            while True:
                ok, frame = check.read()
                if not ok:
                    break
                if frame.shape != (height+48, 2*width, 3):
                    raise ValueError('Resolução de saída inválida')
                decoded += 1
            if decoded != len(mapping):
                raise ValueError('MP4 incompleto')
        finally:
            check.release()
        data = dict(quadros=len(mapping), quadros_originais=index, resolucao=list(output_size), fps_reproducao=output_fps,
                    fps_entrada=fps[0], duracao_player_s=len(mapping)/output_fps, ultimo_timestamp_s=times[-1],
                    tempo_real=real_time, intervalo_captura_s=times[-1]-times[0],
                    politica_temporal='ultimo quadro disponivel em k/FPS; sem interpolacao; ultimo quadro incluido' if real_time else 'um quadro por indice original',
                    indices_originais_por_quadro_saida=mapping,
                    sincronizacao=('Mesmo indice original; cabecalhos processar conferidos por template de indice/tempo em ambos os paineis' if processar_layout else 'Mesmo indice original; paineis de indice/tempo identicos em todos os pares decodificados'),
                    paineis_temporais_verificados=index, redimensionamento=False,
                    aviso=('Avisos originais preservados; cam32 exploratoria, cam34 sem velocidade' if processar_layout else 'Velocidade exploratoria - distancia nao validada'),
                    contagem=('Contagens originais preservadas, sem novo calculo' if processar_layout else 'Nao adicionada; IDs de trajetoria nao sao contagens de veiculos'),
                    entradas_sha256={str(p):digest(p) for p in inputs}, saida_sha256=digest(output))
        report.write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
        return data
    except Exception:
        if writer is not None:
            writer.release()
            writer = None
        for p in reserved:
            p.unlink(missing_ok=True)
        raise
    finally:
        for c in caps:
            c.release()
        if writer is not None:
            writer.release()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--classico', required=True)
    parser.add_argument('--yolo', required=True)
    parser.add_argument('--tempos', required=True)
    parser.add_argument('--saida', required=True)
    parser.add_argument('--tempo-real', action='store_true', help='Repetir quadros segundo os timestamps reais')
    args = parser.parse_args()
    result = run(args.classico, args.yolo, args.tempos, args.saida, args.tempo_real)
    print(json.dumps({k:v for k,v in result.items() if k != 'indices_originais_por_quadro_saida'}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
