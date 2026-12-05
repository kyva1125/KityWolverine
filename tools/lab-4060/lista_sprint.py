"""Añade las recetas exactas de las partidas recientes a la lista local de Trask."""
from collections import Counter
import hashlib
from pathlib import Path
import struct

base = Path(__file__).resolve().parent
header = struct.Struct('<4sHBBIQ')
seen = {}
pending = {'S': [], 'P': []}
added = Counter()


def read_records(path, original=False):
    with path.open('rb') as stream:
        while raw_header := stream.read(header.size):
            magic, version, tag, _, length, _ = header.unpack(raw_header)
            assert magic == b'KLDG' and length <= 64 << 20
            payload = stream.read(length)
            assert len(payload) == length
            kind = chr(tag)
            if version != 3 or kind not in pending:
                continue
            key = struct.unpack_from('<Q', payload)[0]
            if key in seen:
                assert seen[key] == kind
                continue
            seen[key] = kind
            if not original:
                pending[kind].append(raw_header + payload)
                added[kind] += 1


original = base/'lista-trask.bin'
read_records(original, original=True)
for name in ('bloques64-ssd-360-a', 'precargado-ssd-360-a', 'lista-360-a', 'trask-360-a'):
    read_records(base.parent/('estabilidad-5-'+name)/'runtime/_ShaderList/PPSA03671/ledger.bin')
assert seen.get(0x4fc2506f38a6ce84) == 'S' and seen.get(0x0e08a991ba5a3e39) == 'P'
for record in pending['P']:
    source_id = struct.unpack_from('<Q', record, header.size+8)[0]
    assert seen.get(source_id) == 'S'
out = base/'lista-trask-sprint.bin'
with out.open('xb') as stream:
    stream.write(original.read_bytes())
    stream.writelines(pending['S'])
    stream.writelines(pending['P'])
with out.open('rb') as stream:
    print(dict(added), out.stat().st_size, hashlib.file_digest(stream, 'sha256').hexdigest())
