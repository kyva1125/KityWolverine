"""Diagnóstico privado del perfil de arranque. La salida nativa requiere revisión humana."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import stat
from tempfile import NamedTemporaryFile
import time


INVENTARIO = 'perfil-origen.json'
REVISION = 'perfil-revision.json'
RESULTADO = 'diagnostico-perfil.json'
LIMITE_SEGUNDOS = 150


def argumentos_privados(original, perfil, volcar):
    if perfil not in ('30', '60') or b'-perf_spec_ps5_' in original or (volcar and b'-dump-settings' in original):
        raise ValueError('El perfil solicitado es inválido o el archivo de inicio ya contiene la prueba.')
    argumentos = original.rstrip(b'\r\n') + b'\r\n-perf_spec_ps5_' + perfil.encode('ascii') + b'\r\n'
    return argumentos + b'-dump-settings\r\n' if volcar else argumentos


def _archivos(trial):
    # app0 contiene enlaces al juego. Sólo considerar archivos directos privados.
    archivos = set()
    def listar(carpeta, descender=False):
        if carpeta.resolve() != carpeta or not carpeta.is_dir():
            return
        for ruta in carpeta.iterdir():
            info = ruta.lstat()
            if getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                continue
            if descender and stat.S_ISDIR(info.st_mode):
                listar(ruta, True)
            elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                archivos.add(ruta.relative_to(trial).as_posix())
    listar(trial/'app0')
    listar(trial/'runtime')
    for directorio in ('_TempData', '_DownloadData'):
        listar(trial/'runtime'/directorio, True)
    for nombre in ('juego.log', 'motor.log'):
        ruta = trial/nombre
        if ruta.is_file() and ruta.resolve() == ruta and ruta.stat().st_nlink == 1:
            archivos.add(nombre)
    return archivos


def preparar_inventario(trial, perfil):
    with (trial/INVENTARIO).open('x', encoding='utf-8') as out:
        json.dump({'solicitado': perfil, 'anteriores': sorted(_archivos(trial))}, out)


def _nuevos(trial):
    origen = json.loads((trial/INVENTARIO).read_text(encoding='utf-8'))
    return _archivos(trial).difference(origen['anteriores'])


def valores_revisables(texto):
    """Sólo filtra un fragmento para revisión; nunca acredita su procedencia."""
    filas = texto.strip().splitlines()
    if not filas or not re.fullmatch(r'\s*\[?(effective|resolved|active|current) settings\]?:?\s*',
                                      filas[0], re.I):
        return None
    if any(re.search(r'^\s*(?:#|//|%file)|--?perf_spec|\b(?:argv|echo|default|example)\b', f, re.I)
           for f in filas):
        return None
    perfiles = re.findall(r'^\s*Shared\.PerfSpec\s*=\s*(kPS5_30|kPS5_60X)\s*$', texto, re.M)
    overrides = re.findall(r'^\s*Shared\.OverridePerfSpec\s*=\s*(true|false)\s*$', texto, re.M)
    if (len(perfiles) != 1 or len(overrides) != 1 or
            len(re.findall(r'\b(?:Override)?PerfSpec\b', texto, re.I)) != 2):
        return None
    return {'perfil_observado': perfiles[0], 'override': overrides[0] == 'true'}


def revisar(trial, fuente, inicio, fin):
    if fuente not in _nuevos(trial):
        raise ValueError('Se requiere una salida nueva de este arranque privado.')
    if inicio < 1 or not inicio <= fin < inicio + 100:
        raise ValueError('Selecciona desde la cabecera del estado efectivo hasta ambos valores, en hasta 100 líneas.')
    ruta = trial/fuente
    fragmento = bytearray()
    with ruta.open('rb') as entrada:
        for numero in range(1, fin+1):
            linea = entrada.readline(32769)
            if not linea or len(linea) > 32768:
                raise ValueError('El archivo no contiene líneas de texto válidas hasta la selección.')
            if numero >= inicio:
                fragmento.extend(linea)
                if len(fragmento) > 32768:
                    raise ValueError('El fragmento seleccionado supera los 32 KiB.')
    datos = valores_revisables(fragmento.decode('utf-8-sig', errors='replace'))
    if datos is None:
        raise ValueError('Formato sin validar, declaración, eco o valores ambiguos. El diagnóstico queda inconcluso.')
    return dict(datos, fuente=fuente, linea_inicial=inicio, linea_final=fin,
                sha256_fragmento=hashlib.sha256(fragmento).hexdigest())


def revision_vigente(trial):
    ruta = trial/REVISION
    if not ruta.is_file():
        return None
    try:
        rev = json.loads(ruta.read_text(encoding='utf-8'))
        actual = revisar(trial, rev['fuente'], rev['linea_inicial'], rev['linea_final'])
        return rev if actual == rev else None
    except (OSError, KeyError, TypeError, ValueError):
        return None


def controlador_diagnostico(code, base):
    corte = 'def patch(im,region):'
    cierre = 'finally:\n if event.WaitForSingleObject(hp,0)==258:'
    if code.count(corte) != 1 or code.count(cierre) != 1:
        raise ValueError('El controlador privado cambió; revisar sus puntos de arranque y cierre.')
    prefijo, resto = code.split(corte)
    limpieza = resto[resto.index(cierre):]
    nuevo = prefijo + f"""sys.path.insert(0, {str(base)!r})
from diagnostico_perfil import observar
try:
 observar(trial,captures,lambda: event.WaitForSingleObject(hp,0)==258)
""" + limpieza
    compile(nuevo, '<controlador privado>', 'exec')
    return nuevo


def observar(trial, capturas, activo):
    from inicio_campana import _pantalla_menu, _siguiente_fotograma
    limite = time.monotonic() + LIMITE_SEGUNDOS
    anterior = None
    fin = 'tiempo agotado'
    while time.monotonic() < limite:
        if revision_vigente(trial):
            fin = 'valores revisados'
            break
        if not activo():
            fin = 'proceso cerrado'
            break
        captura = _siguiente_fotograma(capturas, anterior)
        if captura:
            anterior, imagen = captura
            pantalla = _pantalla_menu(imagen)
            if pantalla:
                imagen.save(trial/'perfil-menu.png')
                fin = pantalla
                break
        time.sleep(.5)
    (trial/'perfil-fin.txt').write_text(fin, encoding='utf-8')


def guardar_json(ruta, datos):
    with NamedTemporaryFile(mode='w', dir=ruta.parent, delete=False, encoding='utf-8') as salida:
        salida.write(json.dumps(datos, ensure_ascii=False, indent=2)+'\n')
    Path(salida.name).replace(ruta)


def finalizar(trial):
    # Tras el cierre se incluyen archivos y líneas volcados al salir.
    marca = trial/'perfil-fin.txt'
    fin = marca.read_text(encoding='utf-8') if marca.is_file() else 'fallo del controlador'
    origen = json.loads((trial/INVENTARIO).read_text(encoding='utf-8'))
    esperado = {'30': 'kPS5_30', '60': 'kPS5_60X'}[origen['solicitado']]
    while True:
        revision = revision_vigente(trial)
        coincide = (revision['override'] and revision['perfil_observado'] == esperado) if revision else None
        resultado = {'solicitado': origen['solicitado'], 'fin': fin, 'archivos_nuevos': sorted(_nuevos(trial)),
                     'estado': 'revisado manualmente' if revision else 'inconcluso', 'revision': revision,
                     'coincide_con_solicitado': coincide}
        guardar_json(trial/RESULTADO, resultado)
        if revision == revision_vigente(trial):
            return resultado


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Registra una revisión humana de un volcado privado de ajustes.')
    parser.add_argument('ensayo', type=Path)
    parser.add_argument('fuente', help='Ruta relativa del archivo nuevo, con barras /')
    parser.add_argument('inicio', type=int, help='Línea de la cabecera que identifica el estado efectivo')
    parser.add_argument('fin', type=int)
    parser.add_argument('--confirme-estado-efectivo', action='store_true', required=True,
                        help='He revisado el contexto y comprobado que es el estado efectivo de este proceso.')
    args = parser.parse_args()
    trial = args.ensayo.resolve(strict=True)
    if trial.parent != Path(__file__).resolve().parent.parent or not (trial/INVENTARIO).is_file():
        parser.error('Se requiere el directorio de este ensayo privado del laboratorio instalado.')
    try:
        revision = revisar(trial, args.fuente, args.inicio, args.fin)
        guardar_json(trial/REVISION, revision)
        if (trial/RESULTADO).exists():
            finalizar(trial)
        print('Revisión registrada:', revision['perfil_observado'], 'override', revision['override'])
    except (OSError, ValueError) as error:
        parser.exit(1, str(error)+'\n')
