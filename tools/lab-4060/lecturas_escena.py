"""Registra los rangos APR de la escena y permite precalentar la caché de archivos de Windows."""
import argparse
import json
import time
from collections import defaultdict
from pathlib import Path

base = Path(__file__).resolve().parent
game = (base.parent.parent / 'PPSA03671-app0').resolve(strict=True)


def asset_path(relative):
    path = (game / relative).resolve(strict=True)
    if not path.is_file() or not path.is_relative_to(game):
        raise ValueError(f'El archivo no pertenece a la instalación: {relative}')
    return path


def ranges_from_trial(trial):
    first = float((trial/'ataque-ventana.txt').read_text().split()[0]) - 5
    last = float((trial/'seguimiento-ventana.txt').read_text().split()[1])
    reads = defaultdict(list)
    paths = {}
    with (trial/'motor.log').open(errors='replace') as log:
        for line in log:
            if not line.startswith('[apr-range] '):
                continue
            _, tick, offset, length, name = line.rstrip().split(' ', 4)
            if first <= float(tick) <= last:
                if name not in paths:
                    paths[name] = asset_path(name)
                path = paths[name]
                reads[path].append((int(offset), int(offset) + int(length)))
    if not reads:
        raise ValueError('Sin lecturas APR en el intervalo cronometrado')
    return reads


def create_manifest(trials, target):
    records = []
    reads = defaultdict(list)
    for trial in trials:
        for path, intervals in ranges_from_trial(trial).items():
            reads[path].extend(intervals)
    for path, intervals in sorted(reads.items()):
        stat = path.stat()
        merged = []
        for start, end in sorted(intervals):
            if not 0 <= start < end <= stat.st_size:
                raise ValueError(f'Rango fuera del archivo: {path.name}')
            if merged and start <= merged[-1][1] + 65536:
                merged[-1][1] = max(merged[-1][1], end)
            else:
                merged.append([start, end])
        records.append(dict(file=path.relative_to(game).as_posix(), size=stat.st_size,
                            mtime_ns=stat.st_mtime_ns, ranges=merged))
    size = sum(b-a for r in records for a,b in r['ranges'])
    if size > 1536 * 2**20:
        raise ValueError('La selección supera 1,5 GiB')
    with target.open('x', encoding='utf-8') as manifest:
        json.dump(records, manifest, indent=1)
    print(f'{len(records)} archivos, {size / 2**20:.1f} MiB en la escena')


def warm(manifest):
    records = json.loads(manifest.read_text(encoding='utf-8'))
    size = sum(end-start for r in records for start,end in r['ranges'])
    if size > 1536 * 2**20:
        raise ValueError('La selección supera 1,5 GiB')
    started = time.perf_counter()
    block = bytearray(1024 * 1024)
    view = memoryview(block)
    for item in records:
        path = asset_path(item['file'])
        stat = path.stat()
        if stat.st_mtime_ns != item['mtime_ns'] or stat.st_size != item['size']:
            raise ValueError(f'El archivo cambió: {path.name}')
        with path.open('rb', buffering=0) as stream:
            for start,end in item['ranges']:
                if not 0 <= start < end <= stat.st_size:
                    raise ValueError(f'Rango inválido: {path.name}')
                stream.seek(start)
                remaining = end-start
                while remaining:
                    count = stream.readinto(view[:min(remaining, len(view))])
                    if not count:
                        raise OSError(f'Lectura incompleta: {path.name}')
                    remaining -= count
    print(f'{size / 2**20:.1f} MiB leídos en {time.perf_counter()-started:.2f} s')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('manifest', type=Path)
    parser.add_argument('--desde-prueba', type=Path, action='append')
    args = parser.parse_args()
    if args.desde_prueba:
        create_manifest(args.desde_prueba, args.manifest)
    else:
        warm(args.manifest)
