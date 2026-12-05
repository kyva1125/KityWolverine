import csv
import ctypes
from ctypes import wintypes as wt
from pathlib import Path
import sys
import time
import psutil

trial = Path(sys.argv[1]).resolve()
game = psutil.Process(int((trial/'proceso.txt').read_text()))
assert Path(game.exe()).resolve() == trial/'runtime/kyty_emulator.exe'
psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
api = ctypes.WinDLL('kernel32', use_last_error=True)
api.OpenThread.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
api.OpenThread.restype = wt.HANDLE
api.GetThreadDescription.argtypes = [wt.HANDLE, ctypes.POINTER(ctypes.c_void_p)]
api.GetThreadDescription.restype = wt.LONG
api.CloseHandle.argtypes = [wt.HANDLE]
api.LocalFree.argtypes = [ctypes.c_void_p]
api.LocalFree.restype = ctypes.c_void_p


def description(tid):
    handle = api.OpenThread(0x0800, False, tid)
    if not handle:
        return ''
    value = ctypes.c_void_p()
    try:
        if api.GetThreadDescription(handle, ctypes.byref(value)) == 0 and value.value:
            return ctypes.wstring_at(value) or ''
        return ''
    finally:
        if value.value:
            api.LocalFree(value)
        api.CloseHandle(handle)


with (trial/'tiempo-hilos.csv').open('x', newline='', encoding='utf-8') as output:
    writer = csv.writer(output)
    writer.writerow(['qpc_s','tid','name','cpu_delta_s'])
    previous, names = {}, {}
    while game.is_running() and not (trial/'seguimiento-fin.png').exists():
        tick = time.perf_counter()
        try:
            threads = game.threads()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            break
        for thread in threads:
            total = thread.user_time + thread.system_time
            delta = total - previous.get(thread.id, total)
            previous[thread.id] = total
            if delta > 0:
                if thread.id not in names:
                    names[thread.id] = description(thread.id)
                writer.writerow([tick, thread.id, names[thread.id], round(delta, 6)])
        output.flush()
        time.sleep(.15)
