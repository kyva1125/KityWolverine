"""Muestrea solo el indicador de resolución documentado en Senaxx, versión 1.05."""
from pathlib import Path
import csv, re, struct, sys, time
import pywintypes, win32api, win32con, win32event, win32process
trial=Path(sys.argv[1]).resolve()
pid=int((trial/'proceso.txt').read_text())
process=win32api.OpenProcess(win32con.PROCESS_VM_READ | win32con.PROCESS_QUERY_LIMITED_INFORMATION | win32con.SYNCHRONIZE,False,pid)
assert Path(win32process.GetModuleFileNameEx(process,0)).resolve()==trial/'runtime'/'kyty_emulator.exe'
module=re.search(r'\[module\] eboot.bin at (0x[0-9a-f]+)',(trial/'juego.log').read_text(errors='replace'))
base=int(module[1],16)
def value(offset, count=1):
    return struct.unpack('<'+'I'*count,win32process.ReadProcessMemory(process,base+offset,count*4))
with (trial/'resolucion.csv').open('x',newline='') as f:
    record=csv.writer(f); record.writerow(['qpc_s','step','count','width','height'])
    while win32event.WaitForSingleObject(process,1000)==258:
        try:
            step,=value(0x9B7BA54); count,=value(0xBEAB128)
            if 0<count<=16 and step<count:
                w,h=value(0xBEAB038+20*step,2)
                record.writerow([time.perf_counter(),step,count,w,h]);f.flush()
        except pywintypes.error as err:
            if err.winerror==299 and ((trial/'shred-fin.png').exists() or win32event.WaitForSingleObject(process,2000)==0):
                break
            raise
