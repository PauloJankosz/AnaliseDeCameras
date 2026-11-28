"""Avalia resultados existentes por gravação e consolida contagens micro."""
import csv
import hashlib
import importlib.metadata
import json
import math
import platform
import re
import subprocess
from pathlib import Path

from .evaluate import CLASSES, assess, evaluate_files, load_automatic, load_manual, ratio
from .timestamps import load_times


def file_info(path):
    path = Path(path)
    digest = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            digest.update(chunk)
    return {'caminho': str(path), 'sha256': digest.hexdigest()}


def runtime_info():
    versions = {}
    for name in ('numpy', 'opencv-python', 'ultralytics', 'Pillow'):
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = None
    root = Path(__file__).resolve().parent.parent
    def git(*args):
        try:
            return subprocess.run(['git', '-C', str(root), *args], check=True,
                                  capture_output=True, text=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            return None
    code = {}
    for name in ('main.py', 'rodovia/batch_evaluate.py', 'rodovia/evaluate.py', 'rodovia/timestamps.py'):
        code[name] = file_info(root / name)['sha256']
    return {'python': platform.python_version(), 'pacotes': versions, 'git_commit': git('rev-parse', 'HEAD'),
            'git_status_porcelain': git('status', '--porcelain'), 'sha256_codigo_avaliacao': code}


def consolidate(records):
    """Agrega por método somando TP/FP/FN e células, sem média de F1."""
    aggregates = {}
    for recording in records:
        for name, method in recording['metodos'].items():
            agg = aggregates.setdefault(name, {'gravacoes': [], 'eventos': {'tp': 0, 'fp': 0, 'fn': 0},
                'matriz': {a: {b: 0 for b in CLASSES} for a in CLASSES},
                'referencia_indeterminada': 0, 'predicao_indeterminada_com_referencia': 0,
                'predicoes_conhecidas': 0, 'velocidades_disponiveis': 0})
            agg['gravacoes'].append(recording['id_gravacao'])
            metrics, details = method['metricas'], method['detalhes']
            for key in ('tp', 'fp', 'fn'):
                agg['eventos'][key] += metrics['eventos'][key]
            classes = metrics['classes']
            for ref in CLASSES:
                for pred in CLASSES:
                    agg['matriz'][ref][pred] += classes['matriz_referencia_por_predicao'][ref][pred]
            for key in ('referencia_indeterminada', 'predicao_indeterminada_com_referencia'):
                agg[key] += classes[key]
            agg['predicoes_conhecidas'] += sum(r.get('classe_automatica') in CLASSES for r in details if r['situacao'] == 'pareado')
            agg['velocidades_disponiveis'] += metrics['velocidade']['pares_com_estimativa']
    for agg in aggregates.values():
        e = agg['eventos']; tp, fp, fn = e['tp'], e['fp'], e['fn']
        e.update(precisao=ratio(tp, tp+fp), recall=ratio(tp, tp+fn), f1=ratio(2*tp, 2*tp+fp+fn))
        per_class = {}
        for cls in CLASSES:
            correct = agg['matriz'][cls][cls]
            predicted = sum(agg['matriz'][r][cls] for r in CLASSES)
            reference = sum(agg['matriz'][cls].values())
            per_class[cls] = {'tp': correct, 'fp': predicted-correct, 'fn': reference-correct,
                'precisao': ratio(correct, predicted), 'recall': ratio(correct, reference),
                'f1': ratio(2*correct, predicted+reference)}
        agg['por_classe'] = per_class
        agg['pares_com_ambas_classes_conhecidas'] = sum(sum(row.values()) for row in agg['matriz'].values())
        agg['cobertura_classificacao_nos_pares'] = ratio(agg['predicoes_conhecidas'], tp)
        agg['cobertura_velocidade_nos_pares'] = ratio(agg['velocidades_disponiveis'], tp)
    return aggregates


def run_batch(manifest_path, output_dir):
    manifest_path = Path(manifest_path).resolve()
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    tolerance = manifest.get('tolerancia_s')
    if not isinstance(tolerance, (int, float)) or isinstance(tolerance, bool) or not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError('tolerancia_s deve ser finita e não negativa')
    recordings = manifest.get('gravacoes')
    if not isinstance(recordings, list) or not recordings:
        raise ValueError('O manifesto deve conter gravações')
    resolve = lambda p: (manifest_path.parent / p).resolve()
    seen, prepared = set(), []
    for item in recordings:
        ident = item.get('id_gravacao', '')
        if not isinstance(ident, str) or not re.fullmatch(r'[A-Za-z0-9_-]+', ident) or ident in seen:
            raise ValueError(f'ID de gravação inválido ou duplicado: {ident}')
        seen.add(ident)
        if not isinstance(item.get('id_camera'), str) or not item['id_camera'].strip():
            raise ValueError(f'{ident}: id_camera obrigatório')
        if not isinstance(item.get('parametros'), dict):
            raise ValueError(f'{ident}: parametros deve ser um objeto explícito')
        artifacts = item.get('artefatos', {})
        if not isinstance(artifacts, dict) or any(not isinstance(k, str) or not isinstance(v, str) for k, v in artifacts.items()):
            raise ValueError(f'{ident}: artefatos deve mapear nomes para arquivos')
        methods = item.get('metodos')
        if not isinstance(methods, dict) or not methods or any(not isinstance(k, str) or not k.strip() or not isinstance(v, str) for k, v in methods.items()):
            raise ValueError(f'{ident}: metodos deve mapear nomes para CSVs')
        paths = {key: resolve(item[key]) for key in ('video', 'tempos', 'manual', 'roi', 'linha')}
        paths['calibracao'] = resolve(item['calibracao']) if item.get('calibracao') else None
        methods = {name: resolve(path) for name, path in methods.items()}
        # Pré-validação completa antes de criar diretório ou relatórios.
        meta = {k: file_info(v) if v is not None else None for k, v in paths.items()}
        meta['artefatos'] = {name: file_info(resolve(path)) for name, path in artifacts.items()}
        times = load_times(paths['tempos'])
        manual = load_manual(paths['manual'], times)
        if not manual:
            raise ValueError(f'{ident}: ground truth manual vazio')
        method_data = {}
        for name, path in methods.items():
            auto = load_automatic(path, times)
            if paths['calibracao'] is None and any(row['speed'] is not None for row in auto):
                raise ValueError(f'{ident}: CSV contém velocidades mas nenhuma calibração foi declarada')
            metrics, details = assess(manual, auto, tolerance)
            method_data[name] = {'metricas': metrics, 'detalhes': details, 'entrada': file_info(path)}
        prepared.append({'id_gravacao': ident, 'id_camera': item['id_camera'], 'parametros': item['parametros'],
                         'configuracoes_e_entradas': meta, 'metodos': method_data,
                         '_paths': paths, '_methods': methods})
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=False)
    for item in prepared:
        evaluate_files(item['_paths']['manual'], item['_paths']['tempos'], item['_methods'],
                       tolerance, out / item['id_gravacao'])
    aggregate = consolidate(prepared)
    report = {'manifesto': file_info(manifest_path), 'ambiente_avaliacao': runtime_info(),
              'criterios': {'tolerancia_s': tolerance, 'agregacao': 'micro: somas de TP/FP/FN e matriz de confusão',
                           'classes': 'somente pares com referência e predição determinadas; indeterminados separados',
                           'velocidade': 'disponibilidade entre pares, não medida de precisão',
                           'parametros_origem': 'declarados no manifesto; não verificados contra execução anterior'},
              'gravacoes': [{k: v for k, v in item.items() if k not in ('_paths', '_methods')} for item in prepared],
              'agregado': aggregate}
    with (out/'agregado.json').open('x', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2, allow_nan=False)
    with (out/'agregado.csv').open('x', newline='', encoding='utf-8') as f:
        w = csv.writer(f); w.writerow(['metodo', 'grupo', 'classe', 'metrica', 'valor'])
        for name, agg in aggregate.items():
            for k, v in agg['eventos'].items(): w.writerow([name, 'eventos', '', k, v])
            for cls, values in agg['por_classe'].items():
                for k, v in values.items(): w.writerow([name, 'classe', cls, k, v])
            for cls, values in agg['matriz'].items():
                for pred, v in values.items(): w.writerow([name, 'matriz_confusao', cls, pred, v])
            for k in ('referencia_indeterminada', 'predicao_indeterminada_com_referencia', 'pares_com_ambas_classes_conhecidas', 'predicoes_conhecidas', 'cobertura_classificacao_nos_pares', 'velocidades_disponiveis', 'cobertura_velocidade_nos_pares'):
                w.writerow([name, 'cobertura', '', k, agg[k]])
    return out
