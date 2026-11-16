"""Compara políticas de pares sobre os CSVs existentes, sem extrapolação."""
import argparse
import csv
import json
import statistics
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from rodovia.speed import load_times, run

ROOT = Path(__file__).resolve().parent.parent
TIMES = ROOT/'data/clips/cam32_20261115_084329_tempos.csv'
CALIBRATION = ROOT/'config/calibracao/cam32_experimental.json'
METHODS = {
    'classico': (ROOT/'results/cam32_classico_heuristico_tracks.csv', ROOT/'results/cam32_contagem_votacao_temporal_eventos.csv'),
    'yolo': (ROOT/'results/cam32_yolo11_tracks.csv', ROOT/'results/cam32_contagem_yolo_eventos.csv'),
}


def stats(values):
    return {'n': len(values), 'min': min(values) if values else None,
            'mediana': statistics.median(values) if values else None,
            'max': max(values) if values else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--saida', required=True, help='diretório novo para o estudo')
    args = parser.parse_args()
    out = Path(args.saida)
    out.mkdir(parents=True, exist_ok=False)
    times = load_times(TIMES)
    summary, first_rows = [], []
    for method, (tracks, events) in METHODS.items():
        grouped = defaultdict(list)
        with tracks.open(newline='', encoding='utf-8') as f:
            for row in csv.DictReader(f):
                grouped[row['track_id']].append(int(row['frame']))
        with tempfile.TemporaryDirectory() as tmp:
            audit = Path(tmp)/'prefixos.csv'
            with audit.open('w', newline='', encoding='utf-8') as f:
                w = csv.writer(f); w.writerow(['track_id', 'frame'])
                for ident, frames in grouped.items():
                    for frame in sorted(frames): w.writerow([ident, frame])
            for minimum in (1, 2, 3, 5):
                prefix = out/f'{method}_min{minimum}'
                track_out, event_out, _ = run(tracks, TIMES, CALIBRATION, prefix,
                                              events_path=events, min_pairs=minimum)
                _, audit_out, _ = run(tracks, TIMES, CALIBRATION, Path(tmp)/f'audit_{minimum}',
                                      events_path=audit, min_pairs=minimum)
                with track_out.open(newline='') as f: track_rows = list(csv.DictReader(f))
                with event_out.open(newline='') as f: event_rows = list(csv.DictReader(f))
                first = {}
                with audit_out.open(newline='') as f:
                    for r in csv.DictReader(f):
                        if r['velocidade_status'] == 'experimental' and r['track_id'] not in first:
                            first[r['track_id']] = r
                for ident, frames in grouped.items():
                    r = first.get(ident)
                    first_rows.append({'metodo': method, 'min_pares': minimum, 'track_id': ident,
                        'frame_inicial': min(frames), 'tempo_inicial_s': times[min(frames)],
                        'frame_primeira_estimativa': r['frame'] if r else '',
                        'tempo_primeira_estimativa_s': times[int(r['frame'])] if r else '',
                        'atraso_s': times[int(r['frame'])] - times[min(frames)] if r else '',
                        'pares_primeira_estimativa': r['velocidade_pares'] if r else '',
                        'velocidade_primeira_kmh': r['velocidade_velocidade_kmh'] if r else '',
                        'qualidade_primeira': r['velocidade_qualidade_estimativa'] if r else ''})
                track_ok = [r for r in track_rows if r['status'] == 'experimental']
                event_ok = [r for r in event_rows if r['velocidade_status'] == 'experimental']
                summary.append({'metodo': method, 'min_pares': minimum,
                    'trajetorias_total': len(track_rows), 'trajetorias_com_velocidade': len(track_ok),
                    'eventos_total': len(event_rows), 'eventos_com_velocidade': len(event_ok),
                    'atraso_primeira_s': stats([times[int(r['frame'])]-times[min(grouped[i])] for i,r in first.items()]),
                    'pares_primeira': dict(Counter(int(r['velocidade_pares']) for r in first.values())),
                    'pares_eventos': dict(Counter(int(r['velocidade_pares']) for r in event_ok)),
                    'velocidade_trajetorias_kmh': stats([float(r['velocidade_kmh']) for r in track_ok]),
                    'velocidade_eventos_kmh': stats([float(r['velocidade_velocidade_kmh']) for r in event_ok]),
                    'motivos_trajetorias': dict(Counter(r['motivo'] for r in track_rows if r['status'] != 'experimental')),
                    'motivos_eventos': dict(Counter(r['velocidade_motivo'] for r in event_rows if r['velocidade_status'] != 'experimental'))})
    with (out/'primeiras_estimativas.csv').open('x', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(first_rows[0])); w.writeheader(); w.writerows(first_rows)
    with (out/'resumo.json').open('x', encoding='utf-8') as f:
        json.dump({'criterios': {'min_pontos': 5, 'min_janela_s': .5, 'max_lacuna_s': .5,
                                 'extrapolacao': False, 'pareamento_primeira': 'prefixos causais por ID'},
                   'resultados': summary}, f, ensure_ascii=False, indent=2, allow_nan=False)
    with (out/'resumo.csv').open('x', newline='', encoding='utf-8') as f:
        fields = ['metodo','min_pares','trajetorias_total','trajetorias_com_velocidade','eventos_total','eventos_com_velocidade',
                  'atraso_primeira_s','pares_primeira','pares_eventos','velocidade_trajetorias_kmh',
                  'velocidade_eventos_kmh','motivos_trajetorias','motivos_eventos']
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader()
        for row in summary:
            w.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, dict) else v for k,v in row.items()})
    print(out)


if __name__ == '__main__':
    main()
