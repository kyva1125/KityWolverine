"""Empareja las pausas presentadas con el contador de fotogramas largos de Frank."""
import csv
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

trial = Path(sys.argv[1])
with (trial/'presentaciones.csv').open() as stream:
    times = [int(row['ticks'])/int(row['frequency']) for row in csv.DictReader(stream) if row.get('frequency')]
events = []
with (trial/'motor.log').open(errors='replace') as stream:
    for line in stream:
        match = re.match(r'^\[long-frame\] t=([\d.]+) (\d+) ms', line)
        if match:
            events.append((float(match[1]), int(match[2]), line.rstrip()))
gaps = [(b, (b-a)*1000) for a,b in zip(times,times[1:]) if b-a >= .29]
offsets = []
for tick, duration, _ in events:
    for end, millis in gaps:
        offset = end - tick - times[0]
        if -.1 <= offset <= 180 and abs(duration-millis) <= 2:
            offsets.append(offset)
if not offsets:
    raise SystemExit('Sin correspondencias entre los dos relojes')
peak, _ = Counter(round(offset*10) for offset in offsets).most_common(1)[0]
cluster = [offset for offset in offsets if abs(offset-peak/10) <= .11]
if len(cluster) < 3:
    raise SystemExit('Sin referencias suficientes para alinear los dos relojes')
origin = times[0] + statistics.median(cluster)
print('Referencias coincidentes',len(cluster),'origen QPC',round(origin,3))
for part in ('ventana','ataque-ventana','seguimiento-ventana'):
    file = trial/(part+'.txt')
    if file.exists():
        first, last, *_ = map(float,file.read_text().split())
    elif part == 'ventana' and (trial/'inicio.txt').exists():
        first = float((trial/'inicio.txt').read_text())
        last = min(times[-1], first+192)
    else:
        continue
    inside = [t for t in times if first<=t<last]
    durations = sorted(((b-a,b) for a,b in zip(inside,inside[1:])),reverse=True)
    for seconds,end in durations[:3]:
        near = [ev for ev in events if abs(ev[0]+origin-end)<.15 and abs(ev[1]-seconds*1000)<8]
        if not near:
            print(part,round(end-first,1),round(seconds*1000),'ms sin correspondencia')
            continue
        event = min(near,key=lambda ev:abs(ev[1]-seconds*1000))
        print(part,round(end-first,1),event[2][:540])
