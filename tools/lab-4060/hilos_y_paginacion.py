"""Muestrea tiempo de CPU por hilo y lecturas de paginación durante la partida de prueba."""
import csv
import ctypes
from ctypes import wintypes
from pathlib import Path
import sys
import time

import psutil
import pywintypes
import win32pdh as pdh


kernel = ctypes.WinDLL('kernel32', use_last_error=True)
kernel.OpenThread.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel.OpenThread.restype = wintypes.HANDLE
kernel.GetThreadDescription.argtypes = [wintypes.HANDLE, ctypes.POINTER(ctypes.c_void_p)]
kernel.GetThreadDescription.restype = wintypes.LONG
kernel.LocalFree.argtypes = [ctypes.c_void_p]
kernel.LocalFree.restype = wintypes.HANDLE
kernel.CloseHandle.argtypes = [wintypes.HANDLE]


def thread_name(tid):
    handle = kernel.OpenThread(0x0800, False, tid)
    if not handle:
        return ''
    name = ctypes.c_void_p()
    try:
        if kernel.GetThreadDescription(handle, ctypes.byref(name)) >= 0 and name.value:
            return ctypes.wstring_at(name.value)
        return ''
    finally:
        if name.value:
            kernel.LocalFree(name)
        kernel.CloseHandle(handle)


def sample(trial):
    proc = psutil.Process(int((trial/'proceso.txt').read_text()))
    if Path(proc.exe()).resolve() != trial/'runtime'/'kyty_emulator.exe':
        raise ValueError('El proceso no corresponde a la prueba')
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    paging = pdh.OpenQuery()
    try:
        rate = pdh.AddEnglishCounter(paging, r'\Memory\Pages Input/sec')
        pdh.CollectQueryData(paging)
        names = {}
        previous = {}
        with (trial/'cpu-hilos.csv').open('x',newline='') as thread_log, (trial/'paginacion.csv').open('x',newline='') as memory_log:
            threads, memory = csv.writer(thread_log), csv.writer(memory_log)
            threads.writerow(['qpc_s','tid','name','cpu_user_s','cpu_kernel_s'])
            memory.writerow(['qpc_s','pages_input_per_s_system','page_faults_process','working_set_bytes'])
            while proc.is_running() and not (trial/'seguimiento-fin.png').exists():
                time.sleep(.25)
                try:
                    snapshot = proc.threads()
                    stamp = time.perf_counter()
                    info = proc.memory_info()
                except psutil.NoSuchProcess:
                    break
                pdh.CollectQueryData(paging)
                try:
                    pages = pdh.GetFormattedCounterValue(rate, pdh.PDH_FMT_DOUBLE)[1]
                except pywintypes.error:
                    pages = ''
                memory.writerow([stamp, pages, info.num_page_faults, info.rss])
                for tid, user, system in snapshot:
                    if tid not in names:
                        names[tid] = thread_name(tid)
                    if previous.get(tid) != (user,system):
                        threads.writerow([stamp,tid,names[tid],user,system])
                    previous[tid] = (user,system)
                thread_log.flush()
                memory_log.flush()
    finally:
        pdh.CloseQuery(paging)


if __name__ == '__main__':
    sample(Path(sys.argv[1]).resolve())
