"""Cruza una pausa entre dos presentaciones consecutivas con las muestras QPC externas."""
import argparse
from bisect import bisect_left, bisect_right
import csv
from pathlib import Path


def rows(path):
    with path.open(newline='', encoding='utf-8-sig') as stream:
        return list(csv.DictReader(stream))


def bracket(samples, begin, end):
    ticks = [float(row['qpc_s']) for row in samples]
    left = bisect_right(ticks, begin) - 1
    right = bisect_left(ticks, end)
    if left < 0 or right >= len(ticks):
        raise ValueError('El muestreo no cubre ambos extremos de la pausa')
    return samples[left:right + 1]


def gpu_cpu_interval(path, presents, frame):
    """Deltas del mismo trabajador entre dos marcas QPC verificadas contra el CSV principal."""
    wanted = {frame - 1, frame}
    endpoints = sorted((r for r in presents if int(r['frame']) in wanted), key=lambda r: int(r['frame']))
    samples = sorted((r for r in rows(path) if int(r['frame']) in wanted), key=lambda r: int(r['frame']))
    if len(samples) != 2 or len(endpoints) != 2:
        raise ValueError('faltan extremos o hay fotogramas duplicados')
    for expected, p, s in zip((frame - 1, frame), endpoints, samples, strict=True):
        key = tuple(int(p[k]) for k in ('frame', 'ticks', 'frequency'))
        if key[0] != expected or key != tuple(int(s[k]) for k in ('frame', 'ticks', 'frequency')):
            raise ValueError('las marcas no coinciden con presentaciones.csv')
        if s['gpu_cpu_status'] != 'ok':
            raise ValueError(f"fotograma {expected}: {s['gpu_cpu_status']} (Win32 {s['gpu_cpu_error']})")
        begin, end = int(s['gpu_sample_begin_ticks']), int(s['gpu_sample_end_ticks'])
        if key[2] <= 0 or not key[1] <= begin <= end or end - key[1] > key[2] // 1000:
            raise ValueError('la lectura de CPU queda fuera del margen de 1 ms')
    a, b = samples
    if (int(a['gpu_tid']) == 0 or int(a['gpu_generation']) == 0 or
            any(int(a[k]) != int(b[k]) for k in ('gpu_tid', 'gpu_generation', 'frequency'))):
        raise ValueError('cambió el trabajador o el reloj')
    user = int(b['gpu_user_100ns']) - int(a['gpu_user_100ns'])
    kernel = int(b['gpu_kernel_100ns']) - int(a['gpu_kernel_100ns'])
    if min(user, kernel) < 0 or int(b['ticks']) <= int(a['ticks']):
        raise ValueError('los contadores retrocedieron o el intervalo está vacío')
    hz = int(b['frequency'])
    delay = [(int(s['gpu_sample_end_ticks']) - int(s['ticks'])) * 1e3 / hz for s in samples]
    return (f"CPU del hilo GPU {b['gpu_tid']} (generación {b['gpu_generation']}): "
            f"{(user + kernel) / 1e4:.2f} ms en total, {user / 1e4:.2f} de usuario y "
            f"{kernel / 1e4:.2f} de kernel. Las lecturas terminaron {delay[0]:.3f} y "
            f"{delay[1]:.3f} ms después de sus marcas QPC. Windows expresa el tiempo de CPU "
            "en unidades de 100 ns y puede actualizar los contadores con menor frecuencia.")


def analyze(trial, requested_frame):
    start, stop, *_ = map(float, (trial / 'ventana.txt').read_text().split())
    presents = rows(trial / 'presentaciones.csv')
    frames = [(int(row['frame']), int(row['ticks']) / int(row['frequency']))
              for row in presents if row.get('frequency')]
    gaps = [(b - a, nb, a, b) for (na, a), (nb, b) in zip(frames, frames[1:])
            if nb == na + 1 and ((requested_frame is None and start <= a < b <= stop)
                                 or nb == requested_frame)]
    if not gaps:
        raise ValueError('No hay dos fotogramas consecutivos para la selección')
    duration, frame, begin, end = max(gaps)
    print(f'Fotogramas {frame - 1} a {frame}: {duration * 1000:.2f} ms; '
          f'QPC {begin:.7f} a {end:.7f}; inicio relativo a Shred {begin - start:+.3f} s')
    cpu_path = trial / 'presentaciones-cpu.csv'
    if cpu_path.is_file():
        try:
            print(gpu_cpu_interval(cpu_path, presents, frame))
        except (KeyError, TypeError, ValueError) as error:
            print(f'CPU del hilo GPU sin dato válido: {error}')
    for filename in ('disco.csv', 'paginacion.csv'):
        path = trial / filename
        if not path.is_file():
            print(f'{filename}: no registrado')
            continue
        try:
            interval = bracket(rows(path), begin, end)
        except ValueError as error:
            print(f'{filename}: {error}')
            continue
        first, last = interval[0], interval[-1]
        print(f'{filename}: muestras desde {float(first["qpc_s"]):.7f} hasta {float(last["qpc_s"]):.7f}')
        if filename == 'disco.csv':
            for label, field in [('Proceso', 'proc'), ('Disco E', 'hdd')]:
                size = int(last[field + '_read_bytes']) - int(first[field + '_read_bytes'])
                operations = int(last[field + '_reads']) - int(first[field + '_reads'])
                unit = 'lectura' if operations == 1 else 'lecturas'
                print(f'  {label}: {size / 2**20:.3f} MiB en {operations} {unit}')
        else:
            faults = int(last['page_faults_process']) - int(first['page_faults_process'])
            print(f'  Fallos de página del proceso (blandos y duros): {faults}')
            if all(row['pages_input_per_s_system'] for row in interval[1:]):
                pages = sum(float(b['pages_input_per_s_system']) * (float(b['qpc_s']) - float(a['qpc_s']))
                            for a, b in zip(interval, interval[1:]))
                print(f'  Páginas leídas por Windows en el intervalo muestreado: {pages:.1f}')
            else:
                print('  El contador de páginas leídas por Windows está incompleto')
    for filename in ('cpu-hilos.csv', 'memoria-gpu.csv'):
        if (trial / filename).is_file():
            print(f'{filename}: hay muestras externas para el mismo QPC')
        else:
            print(f'{filename}: no registrado')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trial', type=Path)
    parser.add_argument('frame', nargs='?', type=int, help='último fotograma de la pausa; por defecto la mayor en Shred')
    args = parser.parse_args()
    analyze(args.trial, args.frame)
