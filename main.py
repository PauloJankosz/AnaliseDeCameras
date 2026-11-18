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



def cmd_classico(args):
    from rodovia.classic_stage4 import run
    info = run(
        args.fonte, output=args.saida, roi_path=args.roi,
        choose_roi=args.selecionar_roi, min_area=args.min_area,
        max_distance=args.max_distancia, warmup=args.aquecimento,
        max_missing=args.max_ausencia, max_frames=args.max_quadros,
        show=args.mostrar, show_mask=args.mostrar_mascara, num_rois=args.quantidade_rois)
    print(f"Processados {info['frames_processados']} quadros; "
          f"{info['deteccoes_registradas']} detecções registradas; "
          f"{info['ids_criados']} IDs criados (não é contagem de veículos).")
    print(f"Vídeo: {info['video_saida']}")
    print(f"CSV: {info['csv_trilhas']}")
    print(f"Resumo: {info['resumo']}")



def cmd_yolo(args):
    from rodovia.yolo_stage6 import run
    info = run(
        args.fonte, output=args.saida, roi_path=args.roi,
        ignore_roi=args.ignorar_roi, model_path=args.modelo,
        conf=args.conf, imgsz=args.imgsz, device=args.dispositivo,
        max_frames=args.max_quadros, show=args.mostrar,
    )
    print(f"Processados {info['frames_processados']} quadros; "
          f"{info['deteccoes_registradas']} observacoes; "
          f"{info['ids_distintos_observados']} IDs distintos (nao e contagem).")
    print(f"FPS processamento: {info['fps_processamento']}; "
          f"FPS inferencia: {info['fps_inferencia']}")
    print(f"Video: {info['video_saida']}")
    print(f"CSV: {info['csv_trilhas']}")
    print(f"Resumo: {info['resumo']}")


def cmd_linha(args):
    from rodovia.counting import choose_line
    if choose_line(args.video, args.saida):
        print(f'Linha salva em {args.saida}')


def cmd_contar(args):
    from rodovia.counting import run
    total, events = run(args.video, args.trilhas, args.linha, args.saida, args.sentido, args.histerese,
                        args.min_observacoes_classe, args.concordancia_classe)
    print(f'Total: {total}; eventos: {events}; vídeo: {args.saida}')


def cmd_velocidade(args):
    from rodovia.speed import run
    paths = run(args.trilhas, args.tempos, args.calibracao, args.saida,
                args.eventos, args.video, args.permitir_extrapolacao, args.min_pares)
    for path in paths:
        if path:
            print(path)


def cmd_anotar_manual(args):
    from rodovia.manual_annotation import annotate
    path = annotate(args.video, args.tempos, args.linha, args.saida)
    if path:
        print(f'Anotações salvas em {path}')


def cmd_revisar_classes(args):
    from rodovia.manual_annotation import review_classes
    path = review_classes(args.video, args.manual, args.linha, args.saida)
    if path:
        print(f'Anotações revisadas salvas em {path}')


def cmd_avaliar_eventos(args):
    from rodovia.evaluate import evaluate_files
    methods = {}
    for name, path in args.metodo:
        if name in methods:
            raise ValueError(f'Método duplicado: {name}')
        methods[name] = path
    for path in evaluate_files(args.manual, args.tempos, methods, args.tolerancia, args.saida):
        print(path)


def cmd_avaliar_lote(args):
    from rodovia.batch_evaluate import run_batch
    print(f'Relatórios em {run_batch(args.manifesto, args.saida)}')


def cmd_avaliar_consolidado(args):
    from rodovia.consolidated_evaluation import evaluate_consolidated
    methods = {}
    for name, path in args.metodo:
        methods.setdefault(name, []).append(path)
    for path in evaluate_consolidated(args.manual, args.tempos, methods, args.tolerancia, args.saida,
                                      corrections_path=args.correcoes):
        print(path)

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

    cls = sub.add_parser('classico', help='etapa 4: MOG2 + rastreamento por centroide')
    cls.add_argument('fonte', help='caminho para um MP4 gravado')
    cls.add_argument('--saida', help='caminho do MP4 de saída (padrão: results/)')
    cls.add_argument('--roi', help='JSON com polígono de região de interesse')
    cls.add_argument('--selecionar-roi', action='store_true', help='clicar polígono da pista e salvar JSON')
    cls.add_argument('--quantidade-rois', type=int, default=1, help='número de regiões independentes a selecionar (padrão: 1)')
    cls.add_argument('--min-area', type=float, default=150, help='área mínima do contorno em px²')
    cls.add_argument('--max-distancia', type=float, default=65, help='distância máxima de associação em pixels')
    cls.add_argument('--aquecimento', type=int, default=30, help='quadros iniciais de adaptação do MOG2')
    cls.add_argument('--max-ausencia', type=int, default=10, help='quadros sem observação antes de apagar a trilha')
    cls.add_argument('--max-quadros', type=int, help='limitar processamento para testes')
    cls.add_argument('--mostrar', action='store_true', help='exibir vídeo durante processamento (q encerra)')
    cls.add_argument('--mostrar-mascara', action='store_true', help='também exibir máscara MOG2')
    cls.set_defaults(func=cmd_classico)

    y = sub.add_parser('yolo', help='etapa 6: YOLO11 + ByteTrack')
    y.add_argument('fonte', help='MP4 gravado')
    y.add_argument('--saida', help='caminho do MP4 gerado (padrao: results/)')
    y.add_argument('--roi', help='JSON de ROI (padrao: config/mascaras/cam<id>.json)')
    y.add_argument('--ignorar-roi', action='store_true', help='processar imagem inteira, incluindo sentido contrario')
    y.add_argument('--modelo', default='yolo11n.pt', help='pesos YOLO11: yolo11n.pt ou yolo11s.pt')
    y.add_argument('--conf', type=float, default=0.15, help='limiar de confianca entre 0 e 1')
    y.add_argument('--imgsz', type=int, default=640, help='tamanho de entrada do modelo')
    y.add_argument('--dispositivo', help='cpu, 0 (CUDA), etc.; padrao automatico')
    y.add_argument('--max-quadros', type=int, help='limite para smoke test')
    y.add_argument('--mostrar', action='store_true', help='mostrar janela durante processamento')
    y.set_defaults(func=cmd_yolo)

    line = sub.add_parser('linha-contagem', help='seleciona uma linha de contagem no vídeo')
    line.add_argument('video')
    line.add_argument('--saida', required=True, help='JSON da linha')
    line.set_defaults(func=cmd_linha)

    count = sub.add_parser('contar', help='conta cruzamentos usando CSV de trajetórias existente')
    count.add_argument('video', help='vídeo original correspondente às trilhas')
    count.add_argument('trilhas', help='CSV _tracks.csv')
    count.add_argument('--linha', required=True)
    count.add_argument('--saida', required=True, help='vídeo MP4 anotado')
    count.add_argument('--sentido', required=True, choices=['negativo-positivo', 'positivo-negativo'])
    count.add_argument('--histerese', type=float, default=5, help='distância mínima da linha em pixels')
    count.add_argument('--min-observacoes-classe', type=int, default=3, help='mínimo de votos válidos por ID (padrão: 3)')
    count.add_argument('--concordancia-classe', type=float, default=0.7, help='proporção mínima de votos para a classe vencedora (padrão: 0.7)')
    count.set_defaults(func=cmd_contar)
    speed = sub.add_parser('velocidade', help='estimativa experimental de velocidade a partir de trilhas')
    speed.add_argument('trilhas', help='CSV de trajetórias')
    speed.add_argument('--tempos', required=True, help='CSV de timestamps reais da captura')
    speed.add_argument('--calibracao', required=True, help='JSON de homografia métrica experimental')
    speed.add_argument('--saida', required=True, help='prefixo dos arquivos de saída novos')
    speed.add_argument('--eventos', help='CSV de eventos de contagem para associação causal')
    speed.add_argument('--video', help='vídeo original para visualizar estimativas causais')
    speed.add_argument('--permitir-extrapolacao', action='store_true', help='inclui projeções fora do polígono de ajuste, sinalizadas como experimentais')
    speed.add_argument('--min-pares', type=int, default=1, help='pares temporais mínimos (padrão histórico: 1)')
    speed.set_defaults(func=cmd_velocidade)
    manual = sub.add_parser('anotar-manual', help='anota cruzamentos manualmente no vídeo original')
    manual.add_argument('video')
    manual.add_argument('--tempos', required=True)
    manual.add_argument('--linha', required=True)
    manual.add_argument('--saida', required=True)
    manual.set_defaults(func=cmd_anotar_manual)

    review = sub.add_parser('revisar-classes', help='revisa classes de anotações manuais existentes')
    review.add_argument('video', help='vídeo original')
    review.add_argument('--manual', required=True, help='CSV manual original')
    review.add_argument('--linha', required=True, help='JSON da linha de contagem')
    review.add_argument('--saida', required=True, help='novo CSV, sem sobrescrever o original')
    review.set_defaults(func=cmd_revisar_classes)

    evaluation = sub.add_parser('avaliar-eventos', help='compara eventos com anotações manuais')
    evaluation.add_argument('--manual', required=True)
    evaluation.add_argument('--tempos', required=True)
    evaluation.add_argument('--metodo', nargs=2, action='append', required=True, metavar=('NOME', 'CSV'))
    evaluation.add_argument('--tolerancia', type=float, required=True, help='tolerância temporal em segundos')
    evaluation.add_argument('--saida', required=True, help='prefixo dos relatórios novos')
    evaluation.set_defaults(func=cmd_avaliar_eventos)
    consolidated = sub.add_parser('avaliar-eventos-consolidados', help='avalia séries de ambos os sentidos por detector')
    consolidated.add_argument('--manual', required=True)
    consolidated.add_argument('--tempos', required=True)
    consolidated.add_argument('--metodo', nargs=2, action='append', required=True, metavar=('NOME', 'CSV'),
                              help='repita o mesmo nome para reunir séries de um detector')
    consolidated.add_argument('--tolerancia', type=float, required=True)
    consolidated.add_argument('--correcoes', help='JSON de permutações de associações confirmadas visualmente')
    consolidated.add_argument('--saida', required=True, help='prefixo novo dos relatórios')
    consolidated.set_defaults(func=cmd_avaliar_consolidado)
    batch = sub.add_parser('avaliar-lote', help='avalia resultados existentes de múltiplas gravações')
    batch.add_argument('manifesto', help='JSON do lote; caminhos relativos ao próprio manifesto')
    batch.add_argument('--saida', required=True, help='diretório novo para relatórios')
    batch.set_defaults(func=cmd_avaliar_lote)
    return parser


def main():
    args = build_parser().parse_args()
    args.func(args)


if __name__ == '__main__':
    main()
