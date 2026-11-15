import argparse

from rodovia.source import ACTIVE, load_cameras


def cmd_cameras(args):
    cameras = load_cameras(refresh=args.atualizar)
    if not args.todas:
        cameras = [c for c in cameras if c.get('status') == ACTIVE]
    for c in cameras:
        status = 'ativa' if c.get('status') == ACTIVE else 'manutenção'
        print(f"{c['id']:>4}  {c['rodovia']:<7} {c['km']:<12} {c['local']:<28} "
              f"sentido {c['sentido']:<24} {status}")
    print(f'{len(cameras)} câmeras')


def cmd_gravar(args):
    from rodovia.recorder import record
    info = record(args.fonte, args.saida, args.segundos, args.mostrar)
    print(f"Gravado {info['video']}: {info['quadros']} quadros em {info['duracao_s']} s")
    print(f"Taxa nominal {info['fps_nominal']} fps, efetiva {info['fps_efetivo']} fps, "
          f"{info['quadros_perdidos']} quadros perdidos")


def cmd_calibrar(args):
    from rodovia.calibration import calibrate
    path = calibrate(args.fonte, args.largura, args.comprimento, args.nome)
    if path:
        print(f'Calibração salva em {path}')


def build_parser():
    parser = argparse.ArgumentParser(description='Análise de veículos nas câmeras do DER-SP')
    sub = parser.add_subparsers(dest='comando', required=True)

    cam = sub.add_parser('cameras', help='lista as câmeras do DER-SP')
    cam.add_argument('--atualizar', action='store_true', help='consulta o servidor em vez da lista salva')
    cam.add_argument('--todas', action='store_true', help='inclui câmeras em manutenção')
    cam.set_defaults(func=cmd_cameras)

    rec = sub.add_parser('gravar', help='grava um trecho de vídeo em data/clips/')
    rec.add_argument('fonte', help='id da câmera, URL do stream ou arquivo de vídeo')
    rec.add_argument('--segundos', type=float, default=180)
    rec.add_argument('--saida', help='caminho do arquivo .mp4')
    rec.add_argument('--mostrar', action='store_true', help='exibe o vídeo durante a gravação')
    rec.set_defaults(func=cmd_gravar)

    cal = sub.add_parser('calibrar', help='marca pontos da pista e calcula a homografia para metros')
    cal.add_argument('fonte', help='vídeo gravado ou id da câmera')
    cal.add_argument('--largura', type=float, required=True, help='largura do retângulo marcado, em metros')
    cal.add_argument('--comprimento', type=float, required=True, help='comprimento do retângulo, em metros')
    cal.add_argument('--nome', help='nome do arquivo de calibração (padrão: cam<id>)')
    cal.set_defaults(func=cmd_calibrar)

    return parser


def main():
    args = build_parser().parse_args()
    args.func(args)


if __name__ == '__main__':
    main()
