"""Gera gráficos e um relatório a partir de resultados JSONL.

Uso:
    python -m tests.analyze
    python -m tests.analyze --input isabelle=results/isabelle/enriched.jsonl \
        --input helio=results/helio/enriched.jsonl
    python -m tests.analyze --input isabelle=results/raw.jsonl

Para múltiplas pessoas, os gráficos ficam em results/figures/<nome>/.
"""
import argparse
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt


def load_results(path):
    path = Path(path)
    if not path.is_file():
        raise SystemExit(f'Arquivo não encontrado: {path}. Rode cloudwatch_fetch ou informe --input.')
    rows = []
    with path.open(encoding='utf-8') as file:
        for line_number, line in enumerate(file, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as error:
                raise SystemExit(f'JSON inválido em {path}, linha {line_number}: {error.msg}')
            if not isinstance(row, dict):
                raise SystemExit(f'Esperado objeto JSON em {path}, linha {line_number}.')
            rows.append(row)
    return rows


def success(row):
    if row.get('outcome') is not None:
        return row['outcome'] == 'ok'
    return row.get('status_code') == 200 and not row.get('error')


def valid_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def latency(row):
    value = row.get('client_latency_ms')
    return value if success(row) and valid_number(value) else None


def serie(row):
    return (row.get('payload_sent') or {}).get('serie', 'unknown')


def start_type(row):
    """Classifica a presença de Init Duration; sua ausência não prova reuso."""
    if valid_number(row.get('init_duration_ms')):
        return 'cold'
    report_found = row.get('report_found') is True or (
        'cloudwatch_error' in row and row['cloudwatch_error'] is None
    )
    return 'sem_init_registrado' if report_found and 'init_duration_ms' in row else 'desconhecido'


def latest_series_runs(rows):
    """Mantém a última execução de cada série sequencial; não altera throttle/manual."""
    starts = {}
    for index, row in enumerate(rows):
        series_name = serie(row)
        if series_name in ('warm', 'cold') and (row.get('payload_sent') or {}).get('iteration') == 0:
            starts[series_name] = index
    return [row for index, row in enumerate(rows)
            if serie(row) not in starts or index >= starts[serie(row)]]


def stats(values):
    ordered = sorted(values)
    if not ordered:
        return None
    return {
        'n': len(ordered),
        'min': ordered[0],
        'median': median(ordered),
        'p95': ordered[math.ceil(len(ordered) * 0.95) - 1],
        'p99': ordered[math.ceil(len(ordered) * 0.99) - 1],
        'max': ordered[-1],
    }


def print_stats(label, values, unit='ms'):
    result = stats(values)
    if result is None:
        print(f'  {label}: sem dados')
        return
    print(f"  {label}: n={result['n']}, mediana/p50={result['median']:.1f} {unit}, "
          f"p95={result['p95']:.1f}, p99={result['p99']:.1f}, "
          f"min={result['min']:.1f}, max={result['max']:.1f}")


def save_figure(fig, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)
    print(f'  Gráfico salvo: {path}')


def plot_warm(rows, directory):
    warm = [row for row in rows if serie(row) == 'warm']
    if not any(latency(row) is not None for row in warm):
        print('  Gráfico warm: sem chamadas bem-sucedidas.')
        return
    fig, ax = plt.subplots(figsize=(10, 4), constrained_layout=True)
    # Uma nova iteração 0 indica outra execução: não ligá-la à anterior.
    runs, current = [], []
    for row in warm:
        iteration = (row.get('payload_sent') or {}).get('iteration')
        if iteration == 0 and current:
            runs.append(current)
            current = []
        current.append(row)
    if current:
        runs.append(current)
    for index, run in enumerate(runs, 1):
        run = [row for row in run if latency(row) is not None]
        if not run:
            continue
        x = [(row.get('payload_sent') or {}).get('iteration', i) for i, row in enumerate(run)]
        ax.plot(x, [latency(row) for row in run], marker='.', alpha=0.7,
                label=f'Execução {index}' if len(runs) > 1 else 'Série warm')
    ax.set(xlabel='Iteração', ylabel='Latência do cliente (ms)', title='Série warm: latência por chamada')
    ax.grid(True, alpha=0.3)
    ax.legend()
    save_figure(fig, directory / 'warm_plateau.png')


def plot_cold_warm(rows, directory):
    # A ausência de Init Duration é um indicador limitado, não prova de reuso.
    cold = [latency(row) for row in rows if serie(row) == 'cold' and start_type(row) == 'cold'
            and latency(row) is not None]
    warm = [latency(row) for row in rows if serie(row) == 'warm' and start_type(row) == 'sem_init_registrado'
            and latency(row) is not None]
    if not cold or not warm:
        print('  Gráfico cold × warm: faltam amostras classificadas pelo REPORT nas duas séries.')
        return
    fig, ax = plt.subplots(figsize=(8, 5), constrained_layout=True)
    ax.boxplot([cold, warm])
    ax.set_xticks([1, 2], [f'Com Init (n={len(cold)})', f'Sem Init (n={len(warm)})'])
    ax.set(ylabel='Latência do cliente (ms)', title='Séries cold e warm: evidência no REPORT')
    ax.grid(True, alpha=0.3)
    save_figure(fig, directory / 'cold_vs_warm.png')


def plot_internal_metrics(rows, directory):
    metrics = [('duration_ms', 'Duração interna (ms)'),
               ('init_duration_ms', 'Inicialização (ms)'),
               ('memory_used_mb', 'Memória usada (MB)')]
    selected = [row for row in rows if serie(row) in ('warm', 'cold', 'throttle') and success(row)]
    if not any(valid_number(row.get(field)) for row in selected for field, _ in metrics):
        print('  Gráfico de métricas internas: sem dados disponíveis.')
        return
    fig, axes = plt.subplots(1, len(metrics), figsize=(12, 4), constrained_layout=True)
    for ax, (field, title) in zip(axes, metrics):
        values, labels = [], []
        for series_name in ('warm', 'cold', 'throttle'):
            samples = [row[field] for row in selected
                       if serie(row) == series_name and valid_number(row.get(field))]
            if samples:
                values.append(samples)
                labels.append(f'{series_name}\n(n={len(samples)})')
        if values:
            ax.boxplot(values)
            ax.set_xticks(range(1, len(labels) + 1), labels)
            ax.grid(True, alpha=0.3)
        else:
            ax.text(0.5, 0.5, 'Sem dados', ha='center', va='center', transform=ax.transAxes)
            ax.set_xticks([])
        ax.set_title(title)
    save_figure(fig, directory / 'metricas_internas.png')


def throttle_groups(rows):
    groups = defaultdict(Counter)
    missing = 0
    for row in rows:
        if serie(row) != 'throttle':
            continue
        payload = row.get('payload_sent') or {}
        size = payload.get('burst_size')
        if not isinstance(size, int) or isinstance(size, bool) or size <= 0:
            missing += 1
            continue
        key = (str(payload.get('run_id') or 'sem ID'), str(payload.get('round') or '?'), size)
        outcome = row.get('outcome')
        if success(row):
            groups[key]['ok'] += 1
        elif outcome == 'throttled' or row.get('status_code') == 429:
            groups[key]['throttled'] += 1
        else:
            groups[key]['outros'] += 1
    return groups, missing


def plot_throttle(rows, directory):
    groups, missing = throttle_groups(rows)
    if missing:
        print(f'  Throttle: {missing} registro(s) sem tamanho de rajada não entram no gráfico.')
    if not groups:
        print('  Gráfico throttle: sem rajadas identificadas.')
        return
    keys = sorted(groups, key=lambda key: (key[0], key[1], key[2]))
    labels = [f'{run}\nr{round_} / {size}' for run, round_, size in keys]
    fig, ax = plt.subplots(figsize=(max(9, len(keys) * 0.8), 5), constrained_layout=True)
    bottom = [0] * len(keys)
    for outcome, label, color in [('ok', 'Aceitas', '#4c9f70'),
                                  ('throttled', 'Throttle', '#d26363'),
                                  ('outros', 'Outros erros', '#a8a8a8')]:
        counts = [groups[key][outcome] for key in keys]
        ax.bar(range(len(keys)), counts, bottom=bottom, label=label, color=color)
        bottom = [a + b for a, b in zip(bottom, counts)]
    ax.set_xticks(range(len(keys)), labels, rotation=45, ha='right')
    ax.set(xlabel='Execução / rodada / tamanho da rajada', ylabel='Chamadas',
           title='Throttle: resultados por rajada')
    ax.legend()
    save_figure(fig, directory / 'throttle.png')


def report(name, rows):
    print(f'\n=== {name} ===')
    print(f'Registros: {len(rows)} | séries: {dict(Counter(serie(row) for row in rows))}')
    for series_name in ('warm', 'cold', 'throttle'):
        selected = [row for row in rows if serie(row) == series_name]
        if not selected:
            continue
        print(f'\n{series_name.upper()}: {len(selected)} chamadas, '
              f'{sum(success(row) for row in selected)} bem-sucedidas')
        print_stats('Latência do cliente', [latency(row) for row in selected if latency(row) is not None])
        classified = Counter(start_type(row) for row in selected if success(row))
        print(f'  Classificação pelo REPORT: {dict(classified)}')
        for label, field, unit in [('Duração interna', 'duration_ms', 'ms'),
                                   ('Inicialização', 'init_duration_ms', 'ms'),
                                   ('Duração faturada', 'billed_duration_ms', 'ms'),
                                   ('Memória usada', 'memory_used_mb', 'MB')]:
            values = [row[field] for row in selected if success(row) and valid_number(row.get(field))]
            print_stats(label, values, unit)
    groups, missing = throttle_groups(rows)
    if groups:
        print('\nThrottle por execução / rodada / rajada:')
        for (run, round_, size), counts in sorted(groups.items()):
            print(f"  {run} / {round_} / {size}: aceitas={counts['ok']}, "
                  f"throttles={counts['throttled']}, outros={counts['outros']}")
    if any(serie(row) == 'throttle' for row in rows) and missing:
        print(f'  {missing} registro(s) sem tamanho de rajada.')
    print('\nPercentis p95/p99: método do posto mais próximo; mediana/p50: mediana convencional.')
    print('Sem Init Duration registrado não comprova reuso: pode haver inicialização antecipada.')


def parse_input(value):
    if '=' not in value:
        raise argparse.ArgumentTypeError('Use --input nome=caminho.jsonl')
    name, path = value.split('=', 1)
    if not re.fullmatch(r'[A-Za-z0-9_-]+', name) or not path:
        raise argparse.ArgumentTypeError('Use um nome simples (letras, números, - ou _) e um caminho.')
    return name, Path(path)


def main(argv=None):
    parser = argparse.ArgumentParser(description='Relatório e gráficos dos experimentos Lambda.')
    parser.add_argument('--input', action='append', type=parse_input, metavar='NOME=ARQUIVO',
                        help='Arquivo JSONL de um integrante; pode ser repetido. Padrão: results/enriched.jsonl')
    parser.add_argument('--output-dir', type=Path, default=Path('results/figures'),
                        help='Diretório dos gráficos (padrão: results/figures).')
    parser.add_argument('--latest-series-runs', action='store_true',
                        help='Seleciona a última execução das séries warm e cold (identificada por iteração 0).')
    args = parser.parse_args(argv)
    inputs = args.input or [('resultado', Path('results/enriched.jsonl'))]
    names = [name for name, _ in inputs]
    if len(set(names)) != len(names):
        parser.error('Cada --input deve ter um nome diferente.')
    # Valida todas as entradas antes de escrever gráficos.
    sources = [(name, load_results(path)) for name, path in inputs]
    for name, rows in sources:
        if args.latest_series_runs:
            original_count = len(rows)
            rows = latest_series_runs(rows)
            print(f'\n{name}: última execução warm/cold selecionada ({len(rows)}/{original_count} registros).')
        directory = args.output_dir / name if args.input else args.output_dir
        report(name, rows)
        plot_warm(rows, directory)
        plot_cold_warm(rows, directory)
        plot_throttle(rows, directory)
        plot_internal_metrics(rows, directory)
    if len(inputs) > 1:
        print('\nCada integrante foi analisado separadamente; diferenças de conta e condições '
              'devem ser consideradas antes de comparar os resultados.')


if __name__ == '__main__':
    main()
