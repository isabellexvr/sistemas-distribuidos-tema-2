"""Gera os gráficos da apresentação a partir dos dados observados no projeto."""
import json
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt


ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent


def rows(path):
    with path.open(encoding='utf-8') as file:
        return [json.loads(line) for line in file if line.strip()]


warm = [r for r in rows(ROOT / 'results/isabelle/enriched.jsonl')
        if r.get('payload_sent', {}).get('serie') == 'warm'][-200:]
assert len(warm) == 200 and [r['payload_sent']['iteration'] for r in warm] == list(range(200))
assert all(r.get('status_code') == 200 and not r.get('error') for r in warm)
values = [r['client_latency_ms'] for r in warm]
fig, ax = plt.subplots(figsize=(8, 3.8), constrained_layout=True)
ax.plot(range(1, 201), values, color='#31578e', linewidth=1.0, alpha=0.8)
ax.axhline(99.25, color='#d07932', linestyle='--', linewidth=1.8, label='Mediana: 99,2 ms')
ax.set(xlabel='Chamada na série', ylabel='Latência do cliente (ms)')
ax.set_xlim(1, 200)
ax.grid(True, alpha=0.25)
ax.legend(loc='upper right', frameon=False)
fig.savefig(OUT / 'warm.png', dpi=180)
plt.close(fig)

groups = defaultdict(Counter)
for row in rows(ROOT / 'results/helio/enriched.jsonl'):
    payload = row.get('payload_sent', {})
    if payload.get('serie') == 'throttle' and payload.get('run_id') == '20261121T021656Z':
        groups[payload['burst_size']][row['outcome']] += 1
sizes = sorted(groups)
assert groups[12]['throttled'] == 1 and groups[15]['ok'] == 15
assert groups[500]['ok'] == 120 and groups[500]['throttled'] == 380
fig, ax = plt.subplots(figsize=(8.5, 4), constrained_layout=True)
x = list(range(len(sizes)))
accepted = [groups[size]['ok'] for size in sizes]
rejected = [groups[size]['throttled'] for size in sizes]
ax.bar(x, accepted, label='Aceitas', color='#4c88a0')
ax.bar(x, rejected, bottom=accepted, label='Rejeitadas', color='#d07932')
ax.set_xticks(x, [str(size) for size in sizes])
ax.set(xlabel='Tamanho da rajada', ylabel='Número de chamadas')
ax.grid(axis='y', alpha=0.2)
ax.set_axisbelow(True)
ax.legend(frameon=False, loc='upper left')
fig.savefig(OUT / 'throttle.png', dpi=180)
plt.close(fig)

# Série completa do Kauê: as linhas anteriores incluem tentativas de teste.
cold_series = rows(ROOT / 'results/kaue/enriched.jsonl')[-20:]
assert [r['payload_sent']['iteration'] for r in cold_series] == list(range(20))
assert all(r.get('status_code') == 200 and not r.get('error') for r in cold_series)
assert sum(r.get('init_duration_ms') is not None for r in cold_series) == 19
fig, ax = plt.subplots(figsize=(8, 3.8), constrained_layout=True)
for present, color, label in [(True, '#31578e', 'Com Init Duration (19)'),
                               (False, '#d07932', 'Sem Init Duration (1)')]:
    selected = [r for r in cold_series if (r.get('init_duration_ms') is not None) == present]
    ax.scatter([r['payload_sent']['iteration'] + 1 for r in selected],
               [r['client_latency_ms'] for r in selected], color=color, label=label, s=35)
ax.set(xlabel='Chamada na série', ylabel='Latência do cliente (ms)')
ax.set_xticks(range(1, 21, 2))
ax.grid(True, alpha=0.25)
ax.legend(frameon=False)
fig.savefig(OUT / 'cold_kaue.png', dpi=180)
plt.close(fig)

groups = defaultdict(Counter)
for row in rows(ROOT / 'results/ludson/enriched.jsonl'):
    payload = row.get('payload_sent', {})
    if payload.get('serie') == 'throttle' and payload.get('run_id') == '20261130T143038Z':
        groups[payload['burst_size']][row['outcome']] += 1
sizes = sorted(groups)
assert groups[500]['ok'] == 207 and groups[500]['throttled'] == 293
fig, ax = plt.subplots(figsize=(8.5, 4), constrained_layout=True)
x = list(range(len(sizes)))
accepted = [groups[size]['ok'] for size in sizes]
rejected = [groups[size]['throttled'] for size in sizes]
ax.bar(x, accepted, label='Aceitas', color='#4c88a0')
ax.bar(x, rejected, bottom=accepted, label='Rejeitadas', color='#d07932')
ax.set_xticks(x, [str(size) for size in sizes])
ax.set(xlabel='Tamanho da rajada', ylabel='Número de chamadas')
ax.grid(axis='y', alpha=0.2)
ax.set_axisbelow(True)
ax.legend(frameon=False, loc='upper left')
fig.savefig(OUT / 'throttle_ludson.png', dpi=180)
plt.close(fig)
