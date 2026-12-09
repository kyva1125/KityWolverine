"""Compara la memoización de búferes en ventanas OFF/ON/ON/OFF del mismo Shred."""
from bisect import bisect_left
import csv
import json
from pathlib import Path
import re
import sys
import time


def observar(trial):
    import psutil

    game = psutil.Process(int((trial / 'proceso.txt').read_text()))
    if Path(game.exe()).resolve() != trial / 'runtime/kyty_emulator.exe':
        raise ValueError('El PID no corresponde a este ensayo privado')
    table = trial / 'transiciones-memo.csv'
    with (trial / 'motor.log').open('rb') as log, table.open('x', newline='') as output:
        while not (trial / 'inicio.txt').is_file():
            if not game.is_running():
                return
            time.sleep(.1)
        log.seek(0, 2)
        previous = time.perf_counter()
        (trial / 'iniciar-comparacion').touch(exist_ok=False)
        writer = csv.writer(output)
        writer.writerow(['min_qpc', 'max_qpc', 'flip', 'modo'])
        pending = b''
        pending_since = previous
        while game.is_running():
            data = log.read()
            now = time.perf_counter()
            if data:
                first_since = pending_since if pending else previous
                *lines, pending = (pending + data).split(b'\n')
                pending_since = previous if lines else first_since
                for index, line in enumerate(lines):
                    match = re.match(rb'^\[sync-toggle\] flip=(\d+) (on|off)\b', line)
                    if match:
                        lower = previous if index else first_since
                        writer.writerow([lower, now, int(match[1]), match[2].decode()])
                        output.flush()
            if (trial / 'ventana.txt').is_file():
                return
            previous = now
            time.sleep(.05)


def resumir(trial):
    start, end, *_ = map(float, (trial / 'ventana.txt').read_text().split())
    with (trial / 'presentaciones.csv').open() as f:
        frames = [int(row['ticks']) / int(row['frequency']) for row in csv.DictReader(f)]
    with (trial / 'transiciones-memo.csv').open() as f:
        edges = [(float(r['min_qpc']), float(r['max_qpc']), int(r['flip']), r['modo'])
                 for r in csv.DictReader(f)]
    if not frames or any(b <= a for a, b in zip(frames, frames[1:])) or frames[0] > start or frames[-1] < end:
        raise ValueError('La traza de presentaciones debe cubrir todo Shred en orden')
    groups = []
    totals = {mode: [0, 0, 0.0, 0.0, 0, 0.0] for mode in ('off', 'on')}
    for i in range(0, len(edges) - 4, 4):
        chunk = edges[i:i+5]
        if chunk[-1][1] > end:
            break
        if chunk[0][0] < start or [x[3] for x in chunk] != ['off', 'on', 'on', 'off', 'off']:
            raise ValueError('Las marcas no forman un bloque OFF/ON/ON/OFF de Shred')
        block = {mode: [0, 0, 0.0, 0.0, 0, 0.0] for mode in totals}
        for (a, b, flip, mode), (c, d, next_flip, _) in zip(chunk, chunk[1:]):
            if not (a <= b < c <= d and flip < next_flip):
                raise ValueError('Hay marcas solapadas o flips fuera de orden')
            # El tramo entre b y c pertenece al modo con certeza. Los extremos a y d
            # incluyen toda la incertidumbre de lectura del registro.
            count_min = bisect_left(frames, c) - bisect_left(frames, b)
            count_max = bisect_left(frames, d) - bisect_left(frames, a)
            # Un segundo de margen en cada extremo separa la muestra interior
            # de las presentaciones que ya estaban en cola al cambiar de modo.
            inner_s = max(0.0, c-b-2)
            inner_count = bisect_left(frames, c-1) - bisect_left(frames, b+1) if inner_s else 0
            for dest in (block[mode], totals[mode]):
                for k, value in enumerate((count_min, count_max, c-b, d-a, inner_count, inner_s)):
                    dest[k] += value
        groups.append({k: limites(v) for k, v in block.items()})
    if not groups:
        raise ValueError('Se necesita un bloque completo de cuatro ventanas')
    result = {'bloques': groups, 'total': {k: limites(v) for k, v in totals.items()}}
    (trial / 'comparacion-memo.json').write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(result['total']))


def limites(values):
    low, high, short_s, long_s, inner_count, inner_s = values
    return {'fps_min': round(low/long_s, 4), 'fps_max': round(high/short_s, 4),
            'segundos_min': round(short_s, 3), 'segundos_max': round(long_s, 3),
            'fps_interior': round(inner_count/inner_s, 4) if inner_s else None,
            'segundos_interior': round(inner_s, 3)}


if __name__ == '__main__':
    action, directory = sys.argv[1:]
    {'observar': observar, 'resumir': resumir}[action](Path(directory).resolve())
