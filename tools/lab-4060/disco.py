import csv
from pathlib import Path
import sys
import time
import psutil

trial = Path(sys.argv[1]).resolve()
game = psutil.Process(int((trial/'proceso.txt').read_text()))
assert Path(game.exe()).resolve() == trial/'runtime/kyty_emulator.exe'
psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
memory_sample = '--memoria' in sys.argv
follow_game = '--hasta-salida' in sys.argv
filename = 'memoria-disco.csv' if memory_sample else 'disco.csv'
with (trial/filename).open('x', newline='') as out:
    writer = csv.writer(out)
    columns = ['qpc_s','proc_read_bytes','proc_reads','hdd_read_bytes','hdd_reads','hdd_write_bytes']
    if memory_sample:
        columns += ['c_read_bytes','c_reads','c_write_bytes','d_read_bytes','d_reads','d_write_bytes','page_faults','ws_bytes','ram_available']
    writer.writerow(columns)
    next_flush = time.monotonic()+2
    while game.is_running() and (follow_game or not (trial/'seguimiento-fin.png').exists()):
        try:
            now = time.perf_counter()
            counters = game.io_counters()
            drives = psutil.disk_io_counters(perdisk=True)
            disk = drives['PhysicalDrive2']
            row = [now,counters.read_bytes,counters.read_count,disk.read_bytes,disk.read_count,disk.write_bytes]
            if memory_sample:
                for number in (0, 5):
                    drive = drives[f'PhysicalDrive{number}']
                    row.extend((drive.read_bytes, drive.read_count, drive.write_bytes))
                memory = game.memory_info()
                row.extend((memory.num_page_faults, memory.rss, psutil.virtual_memory().available))
            writer.writerow(row)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            break
        if time.monotonic() >= next_flush:
            out.flush()
            next_flush = time.monotonic()+2
        time.sleep(.12)
