"""Sincroniza los mensajes del motor y los contadores del proceso con las presentaciones."""
import csv
import sys
import time
from pathlib import Path

import psutil

trial = Path(sys.argv[1]).resolve()
process = psutil.Process(int((trial / 'proceso.txt').read_text().strip()))
assert Path(process.exe()).resolve() == trial / 'runtime' / 'kyty_emulator.exe'
psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
with (trial / 'motor.log').open('rb') as engine, (trial / 'juego.log').open('rb') as game, \
     (trial / 'muestras-proceso.csv').open('x', newline='') as output:
    engine.seek(0, 2)
    game.seek(0, 2)
    w = csv.writer(output)
    w.writerow(['qpc_s', 'cpu_s', 'faults', 'rss', 'private', 'engine_end_bytes', 'game_end_bytes'])
    next_flush = time.monotonic() + 2
    end_file = 'seguimiento-fin.png' if '--hasta-final' in sys.argv else 'ventana.txt'
    while process.is_running() and not (trial / end_file).exists():
        try:
            wall = time.perf_counter()
            with process.oneshot():
                memory = process.memory_info()
                cpu = process.cpu_times()
            w.writerow([wall, cpu.user + cpu.system, memory.num_page_faults, memory.rss,
                        memory.private, engine.seek(0, 2), game.seek(0, 2)])
            if time.monotonic() >= next_flush:
                output.flush()
                next_flush = time.monotonic() + 2
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            break
        time.sleep(.1)
