import bisect
import collections
import csv
import sys
from pathlib import Path

trial = Path(sys.argv[1])
start = float((trial / 'inicio.txt').read_text())
with (trial / 'presentaciones.csv').open() as f:
    times = [int(r['ticks']) / int(r['frequency']) for r in csv.DictReader(f) if r.get('frequency')]
with (trial / 'muestras-proceso.csv').open() as f:
    samples = [r for r in csv.DictReader(f) if r.get('game_end_bytes')]
sample_times = [float(r['qpc_s']) for r in samples]
engine = (trial / 'motor.log').read_bytes()
game = (trial / 'juego.log').read_bytes()
counts = collections.Counter()
rows = []
for a, b in zip(times, times[1:]):
    if a < start or b > start + 192 or b - a < .2:
        continue
    i = bisect.bisect_right(sample_times, a) - 1
    j = bisect.bisect_left(sample_times, b)
    if i < 0 or j >= len(samples):
        continue
    before, after = samples[i], samples[j]
    tags = set()
    for stream, column in [(engine, 'engine_end_bytes'), (game, 'game_end_bytes')]:
        chunk = stream[int(before[column]):int(after[column])].decode(errors='replace')
        for line in chunk.splitlines():
            tags.add(line.split(']')[0] + ']' if line.startswith('[') else line.split(':')[0][:32])
    counts.update(tags)
    duration = float(after['qpc_s']) - float(before['qpc_s'])
    cpu = (float(after['cpu_s']) - float(before['cpu_s'])) / duration
    faults = int(after['faults']) - int(before['faults'])
    rows.append((round((b-a)*1000), round(a-start,1), round(cpu,1), faults, ' '.join(sorted(tags))))
print(len(rows), 'intervalos > 200 ms con muestras completas.', counts.most_common(10))
for row in sorted(rows, reverse=True)[:8]:
    print(row)
