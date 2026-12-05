"""Agrupa operaciones de caché entre presentaciones del intervalo diagnóstico."""
from bisect import bisect_right
from collections import Counter
from pathlib import Path
import sys

source = Path(sys.argv[1]) / 'motor.log'
frames, resources, waits = [], [], []
pending = {}
with source.open(errors='replace') as f:
    for line in f:
        if not line.startswith('TL '):
            continue
        fields = line.split()
        if len(fields) != 6:
            continue
        _, stamp, thread, kind, first, second = fields
        stamp = int(stamp)
        if kind == 'present':
            frames.append(stamp)
        elif kind in ('tex-create', 'tex-free', 'tex-upload', 'tex-gc-landed'):
            resources.append((stamp, kind, int(first, 16), int(second, 16)))
        elif kind == 'readmem-begin':
            pending[thread, first] = stamp
        elif kind == 'readmem-end':
            begin = pending.pop((thread,first), None)
            if begin is not None:
                waits.append((begin, stamp, first))
frames.sort()
grouped = [Counter() for _ in frames]
for stamp, kind, address, size in resources:
    index = bisect_right(frames, stamp) - 1
    if 0 <= index < len(grouped):
        grouped[index][kind] += size
for i, (a, b) in enumerate(zip(frames, frames[1:])):
    costs = sorted(((min(b,end)-max(a,start))/1000, addr) for start,end,addr in waits if start<b and end>a)
    print(i, round((b-a)/1000), 'ms', {k: round(v/2**20) for k,v in grouped[i].items()},
          'MiB; mayor lectura CPU (ms, dirección)', costs[-1] if costs else None)
