"""Comparação dos vídeos anotados de processar, sem executar inferência."""
import argparse
import json
from pathlib import Path

from .compare_two_line import digest, run as compose
from .timestamps import load_times


def run(output, results=None, left=None, right=None, timestamps=None, real_time=False):
    if results is not None:
        if left is not None or right is not None or timestamps is not None:
            raise ValueError('Use --resultados ou caminhos explícitos, não ambos')
        manifest = json.loads((Path(results)/'resumo.json').read_text(encoding='utf-8'))
        if manifest.get('status') != 'CONCLUIDO' or manifest.get('camera') not in (32,34):
            raise ValueError('Resumo deve ser execução concluída da câmera 32 ou 34')
        methods = manifest.get('resultados', {})
        if not all(m in methods for m in ('classico','yolo')):
            raise ValueError('A execução deve conter ambos os métodos')
        left, right = (methods[m]['video'] for m in ('classico','yolo'))
        timestamps = manifest['timestamp_origem']
        if not Path(timestamps).is_file():
            raise ValueError('Execução sem CSV de timestamps reais disponível')
        if len(load_times(timestamps)) != manifest['quadros']:
            raise ValueError('Resumo e timestamps têm quantidades diferentes')
        expected = manifest.get('entradas_sha256', {}).get(timestamps)
        if expected is not None and digest(timestamps) != expected:
            raise ValueError('Timestamps alterados em relação à execução')
    elif left is None or right is None or timestamps is None:
        raise ValueError('Informe --resultados ou --classico, --yolo e --tempos')
    return compose(left, right, timestamps, output, real_time, processar_layout=True)


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--resultados', type=Path, help='Diretório com resumo.json do processar')
    p.add_argument('--classico', type=Path, help='Vídeo anotado MOG2 do processar')
    p.add_argument('--yolo', type=Path, help='Vídeo anotado YOLO do processar')
    p.add_argument('--tempos', type=Path, help='CSV original de timestamps reais')
    p.add_argument('--saida', required=True, type=Path)
    p.add_argument('--tempo-real', action='store_true', help='Reter último quadro disponível nas lacunas')
    return p


def main():
    p = parser()
    args = p.parse_args()
    try:
        result = run(args.saida, args.resultados, args.classico, args.yolo, args.tempos, args.tempo_real)
    except (ValueError, OSError, KeyError) as exc:
        p.exit(1, f'Erro: {exc}\n')
    print(json.dumps({k:v for k,v in result.items() if k != 'indices_originais_por_quadro_saida'}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
