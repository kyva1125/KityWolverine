"""Selecciona un guardado privado para el siguiente ensayo y conserva su procedencia.

El llamador copia el directorio devuelto por origen_para_ensayo en el nuevo runtime.
Registrar requiere transcribir el título de la misión y el objetivo visibles en una
captura de pausa del ensayo terminado. El manifiesto preserva las huellas del
guardado completo y de esa imagen.
"""
import argparse
import csv
import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path


FRANK = Path(__file__).resolve().parent.parent
BASE = FRANK / 'prueba-lecturas-154306/partida-inicial'
AUTO = Path('i38-slot1-game-autosave')
MANIFIESTO = 'checkpoint-campana.json'
SHA_BASE = 'a6b904be098cc97e66137a0355d7fad15f61818fcf97fd41f1789eec9a586762'


def _sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _ensayo(path):
    trial = Path(path).resolve(strict=True)
    if trial.parent != FRANK or not trial.name.startswith('estabilidad-5-'):
        raise ValueError('Se requiere un ensayo privado de Wolverine')
    return trial


def _guardar_json(path, datos):
    temporal = tempfile.NamedTemporaryFile(mode='w', dir=path.parent, encoding='utf-8', delete=False)
    try:
        with temporal:
            json.dump(datos, temporal, ensure_ascii=False, indent=2)
            temporal.write('\n')
        os.link(temporal.name, path)
    finally:
        Path(temporal.name).unlink(missing_ok=True)


def _resumen(raiz):
    raiz = Path(raiz)
    if raiz.resolve(strict=True) != raiz:
        raise ValueError('El guardado debe ser propio del ensayo')
    archivos = {}
    for p in sorted(raiz.rglob('*')):
        if p.resolve(strict=True) != p:
            raise ValueError('El guardado contiene un enlace')
        if p.is_file():
            archivos[p.relative_to(raiz).as_posix()] = _sha(p)
    param = (raiz / AUTO / 'sce_sys/param.bin').read_bytes()
    if len(param) != 1328:
        raise ValueError('Tamaño inesperado en SaveDataParam')
    titulo, objetivo = (param[ini:ini + 128].split(b'\0', 1)[0].decode('utf-8')
                        for ini in (0, 128))
    return {'titulo': titulo, 'objetivo': objetivo, 'archivos': archivos,
            'sha_autoguardado': archivos[(AUTO / 'game.save').as_posix()]}


def _foto_verificada(trial, nombre):
    if not nombre.startswith('canon-') or Path(nombre).name != nombre or not nombre.endswith('.png'):
        raise ValueError('Se requiere el nombre de una captura del recorrido del cañón')
    foto = trial / nombre
    if foto.resolve(strict=True) != foto or not foto.is_file():
        raise ValueError('La captura debe estar en el ensayo privado')
    with (trial / 'canon-observaciones.csv').open(encoding='utf-8', newline='') as archivo:
        filas = [r for r in csv.DictReader(archivo) if r['imagen'] == foto.stem and r['estado_visual'] == 'pausa']
    if len(filas) != 1:
        raise ValueError('La captura debe tener una observación de pausa con QPC')
    return {'nombre': nombre, 'qpc_s': float(filas[0]['qpc_observacion_s']), 'sha256': _sha(foto)}


def _validar_manifiesto(ruta):
    ruta = Path(ruta).resolve(strict=True)
    trial = _ensayo(ruta.parent)
    if ruta.name != MANIFIESTO:
        raise ValueError('Se requiere un manifiesto de checkpoint')
    datos = json.loads(ruta.read_text(encoding='utf-8'))
    guardado = trial / 'runtime/_SaveData/PPSA03671'
    if datos['ensayo'] != trial.name or datos['guardado'] != _resumen(guardado):
        raise ValueError('El guardado ya no coincide con el manifiesto')
    if datos['foto'] != _foto_verificada(trial, datos['foto']['nombre']):
        raise ValueError('La evidencia de pausa cambió')
    return guardado, datos


def origen_para_ensayo(trial, manifiesto=None):
    """Llamar antes de copiar el guardado. La opción predeterminada usa la referencia."""
    trial = _ensayo(trial)
    if manifiesto is None:
        origen = BASE
        resumen = _resumen(origen)
        if resumen['sha_autoguardado'] != SHA_BASE:
            raise ValueError('La partida inicial cambió')
        padre = None
    else:
        origen, datos = _validar_manifiesto(manifiesto)
        resumen = datos['guardado']
        padre = datos['ensayo']
    _guardar_json(trial / 'origen-guardado.json', {'ensayo_previo': padre, 'guardado': resumen})
    return origen, resumen['sha_autoguardado']


def verificar_copia_privada(trial):
    trial = _ensayo(trial)
    origen = json.loads((trial / 'origen-guardado.json').read_text(encoding='utf-8'))
    if _resumen(trial / 'runtime/_SaveData/PPSA03671') != origen['guardado']:
        raise ValueError('La copia inicial del ensayo difiere del guardado seleccionado')
    return origen['guardado']['sha_autoguardado']


def registrar(trial, imagen, mision, objetivo):
    trial = _ensayo(trial)
    if not json.loads((trial / 'resultado.json').read_text(encoding='utf-8'))['complete']:
        raise ValueError('La medición del ensayo aún no finalizó')
    foto = _foto_verificada(trial, imagen)
    guardado = _resumen(trial / 'runtime/_SaveData/PPSA03671')
    # El menú de pausa muestra la misión sin el prefijo de la ranura y el tipo.
    if guardado['titulo'] != 'Slot 1 [Auto] ' + mision or guardado['objetivo'] != objetivo:
        raise ValueError('La misión o el objetivo de la captura difieren de los metadatos del guardado')
    origen = json.loads((trial / 'origen-guardado.json').read_text(encoding='utf-8'))
    previo = origen['guardado']
    if guardado['sha_autoguardado'] == previo['sha_autoguardado']:
        raise ValueError('El autoguardado sigue idéntico al de partida')
    _guardar_json(trial / MANIFIESTO, {
        'ensayo': trial.name, 'registrado_utc': datetime.now(timezone.utc).isoformat(),
        'origen': origen['ensayo_previo'], 'sha_origen': previo['sha_autoguardado'],
        'cambio_objetivo': (guardado['titulo'], guardado['objetivo']) != (previo['titulo'], previo['objetivo']),
        'guardado': guardado, 'foto': foto,
    })
    return trial / MANIFIESTO


def ultimo_verificado():
    """La fecha indica cuándo se revisó la captura. Varias ramas pueden compartir objetivo."""
    rutas = sorted(FRANK.glob('estabilidad-5-*/' + MANIFIESTO))
    if not rutas:
        raise FileNotFoundError('Aún no hay checkpoints con evidencia de pausa verificada')
    ultimo = max(rutas, key=lambda ruta: json.loads(ruta.read_text(encoding='utf-8'))['registrado_utc'])
    _validar_manifiesto(ultimo)
    return ultimo


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    acciones = parser.add_subparsers(dest='accion', required=True)
    registro = acciones.add_parser('registrar')
    registro.add_argument('ensayo', type=Path)
    registro.add_argument('imagen')
    registro.add_argument('--mision', required=True)
    registro.add_argument('--objetivo', required=True)
    acciones.add_parser('ultimo')
    args = parser.parse_args()
    print(registrar(args.ensayo, args.imagen, args.mision, args.objetivo) if args.accion == 'registrar'
          else ultimo_verificado())
