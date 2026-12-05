"""Muestrea los orígenes de fallos de página en el ejecutable de esta prueba."""
from collections import Counter
import ctypes as c
import ctypes.wintypes as w
import json
from pathlib import Path
import sys
import time
import win32api
import win32process

trial = Path(sys.argv[1]).resolve()
proc = win32api.OpenProcess(0x100000 | 0x400 | 0x200 | 0x10, False, int((trial / 'proceso.txt').read_text()))
assert Path(win32process.GetModuleFileNameEx(proc, 0)).resolve() == trial / 'runtime' / 'kyty_emulator.exe'
modules = sorted((base, win32process.GetModuleFileNameEx(proc, base))
                 for base in win32process.EnumProcessModules(proc))
kernel = c.WinDLL('kernel32', use_last_error=True)
kernel.K32InitializeProcessForWsWatch.argtypes = [w.HANDLE]
kernel.K32GetWsChangesEx.argtypes = [w.HANDLE, c.c_void_p, c.POINTER(w.DWORD)]
kernel.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
handle = int(proc)
# Record after the 192 s reference window, while the prompt is still visible.
before_attack = '--tras-ventana' in sys.argv
trigger = 'ventana.txt' if before_attack else 'shred-fin.png'
while not (trial / trigger).exists():
    if kernel.WaitForSingleObject(handle, 150) != 258:
        sys.exit('La partida terminó antes de la ventana de muestreo.')
if not kernel.K32InitializeProcessForWsWatch(handle):
    raise c.WinError(c.get_last_error())

class Fault(c.Structure):
    _fields_ = [(name, c.c_size_t) for name in ('pc', 'va', 'tid', 'flags')]

records = (Fault * 32768)()
counts = Counter()
regions = Counter()
lost = 0
start = time.perf_counter()
while time.perf_counter() - start < 12 and not (before_attack and (trial / 'shred-fin.png').exists()):
    size = w.DWORD(c.sizeof(records))
    if kernel.K32GetWsChangesEx(handle, records, c.byref(size)):
        for fault in records:
            if not fault.pc:
                lost += fault.va
                break
            counts[fault.pc] += 1
            regions[fault.va & ~((64 << 20) - 1)] += 1
    elif c.get_last_error() not in (259, 4294967295):
        raise c.WinError(c.get_last_error())
    time.sleep(.04)
rows = []
for pc, count in counts.most_common(45):
    module = next(((base, path) for base, path in reversed(modules) if base <= pc), None)
    if module and pc - module[0] < 0x10000000:
        image, offset = Path(module[1]).name, hex(pc - module[0])
    else:
        image, offset = 'otra región', hex(pc)
    rows.append(dict(samples=count, module=image, offset=offset))
result = dict(qpc_start=start, qpc_stop=time.perf_counter(), lost=lost, sampled=sum(counts.values()), top=rows)
result['regions_64mib'] = [(hex(address), count) for address, count in regions.most_common(30)]
(trial / 'fallos.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
print('Fallos de página muestreados', result['sampled'], rows[:6], flush=True)
