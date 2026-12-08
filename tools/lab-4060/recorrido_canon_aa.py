"""Tramo privado de Back In Action a partir de una señal jugable reconocida.

El llamador proporciona el envío de teclas a la ventana de su PID y escritorio
de prueba. El objetivo posterior se comprueba leyendo la pantalla de pausa.
"""
import csv
import os
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path

import numpy as np
from PIL import Image


ESTADOS_JUGABLES = ('leap', 'shred', 'sprint', 'parry', 'salud')


def _recorte_normalizado(image, box):
    crop = image.crop(box)
    pixels = np.asarray(crop, dtype=np.float32).ravel().copy()
    pixels -= pixels.mean()
    return pixels / max(float(np.linalg.norm(pixels)), 1.0)


def _referencias(root):
    tutorial = (350, 292, 450, 324)
    ruta = 'estabilidad-5-precarga-leap-continuo-20261205-143202'
    parry = 'estabilidad-5-local-sin-reloj-precarga-leap-continuo-20261205-161038/canon-tras-bloque-1.png'
    fuentes = [
        ('pausa', (30, 20, 150, 49), 'prueba-copia-1080-161045/estado-final.png'),
        ('leap', tutorial, f'{ruta}/seguimiento-fin.png'),
        ('leap', tutorial, 'prueba-retencion-081444/cinematica-pausa.png'),
        ('shred', tutorial, f'{ruta}/shred.png'),
        ('sprint', tutorial, 'control-1080-220413/cpu-inicio.png'),
        ('sprint', tutorial, 'prueba-retencion-081444/sprint.png'),
        ('boton-l1', (378, 301, 398, 317), parry),
        ('texto-parry', (399, 301, 425, 317), parry),
        ('salud', (10, 14, 100, 36), f'{ruta}/seguimiento-fin.png'),
    ]
    refs = []
    for estado, box, archivo in fuentes:
        with Image.open(root / archivo) as image:
            small = image.convert('L').resize((800, 450))
        refs.append((estado, box, _recorte_normalizado(small, box)))
    return refs


def _reconocer(image, refs):
    small = image.convert('L').resize((800, 450))
    scores = {}
    for estado, box, ref in refs:
        corr = float(_recorte_normalizado(small, box) @ ref)
        scores[estado] = max(corr, scores.get(estado, -1.0))
    if scores['pausa'] >= 0.88:
        return 'pausa', scores['pausa']
    parry = min(scores['boton-l1'], scores['texto-parry'])
    if parry >= 0.90 and max(scores[e] for e in ('leap', 'shred', 'sprint')) < 0.88:
        return 'parry', parry
    # Un cartel parcialmente visible o contradictorio tampoco autoriza atacar por el HUD.
    if max(scores['boton-l1'], scores['texto-parry']) >= 0.84:
        return 'sin identificar', parry
    for estado in ('leap', 'shred', 'sprint', 'salud'):
        if scores[estado] >= 0.88:
            return estado, scores[estado]
    return 'sin identificar', max(scores.values())


def medir_defensa_canon(trial, captures, parked, key_event, alive):
    trial = Path(trial).resolve(strict=True)
    captures, parked = Path(captures), Path(parked)
    if (trial.parent != Path(__file__).resolve().parent.parent
            or not trial.name.startswith('estabilidad-5-')
            or Path(captures).resolve(strict=True) != trial / 'imagenes'
            or Path(parked).resolve() != trial / 'pausa-capturas' or parked.exists()):
        raise ValueError('Se requiere el directorio de capturas del ensayo privado')
    save = trial / 'runtime/_SaveData/PPSA03671'
    if not save.is_dir() or any(not p.resolve().is_relative_to(trial / 'runtime') for p in [save, *save.rglob('*')]):
        raise ValueError('El recorrido requiere un guardado privado en el runtime del ensayo')
    refs = _referencias(trial.parent)
    practicar_parry = os.environ.get('KYTY_LAB_REINTENTAR_PARRY') == '1'
    limite = time.perf_counter() + 120

    def esperar(segundos):
        fin = time.perf_counter() + segundos
        while True:
            ahora = time.perf_counter()
            if not alive():
                raise RuntimeError('El proceso privado terminó durante el tramo del cañón')
            if ahora >= limite:
                raise TimeoutError('Tiempo máximo del tramo del cañón')
            if ahora >= fin:
                return
            time.sleep(min(0.12, fin - ahora, limite - ahora))

    @contextmanager
    def sin_capturas():
        captures.rename(parked)
        try:
            yield
        finally:
            parked.rename(captures)

    def pulsar(teclas, duracion):
        with ExitStack() as sueltas:
            for tecla in teclas:
                key_event(tecla, True)
                sueltas.callback(key_event, tecla, False)
            esperar(duracion)

    def observar(nombre, observaciones, esperados=(), segundos=10, confirmar_inicio=False):
        previo = {p.name: p.stat().st_mtime_ns for p in captures.glob('frame_*.bmp')}
        fin = min(limite - 0.25, time.perf_counter() + segundos)
        ultima = None
        anterior = None
        archivo_anterior = None
        consecutivos = 0
        cambios = 0
        confirmado = False

        def guardar(etiqueta, muestra):
            tick, archivo, estado, score, image = muestra
            image.save(trial / (etiqueta + '.png'))
            observaciones.writerow((etiqueta, f'{tick:.9f}', archivo, estado, f'{score:.3f}'))

        while time.perf_counter() < fin:
            esperar(0.15)
            p = max(captures.glob('frame_*.bmp'), key=lambda p: p.stat().st_mtime_ns, default=None)
            if p is None:
                continue
            stamp = p.stat().st_mtime_ns
            if stamp <= previo.get(p.name, 0) or p.name == archivo_anterior:
                continue
            try:
                with Image.open(p) as raw:
                    image = raw.convert('RGB')
            except (ValueError, OSError):
                continue
            previo[p.name] = stamp
            archivo_anterior = p.name
            tick = time.perf_counter()
            estado, score = _reconocer(image, refs)
            ultima = (tick, p.name, estado, score, image)
            if estado != anterior:
                consecutivos = 0
                if confirmar_inicio:
                    cambios += 1
                    prefix = 'canon-espera' if nombre == 'canon-inicio' else nombre + '-cambio'
                    guardar(f'{prefix}-{cambios:02d}', ultima)
            consecutivos += 1
            anterior = estado
            coincide = estado in esperados if esperados else estado != 'sin identificar'
            if coincide and (estado == 'pausa' or consecutivos >= 2):
                confirmado = True
                break
        if ultima is None:
            raise RuntimeError('Falta un fotograma nuevo para ' + nombre)
        guardar(nombre, ultima)
        return ultima[2] if confirmado else 'sin identificar'

    # Sólo se envían teclas documentadas para esta misión. Entre bloques se
    # vuelve a observar el juego, porque morir puede devolver a un aviso previo.
    def atacar(estado):
        if estado == 'parry':
            # Q -> PAD_BUTTON_L1. El aviso indica la acción; el golpe puede llegar después.
            pulsar('q', 0.25)
            if practicar_parry:
                for hueco in (0.30, 0.48):
                    esperar(hueco)
                    pulsar('q', 0.25)
            return
        if estado == 'leap':
            pulsar('wi', 1.1)
            esperar(0.8)
        elif estado == 'sprint':
            pulsar('wc', 2.5)
            esperar(0.6)
        elif estado == 'salud':
            pulsar('wi', 0.75)
            esperar(0.7)
        for _ in range(8):
            pulsar('k', 0.35)
            esperar(0.45)
        esperar(0.7)

    with (trial / 'canon-observaciones.csv').open('x', newline='', buffering=1) as fotos, \
            (trial / 'canon-intervalos.csv').open('x', newline='', buffering=1) as ventanas:
        observaciones = csv.writer(fotos)
        observaciones.writerow(('imagen', 'qpc_observacion_s', 'bmp', 'estado_visual', 'correlacion'))
        intervalos = csv.writer(ventanas)
        columnas = ('bloque', 'estado_inicial', 'qpc_inicio_s', 'qpc_fin_s')
        intervalos.writerow(columnas + (('pulsaciones_L1',) if practicar_parry else ()))
        estado = observar('canon-inicio', observaciones, ESTADOS_JUGABLES, segundos=45, confirmar_inicio=True)
        if estado not in ESTADOS_JUGABLES:
            return 'En 45 s no se confirmó un aviso de combate o el HUD de salud en dos fotogramas nuevos.'
        intentos_parry = 0
        maximos_parry = 3 if practicar_parry else 1
        for bloque in range(1, 6):
            # Reservar tiempo para observar el resultado y la pausa antes del límite total.
            if limite - time.perf_counter() < 32:
                break
            if estado == 'parry' and intentos_parry >= maximos_parry:
                break
            with sin_capturas():
                inicio = time.perf_counter()
                atacar(estado)
                if estado == 'parry':
                    intentos_parry += 1
                fin = time.perf_counter()
                fila = (bloque, estado, f'{inicio:.9f}', f'{fin:.9f}')
                if practicar_parry:
                    fila += (3 if estado == 'parry' else 0,)
                intervalos.writerow(fila)
            # Cada BMP llega aproximadamente cada 8 s. Una transición intermedia puede
            # requerir tres fotos para confirmar el próximo aviso en dos imágenes sucesivas.
            estado = observar(f'canon-tras-bloque-{bloque}', observaciones,
                              segundos=27 if practicar_parry else 18,
                              confirmar_inicio=practicar_parry)
            if estado in ('pausa', 'sin identificar'):
                break
        if estado in ESTADOS_JUGABLES:
            pulsar('\r', 0.35)  # Enter corresponde a Options.
            observar('canon-objetivo-final', observaciones, ('pausa',))
        return 'Revisar las imágenes del tramo y el texto del objetivo antes de registrar progreso.'
