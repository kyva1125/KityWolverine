"""Reproduce los tiempos y botones de la partida de las 14:21 sin leer imágenes de la GPU."""
import time

from PIL import Image


def medir_recorrido(trial, start, captures, parked, press, alive):
    def wait_until(deadline):
        while time.perf_counter() < deadline:
            if not alive():
                raise RuntimeError('El juego salió durante el recorrido')
            time.sleep(min(0.25, max(0, deadline - time.perf_counter())))

    def timestamps(directory):
        return {p.name: p.stat().st_mtime_ns for p in directory.glob('frame_*.bmp')}

    assert parked.is_dir() and not captures.exists()
    before = timestamps(parked)
    assert before
    try:
        wait_until(start + 192)
        (trial/'ventana.txt').write_text(f'{start:.9f} {start+192:.9f} {time.perf_counter():.9f}')
        wait_until(start + 223.276)
        attack = time.perf_counter()
        for _ in range(12):
            press(True)
            try:
                time.sleep(.35)
            finally:
                press(False)
            time.sleep(.55)
        wait_until(attack + 36)
        (trial/'ataque-ventana.txt').write_text(f'{attack:.9f} {attack+36:.9f}')
        wait_until(attack + 36.443)
        follow = time.perf_counter()
        (trial/'seguimiento-entrada.txt').write_text('cuadrado repetido en Shred, mismos tiempos del control de las 14:21')
        while time.perf_counter() < follow + 47.6 and alive():
            press(True)
            try:
                time.sleep(.25)
            finally:
                press(False)
            time.sleep(.18)
        wait_until(follow + 48)
        assert alive() and not captures.exists() and timestamps(parked) == before
        (trial/'seguimiento-ventana.txt').write_text(f'{follow:.9f} {follow+48:.9f}')
        (trial/'sin-capturas-verificado.txt').write_text(f'{start:.9f} {follow+48:.9f}')
    finally:
        parked.rename(captures)

    deadline = time.monotonic() + 30
    while time.monotonic() < deadline and alive():
        time.sleep(.3)
        for p in sorted(captures.glob('frame_*.bmp'), key=lambda p:p.stat().st_mtime_ns, reverse=True):
            if p.stat().st_mtime_ns <= before.get(p.name, 0):
                continue
            try:
                with Image.open(p) as raw:
                    visible = raw.convert('RGB')
            except OSError:
                continue
            if visible.convert('L').getextrema()[1] > 16:
                visible.save(trial/'seguimiento-fin.png')
                return
    raise RuntimeError('Falta la imagen del juego al final del recorrido')
