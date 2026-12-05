"""Registra por adaptador los contadores de memoria WDDM del emulador de prueba."""
import csv
from pathlib import Path
import sys
import time

import psutil
import pywintypes
import win32pdh as pdh


def measure(trial, measure_engines=False):
    game = psutil.Process(int((trial / 'proceso.txt').read_text()))
    if Path(game.exe()).resolve() != trial / 'runtime' / 'kyty_emulator.exe':
        raise ValueError('El proceso no corresponde a la copia de prueba')
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    category = 'GPU Process Memory'
    names = ['Dedicated Usage', 'Shared Usage', 'Local Usage', 'Non Local Usage', 'Total Committed']
    deadline = time.monotonic() + 30
    adapters = []
    while game.is_running() and not adapters and time.monotonic() < deadline:
        _, instances = pdh.EnumObjectItems(None, None, category, pdh.PERF_DETAIL_WIZARD)
        adapters = [i for i in instances if i.lower().startswith(f'pid_{game.pid}_')]
        if not adapters:
            time.sleep(.5)
    if not adapters:
        raise RuntimeError('WDDM aún no muestra el proceso')
    query = pdh.OpenQuery()
    try:
        counters = {
            adapter: [pdh.AddCounter(query, pdh.MakeCounterPath((None, category, adapter, None, -1, name)))
                      for name in names] for adapter in adapters
        }
        engine_counters = {}
        if measure_engines:
            _, engines = pdh.EnumObjectItems(None, None, 'GPU Engine', pdh.PERF_DETAIL_WIZARD)
            for adapter in adapters:
                engine_counters[adapter] = {
                    kind: [pdh.AddCounter(query, pdh.MakeCounterPath((None, 'GPU Engine', e, None, -1, 'Utilization Percentage')))
                           for e in engines if e.startswith(adapter+'_eng_') and e.endswith('_engtype_'+kind)]
                    for kind in ('3D','Copy')
                }
        with (trial / 'memoria-gpu.csv').open('x', newline='') as output:
            writer = csv.writer(output)
            extra = ['max_3d_engine_pct','max_copy_engine_pct'] if measure_engines else []
            writer.writerow(['qpc_s', 'adapter', *names, 'process_ws_bytes', 'ram_available_bytes', *extra])
            while game.is_running() and not (trial / 'seguimiento-fin.png').exists():
                try:
                    pdh.CollectQueryData(query)
                    sample_time = time.perf_counter()
                    working_set = game.memory_info().rss
                    available = psutil.virtual_memory().available
                except (psutil.NoSuchProcess, pywintypes.error):
                    break
                for adapter, handles in counters.items():
                    try:
                        values = [pdh.GetFormattedCounterValue(h, pdh.PDH_FMT_LARGE)[1] for h in handles]
                    except pywintypes.error:
                        continue
                    usage = []
                    for handles in engine_counters.get(adapter, {}).values():
                        try:
                            usage.append(max((pdh.GetFormattedCounterValue(h, pdh.PDH_FMT_DOUBLE)[1] for h in handles), default=''))
                        except pywintypes.error:
                            usage.append('')
                    writer.writerow([sample_time, adapter, *values, working_set, available, *usage])
                output.flush()
                time.sleep(.24)
    finally:
        pdh.CloseQuery(query)


if __name__ == '__main__':
    measure(Path(sys.argv[1]).resolve(), '--motores' in sys.argv[2:])
