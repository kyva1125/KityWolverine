"""Construye una lista local con los shaders vistos en Trask y sus variantes de Frank."""
from collections import Counter
import mmap
from pathlib import Path
import struct

base = Path(__file__).resolve().parent
runtime = base.parent
subdir = Path('_ShaderList/PPSA03671')
header = struct.Struct('<4sHBBIQ')
known = set()
sources = {}
permutations = {}
counts = Counter()

def collect(path, local, pass_kind):
    with path.open('rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as data:
        p = 0
        while p < len(data):
            magic, version, kind, _, length, _ = header.unpack_from(data, p)
            body = p + header.size
            end = body + length
            assert magic == b'KLDG' and length <= 64 << 20 and end <= len(data)
            if version == 3 and kind == pass_kind:
                recipe_id, = struct.unpack_from('<Q', data, body)
                if kind == ord('S'):
                    marker, stage, shader = struct.unpack_from('<BIQ', data, body+8)
                    assert marker == ord('S')
                    if local:
                        known.add((stage, shader))
                    if (stage, shader) in known and recipe_id not in sources:
                        sources[recipe_id] = data[p:end]
                        counts['S local' if local else 'S Frank'] += 1
                elif kind == ord('P'):
                    source_id, = struct.unpack_from('<Q', data, body+8)
                    if source_id in sources and recipe_id not in permutations:
                        permutations[recipe_id] = data[p:end]
                        counts['P local' if local else 'P Frank'] += 1
            p = end

trials = ('publicacion-media-a', 'zonas-media-a', 'zonas-cache-a', 'precarga-combate-a', 'ram-combate-a')
local_files = [runtime / ('estabilidad-5-'+name) / 'runtime' / subdir / 'ledger.bin' for name in trials]
frank = runtime / subdir / 'list.bin'
for kind in (ord('S'), ord('P')):
    for path in local_files:
        collect(path, True, kind)
    collect(frank, False, kind)

out = base / 'lista-trask.bin'
with out.open('xb') as f:
    f.writelines(sources.values())
    f.writelines(permutations.values())
print(dict(counts), 'shaders distintos', len(known), 'bytes', out.stat().st_size)
