import csv
import sys
from bisect import bisect_left, bisect_right
from pathlib import Path

trial = Path(sys.argv[1])
with (trial / 'disco.csv').open() as stream:
    samples = [tuple(map(float, row)) for row in list(csv.reader(stream))[1:] if len(row) == 6]
ticks = [sample[0] for sample in samples]
with (trial / 'presentaciones.csv').open() as stream:
    frames = [int(row['ticks']) / int(row['frequency']) for row in csv.DictReader(stream) if row.get('frequency')]
for window in ('ventana', 'ataque-ventana', 'seguimiento-ventana'):
    file = trial / (window + '.txt')
    if not file.exists():
        continue
    first, last, *_ = map(float, file.read_text().split())
    inside = [tick for tick in frames if first <= tick < last]
    intervals = sorted(((b-a, a, b) for a, b in zip(inside, inside[1:])), reverse=True)
    print(window, 'segundos | lectura proceso MiB/ops | lectura HDD MiB/ops | escritura HDD MiB')
    for gap, a, b in intervals[:4]:
        before, after = bisect_right(ticks, a)-1, bisect_left(ticks, b)
        if before < 0 or after >= len(samples):
            continue
        delta = [n-o for o,n in zip(samples[before], samples[after])]
        print(f'{gap:.3f} | {delta[1]/2**20:.2f}/{delta[2]:.0f} | {delta[3]/2**20:.2f}/{delta[4]:.0f} | {delta[5]/2**20:.2f}')
