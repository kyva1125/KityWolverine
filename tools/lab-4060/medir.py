"""Resume las presentaciones de Shred. No extrapola ventanas incompletas."""
import csv
import json
import math
import statistics
import sys
from bisect import bisect_right
from collections import Counter
from pathlib import Path

def below_target(times, start, end, target):
    last_start = end - 1
    if last_start <= start:
        return {}
    changes = {start, last_start}
    for tick in times:
        for point in (tick, tick-1):
            if start < point < last_start:
                changes.add(point)
    edges = sorted(changes)
    duration = 0.0
    episodes = 0
    was_low = False
    for left, right in zip(edges, edges[1:]):
        at = (left + right) / 2
        count = bisect_right(times, at+1) - bisect_right(times, at)
        low = count < target
        if low:
            duration += right-left
            episodes += not was_low
        was_low = low
    return {f'episodes_below_{target}_per_rolling_1s':episodes,
            f'percent_rolling_1s_at_least_{target}':round(100*(1-duration/(last_start-start)),3)}

def measure(trial):
    presenters = trial/'presentaciones.csv'
    start = float((trial/'inicio.txt').read_text())
    with presenters.open() as records:
        times = [int(row['ticks'])/int(row['frequency']) for row in csv.DictReader(records) if row.get('frequency')]
    length = float((trial/'duracion.txt').read_text()) if (trial/'duracion.txt').exists() else 192
    end = start+length
    complete = (trial/'ventana.txt').exists() and (trial/'shred-fin.png').exists()
    sin_capturas = (trial/'sin-capturas-verificado.txt').exists() and (trial/'shred.png').exists() and (trial/'seguimiento-fin.png').exists()
    complete = complete or (sin_capturas and (trial/'ventana.txt').exists())
    window = [t for t in times if start <= t < end]
    stop = min(end,times[-1])
    gaps = sorted((y-x)*1000 for x,y in zip(window,window[1:]))
    bins = [sum(start+48*i <= t < start+48*(i+1) for t in window)/48 for i in range(4) if stop >= start+48*(i+1)]
    result = dict(complete=complete, seconds=round(stop-start,2), frames=len(window), fps=round(len(window)/(stop-start),3),
                  windows_48s=[round(x,3) for x in bins], median_ms=round(statistics.median(gaps),2),
                  p95_ms=round(gaps[math.ceil(.95*len(gaps))-1],2),
                  p99_ms=round(gaps[math.ceil(.99*len(gaps))-1],2), max_ms=round(gaps[-1],2),
                  above_200ms=sum(g>200 for g in gaps), above_1s=sum(g>1000 for g in gaps))
    result['percent_intervals_within_15fps_budget'] = round(100*bisect_right(gaps,1000/15)/len(gaps),3)
    result['percent_intervals_within_30fps_budget'] = round(100*bisect_right(gaps,1000/30)/len(gaps),3)
    for span in (1,5):
        if stop-start >= span:
            starts = [start]+[t for t in window if t+span <= stop]
            result[f'min_rolling_{span}s_fps']=min(
                (bisect_right(window,t+span)-bisect_right(window,t))/span for t in starts)
    for target in (5,15,30):
        result.update(below_target(window,start,stop,target))
    if (trial/'resolucion.csv').exists():
        with (trial/'resolucion.csv').open() as records:
            result['resolution_samples']=dict(Counter(f"{r['width']}x{r['height']}" for r in csv.DictReader(records) if start <= float(r['qpc_s']) < stop))
    ranges = []
    for part, label in [('ataque', 'tras_pulsar_cuadrado'), ('seguimiento', 'tramo_siguiente')]:
        if not (trial/f'{part}-ventana.txt').exists() or not (sin_capturas or (trial/f'{part}-fin.png').exists()):
            continue
        attack_start, attack_end = map(float, (trial/f'{part}-ventana.txt').read_text().split())
        ranges.append((label, attack_start, attack_end))
    if complete and len(ranges) == 2 and start < end <= ranges[0][1] < ranges[0][2] <= ranges[1][1] < ranges[1][2]:
        ranges.append(('recorrido_continuo', start, ranges[-1][2]))
    for label, attack_start, attack_end in ranges:
        attack_frames = [t for t in times if attack_start <= t < attack_end]
        if len(attack_frames) > 1 and times[-1] >= attack_end:
            attack_gaps = sorted((b-a)*1000 for a,b in zip(attack_frames,attack_frames[1:]))
            starts = [attack_start] + [t for t in attack_frames if t+1 <= attack_end]
            result[label] = dict(seconds=round(attack_end-attack_start,2),
                frames=len(attack_frames), fps=round(len(attack_frames)/(attack_end-attack_start),3),
                p95_ms=round(attack_gaps[math.ceil(.95*len(attack_gaps))-1],2),
                p99_ms=round(attack_gaps[math.ceil(.99*len(attack_gaps))-1],2),
                max_ms=round(attack_gaps[-1],2),
                min_rolling_1s_fps=min(bisect_right(attack_frames,t+1)-bisect_right(attack_frames,t) for t in starts))
            result[label]['percent_intervals_within_15fps_budget'] = round(100*bisect_right(attack_gaps,1000/15)/len(attack_gaps),3)
            result[label]['percent_intervals_within_30fps_budget'] = round(100*bisect_right(attack_gaps,1000/30)/len(attack_gaps),3)
            for target in (5,15,30):
                result[label].update(below_target(attack_frames,attack_start,attack_end,target))
    if complete:
        (trial/'resultado.json').write_text(json.dumps(result,indent=2)+'\n')
    print(trial.name,json.dumps(result))

for argument in sys.argv[1:]:
    measure(Path(argument))
