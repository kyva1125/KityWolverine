"""Observa el inicio de Wolverine en inglés desde un runtime privado con ranuras vacías."""
import io
import hashlib
import json
import re
import secrets
import shutil
import subprocess
import time
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter, ImageOps

from recorrido_canon_aa import ESTADOS_JUGABLES, _reconocer, _referencias


ROOT = Path(__file__).resolve().parent.parent
LECTOR = 'SCREEN READER / CIRCLE KEEP ENABLED'
CONFIGURACION = 'INITIAL SETUP / NEW GAME / START A NEW GAME'
SENALES_CONFIGURACION = ((32, 26, 151, 51), (26, 54, 156, 80), (507, 70, 586, 86),
                         (731, 422, 796, 445))
SENALES_LECTOR = (
    (258, 156, 348, 176),  # SCREEN READER
    (257, 191, 466, 211),  # The Screen Reader for this title is Enabled by default.
    (401, 273, 462, 292), (403, 274, 421, 291),  # X TURN OFF y su icono
    (467, 273, 543, 292), (468, 274, 485, 291),  # Círculo KEEP ENABLED y su icono
)


def _ensayo(trial):
    trial = Path(trial).resolve(strict=True)
    if trial.parent != ROOT or not trial.name.startswith('estabilidad-5-'):
        raise ValueError('Se requiere un ensayo privado')
    return trial


def preparar_ranura_nueva(trial):
    trial = _ensayo(trial)
    saves = trial / 'runtime/_SaveData'
    if saves.resolve() != saves or (trial / 'proceso.txt').exists():
        raise ValueError('Se necesita un runtime privado que todavía no haya arrancado')
    target = saves / 'PPSA03671'
    if saves.exists() and any(p != target for p in saves.iterdir()):
        raise ValueError('El runtime ya contiene datos guardados')
    if target.resolve() != target or (target.exists() and any(target.iterdir())):
        raise ValueError('La carpeta de guardados del título debe estar vacía')
    target.mkdir(parents=True, exist_ok=True)
    with (trial / 'inicio-campana-origen.json').open('x', encoding='utf-8') as f:
        json.dump({'ensayo': trial.name, 'ranuras_guardadas': 0, 'qpc_s': time.perf_counter()}, f)
    return target


def _trazos(gris, box):
    texto = gris.crop(box)
    pix = np.asarray(texto, dtype=np.float32) - np.asarray(texto.filter(ImageFilter.GaussianBlur(1.8)), dtype=np.float32)
    vec = pix[1:-1, 1:-1].ravel()
    vec -= vec.mean()
    return vec / max(1.0, float(np.linalg.norm(vec)))


@lru_cache(maxsize=1)
def _plantillas():
    with Image.open(ROOT / 'prueba-retencion-081444/actual.png') as im:
        titulo = im.convert('L').resize((800, 450))
    with Image.open(ROOT / 'control-1080-220413/menu-ranura-2.png') as im:
        slots = im.convert('L').resize((800, 450))
    return (_trazos(titulo, (56, 71, 321, 138)), _trazos(titulo, (150, 164, 226, 179)),
            _trazos(slots, (50, 15, 175, 36)), _trazos(slots, (53, 131, 113, 159)),
            _trazos(slots, (53, 108, 97, 122)))


@lru_cache(maxsize=1)
def _plantilla_lector():
    foto = ROOT / 'estabilidad-5-local-sin-reloj-inicio-campana-20261205-162839/inicio-campana-revision-01.png'
    if not foto.is_file():
        return ()
    with foto.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != 'b9aceb679c7dccb9e94d01b89358fe28246d9886363fcfd7219dcb749b3c1ed8':
            return ()
    with Image.open(foto) as raw:
        gris = raw.convert('L').resize((800, 450))
    return tuple(_trazos(gris, box) for box in SENALES_LECTOR)


@lru_cache(maxsize=1)
def _plantilla_configuracion():
    foto = ROOT / 'estabilidad-5-bin-a1ed545d8bb1-inicio-campana-20261208-083623/inicio-campana-revision-02.png'
    if not foto.is_file():
        return ()
    with foto.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != '158bb6acdf8c78f997391e31e5aed15ca23fe041195f0f51f13995a472f8d115':
            return ()
    with Image.open(foto) as im:
        gris = im.convert('L').resize((800, 450))
    return tuple(_trazos(gris, box) for box in SENALES_CONFIGURACION)


def _pantalla_menu(im):
    rgb = im.convert('RGB').resize((800, 450))
    gris = rgb.convert('L')
    configuracion = _plantilla_configuracion()
    if configuracion and all(ref @ _trazos(gris, box) >= .94
                             for ref, box in zip(configuracion, SENALES_CONFIGURACION)):
        return CONFIGURACION
    lector = _plantilla_lector()
    if lector and all(ref @ _trazos(gris, box) >= .94 for ref, box in zip(lector, SENALES_LECTOR)):
        return LECTOR
    logo, pulsar_x, slots, empty, new_game = _plantillas()
    if min(logo @ _trazos(gris, (56, 71, 321, 138)), pulsar_x @ _trazos(gris, (150, 164, 226, 179))) >= .84:
        return 'PRESS X TO START'
    if slots @ _trazos(gris, (50, 15, 175, 36)) < .84:
        return None
    # Los textos se desplazan 59 o 60 píxeles entre filas. La raya ámbar
    # horizontal identifica qué ranura está seleccionada.
    color = np.asarray(rgb, dtype=np.float32)
    lineas = []
    for y in (63, 122, 182, 241, 300, 360):
        banda = color[y - 1:y + 2, 52:210]
        lineas.append(float(np.median(banda[:, :, 0] - banda[:, :, 2], axis=1).max()))
    for dy in (59, 60):
        vacia = empty @ _trazos(gris, (53, 131 - dy, 113, 159 - dy))
        nueva = new_game @ _trazos(gris, (53, 108 - dy, 97, 122 - dy))
        if min(vacia, nueva) >= .80 and lineas[0] >= max(50, max(lineas[1:]) + 30):
            return 'SELECT SAVE SLOT / NEW GAME 1 / EMPTY'
    return 'SELECT SAVE SLOT'


def _leer_texto(im, exe, box, psm):
    w, h = box[2] - box[0], box[3] - box[1]
    crop = ImageOps.autocontrast(im.crop(box).convert('L').resize((w * 3, h * 3)))
    stream = io.BytesIO()
    crop.save(stream, 'PNG')
    result = subprocess.run([exe, 'stdin', 'stdout', '-l', 'eng', '--psm', str(psm)],
                            input=stream.getvalue(), capture_output=True, timeout=4,
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    return result.stdout.decode(errors='replace').strip() if result.returncode == 0 else ''


def _estado_texto(cabecera, pie):
    lineas = {re.sub('[^A-Z]', '', l.upper()) for l in cabecera.splitlines()}
    ayuda = re.sub('[^A-Z]', '', pie.upper())
    if 'SKIPCINEMATIC' in lineas and lineas & {'GAMEPAUSED', 'RESUME'}:
        return 'GAME PAUSED / SKIP CINEMATIC'
    if re.search(r'(HOLD|PRESS)[A-Z]{0,6}TOSKIPCINEMATIC', ayuda):
        return 'SKIP CINEMATIC'
    for letra, titulo in [('DIFFICULTY', 'DIFFICULTY'), ('SELECTDIFFICULTY', 'SELECT DIFFICULTY'),
                          ('ACCESSIBILITY', 'ACCESSIBILITY'), ('LANGUAGE', 'LANGUAGE'),
                          ('BRIGHTNESS', 'BRIGHTNESS')]:
        if letra in lineas:
            return titulo
    if 'NEWGAME' in lineas:
        if (lineas & {'STARTGAME', 'STARTNEWGAME', 'BEGINGAME', 'BEGINNEWGAME'} and
                re.search(r'(START|BEGIN)(A|THE)?NEWGAME', ayuda)):
            return 'NEW GAME / START GAME'
        return 'NEW GAME'
    return None


def _siguiente_fotograma(captures, previo):
    files = list(captures.glob('frame_*.bmp'))
    orden = sorted(files, key=lambda path: path.stat().st_mtime_ns)
    if not orden or orden[-1] == previo:
        return None
    try:
        with Image.open(orden[-1]) as raw:
            image = raw.convert('RGB')
    except (ValueError, OSError):
        return None
    for antigua in orden[:-2]:
        antigua.unlink(missing_ok=True)
    return orden[-1], image


def _misma_pantalla(primera, actual):
    # El promedio por recuadro detecta también un cambio en la selección local.
    a, b = (np.asarray(im.resize((400, 224)), dtype=np.int16) for im in (primera, actual))
    delta = np.abs(a - b).reshape(28, 8, 50, 8, 3)
    return bool(delta.mean() <= 2.5 and delta.mean(axis=(1, 3, 4)).max() <= 12)


def observar_inicio_campana(trial, captures, game_key, alive):
    """game_key pulsa y suelta X (j) o Círculo (l) en la ventana del PID privado."""
    trial = _ensayo(trial)
    captures = Path(captures).resolve(strict=True)
    marca = json.loads((trial / 'inicio-campana-origen.json').read_text(encoding='utf-8'))
    if (captures != trial / 'imagenes' or marca['ensayo'] != trial.name or marca['ranuras_guardadas'] != 0
            or not (trial / 'proceso.txt').is_file()):
        raise ValueError('Falta el origen vacío de la sesión privada')
    refs = _referencias(ROOT)
    exe = shutil.which('tesseract') or r'C:\Program Files\Tesseract-OCR\tesseract.exe'
    if not Path(exe).is_file():
        exe = None
    t0 = time.perf_counter()
    limite = t0 + 540
    cambio_antes_de = t0 + 300
    fase, previo, anterior, consecutivos = 'titulo', None, None, 0
    hitos, ultima, textos = [], None, {'cabecera': '', 'pie': ''}
    postentrada = False
    configuracion_aceptada = False
    secuencia = []
    desconocida_desde = None
    muestra_pendiente = 0
    tomas_pendientes = 0
    revisiones = []
    primer_tramo = None
    reanudo_cine = False
    foto_pausa = None

    def evidencia(etiqueta, tick, im):
        n = len(hitos) + 1
        nombre = f'inicio-campana-{n:02d}.png'
        im.save(trial / nombre)
        hitos.append({'etiqueta': etiqueta, 'qpc_s': tick, 'imagen': nombre})

    def terminar(estado):
        tick = time.perf_counter()
        if ultima:
            image, observado = ultima
            image.save(trial / 'inicio-campana-final.png')
            foto = 'inicio-campana-final.png'
        else:
            observado, foto = None, None
        resultado = {'estado': estado, 'fase': fase, 'inicio_qpc_s': t0, 'fin_qpc_s': tick,
                     'utc': datetime.now(timezone.utc).isoformat(), 'evidencia': foto,
                     'evidencia_qpc_s': observado, 'hitos': hitos, 'texto_leido': textos,
                     'ocr_disponible': bool(exe), 'revisiones': revisiones, 'primer_tramo': primer_tramo}
        with (trial / 'inicio-campana-resultado.json').open('x', encoding='utf-8') as f:
            json.dump(resultado, f, ensure_ascii=False, indent=2)
        return resultado

    def revisar(motivo):
        nonlocal ultima, previo, consecutivos, anterior, cambio_antes_de, desconocida_desde
        original, qpc = ultima
        conservar_lector = motivo == LECTOR and not postentrada and fase in ('titulo', 'ranura')
        boton = 'CIRCULO' if conservar_lector else 'X'
        prefijo = f'inicio-campana-revision-{len(revisiones) + 1:02d}'
        foto = trial / (prefijo + '.png')
        original.save(foto)
        with foto.open('rb') as f:
            sha = hashlib.file_digest(f, 'sha256').hexdigest()
        plazo = min(limite, time.perf_counter() + 45)
        solicitud = {'id': secrets.token_hex(12), 'motivo': motivo, 'imagen': foto.name, 'sha256': sha,
                     'qpc_s': qpc, 'vence_qpc_s': plazo, 'respuesta': prefijo + '-respuesta.json',
                     'accion_disponible': boton,
                     'criterio': ('Conservar el lector activado mediante Círculo KEEP ENABLED.'
                                  if conservar_lector else
                                  'Confirmar sólo si X activa la opción predeterminada visible para continuar.')}
        with (trial / (prefijo + '.json')).open('x', encoding='utf-8') as f:
            json.dump(solicitud, f, ensure_ascii=False, indent=2)
        registro = {**solicitud, 'estado': 'sin_confirmacion'}
        revisiones.append(registro)
        print('Revisión disponible:', trial / (prefijo + '.json'), flush=True)
        respuesta = trial / solicitud['respuesta']
        autorizado = conservar_lector
        registro['autorizacion'] = 'predeterminado_lector_verificado' if conservar_lector else 'revision_manual'
        while time.perf_counter() < plazo and alive():
            time.sleep(.2)
            if not autorizado and respuesta.is_file() and respuesta.resolve() == respuesta:
                try:
                    # El límite de tamaño también descarta documentos inesperados.
                    aprobacion = (json.loads(respuesta.read_text(encoding='utf-8-sig'))
                                  if respuesta.stat().st_size <= 512 else None)
                except (ValueError, OSError):
                    aprobacion = None
                autorizado = aprobacion == {'id': solicitud['id'], 'sha256': sha, 'accion': 'X'}
            nueva = _siguiente_fotograma(captures, previo)
            if nueva is None:
                continue
            previo, image = nueva
            tick = time.perf_counter()
            ultima = (image, tick)
            if not autorizado:
                continue
            if not _misma_pantalla(original, image) or (conservar_lector and _pantalla_menu(image) != LECTOR):
                registro['estado'] = 'imagen_distinta'
                evidencia('PANTALLA DISTINTA A LA REVISADA', tick, image)
                return False
            if tick >= plazo:
                return False
            registro['qpc_entrada'] = tick
            registro['boton_confirmado'] = boton
            if boton == 'X':
                registro['qpc_entrada_x'] = tick
            game_key('l' if conservar_lector else 'j')
            registro['estado'] = boton + '_enviado'
            cambio_antes_de = min(limite, tick + 120)
            desconocida_desde, anterior, consecutivos = None, None, 0
            return True
        return False

    def revisar_cinematica(muestras):
        # El periodo ya transcurrió bajo observación pasiva. Su confirmación no envía teclas.
        nonlocal primer_tramo
        prefijo = f'inicio-campana-revision-{len(revisiones) + 1:02d}'
        fotos = []
        for i, (image, tick) in enumerate(muestras):
            foto = trial / f'{prefijo}-muestra-{i + 1}.png'
            image.save(foto)
            with foto.open('rb') as f:
                fotos.append({'imagen': foto.name, 'qpc_s': tick,
                              'sha256': hashlib.file_digest(f, 'sha256').hexdigest()})
        huella = hashlib.sha256(json.dumps(fotos, sort_keys=True).encode()).hexdigest()
        plazo = min(limite, time.perf_counter() + 45)
        solicitud = {'id': secrets.token_hex(12), 'motivo': 'intervalo_pasivo_tras_nueva_partida',
                     'accion_disponible': 'CONFIRMAR_CINEMATICA', 'otra_accion_pasiva': 'SEGUIR_OBSERVANDO',
                     'muestras': fotos, 'sha256': huella,
                     'qpc_s': fotos[-1]['qpc_s'], 'vence_qpc_s': plazo,
                     'respuesta': prefijo + '-respuesta.json',
                     'criterio': 'Confirmar sólo una secuencia narrativa coherente en las tres imágenes. Ninguna acción envía teclas.'}
        with (trial / (prefijo + '.json')).open('x', encoding='utf-8') as f:
            json.dump(solicitud, f, ensure_ascii=False, indent=2)
        registro = {**solicitud, 'estado': 'sin_confirmacion'}
        revisiones.append(registro)
        print('Revisión pasiva disponible:', trial / (prefijo + '.json'), flush=True)
        respuesta = trial / solicitud['respuesta']
        while time.perf_counter() < plazo and alive():
            if respuesta.resolve() == respuesta and respuesta.is_file() and respuesta.stat().st_size <= 512:
                try:
                    decision = json.loads(respuesta.read_text(encoding='utf-8-sig'))
                except (OSError, ValueError):
                    decision = {}
                if decision == {'id': solicitud['id'], 'sha256': huella, 'accion': 'SEGUIR_OBSERVANDO'}:
                    registro['estado'] = 'continuar_observacion_sin_entrada'
                    return False
                if decision == {'id': solicitud['id'], 'sha256': huella, 'accion': 'CONFIRMAR_CINEMATICA'}:
                    inicio, fin = fotos[0]['qpc_s'], fotos[-1]['qpc_s']
                    primer_tramo = {'inicio_qpc_s': inicio, 'fin_qpc_s': fin,
                                    'duracion_s': fin - inicio, 'origen': 'cinematica_inicial_verificada',
                                    'entrada': 'pasiva', 'completo_30s': fin - inicio >= 30,
                                    'tiempos': 'presentaciones.csv', 'capturas_activas': True,
                                    'imagen_final': fotos[-1]['imagen'], 'muestras': fotos}
                    registro['estado'] = 'cinematica_verificada_sin_entrada'
                    return True
            time.sleep(.2)
        return False

    def medir_primer_tramo(origen):
        nonlocal ultima, previo, primer_tramo
        parked = trial / 'pausa-capturas-inicio-campana'
        captures.rename(parked)
        try:
            inicio = time.perf_counter()
            fin_previsto = min(limite, inicio + 30)
            while alive() and time.perf_counter() < fin_previsto:
                time.sleep(min(.2, max(0, fin_previsto - time.perf_counter())))
            fin = time.perf_counter()
            primer_tramo = {'inicio_qpc_s': inicio, 'fin_qpc_s': fin, 'duracion_s': fin - inicio,
                            'origen': origen, 'entrada': 'pasiva', 'completo_30s': fin >= inicio + 30,
                            'tiempos': 'presentaciones.csv', 'imagen_final': None}
        finally:
            parked.rename(captures)
        espera = min(limite, fin + 15)
        while time.perf_counter() < espera and alive():
            nueva = _siguiente_fotograma(captures, previo)
            if nueva:
                previo, image = nueva
                ultima = (image, time.perf_counter())
                evidencia('FIN DEL INTERVALO PASIVO', ultima[1], image)
                primer_tramo['imagen_final'] = hitos[-1]['imagen']
                break
            time.sleep(.2)

    while time.perf_counter() < min(limite, cambio_antes_de):
        if not alive():
            return terminar('proceso_terminado')
        time.sleep(.25)
        nueva = _siguiente_fotograma(captures, previo)
        if nueva is None:
            continue
        p, image = nueva
        tick = time.perf_counter()
        previo, ultima = p, (image, tick)
        etiqueta = _pantalla_menu(image)
        if postentrada and etiqueta is None:
            visual, _ = _reconocer(image, refs)
            if visual in ESTADOS_JUGABLES:
                etiqueta = 'HUD / ' + visual
        if etiqueta is None and (fase != 'titulo' or tick - t0 >= 20) and exe:
            small = image.resize((800, 450))
            try:
                cabecera = _leer_texto(small, exe, (42, 12, 333, 277), 6)
                pie = _leer_texto(small, exe, (42, 348, 393, 378), 6)
                textos = {'qpc_s': tick, 'cabecera': cabecera, 'pie': pie}
                etiqueta = _estado_texto(cabecera, pie)
            except (OSError, subprocess.TimeoutExpired):
                textos = {'cabecera': '', 'pie': ''}
        consecutivos = consecutivos + 1 if etiqueta == anterior else 1
        anterior = etiqueta
        if etiqueta is None:
            if postentrada and configuracion_aceptada and not reanudo_cine:
                # Las capturas llegan cada ~8 s. Cubrir inicio, punto intermedio y final
                # conserva un intervalo medible aunque el subtítulo desaparezca entre fotos.
                if secuencia and tick - secuencia[-1][1] > 27:
                    secuencia = []
                if not secuencia or tick - secuencia[-1][1] >= 15:
                    secuencia.append((image, tick))
                if len(secuencia) == 3:
                    visibles = [np.asarray(im.convert('L').resize((120, 68))) for im, _ in secuencia]
                    con_escena = sum(np.count_nonzero(im > 24) > im.size * .25 for im in visibles) >= 2
                    cambia = any(not _misma_pantalla(secuencia[0][0], im) for im, _ in secuencia[1:])
                    if con_escena and cambia:
                        if revisar_cinematica(secuencia):
                            return terminar('cinematica_inicial_verificada_visualmente')
                        desconocida_desde = None
                    secuencia = []
            if postentrada and tomas_pendientes < 3 and tick >= muestra_pendiente:
                evidencia('IMAGEN TRAS ELEGIR NUEVA PARTIDA, PENDIENTE DE IDENTIFICAR', tick, image)
                tomas_pendientes += 1
                muestra_pendiente = tick + 12
            if reanudo_cine and not _misma_pantalla(image, foto_pausa):
                evidencia('SALIDA DE LA PAUSA DE CINEMÁTICA, TRAMO POR IDENTIFICAR', tick, image)
                medir_primer_tramo('tramo_posterior_a_reanudar_cinematica')
                return terminar('salida_de_pausa_de_cinematica')
            if (fase != 'titulo' or tick - t0 >= 40 and image.convert('L').getextrema()[1] > 32) and desconocida_desde is None:
                desconocida_desde = tick
            if desconocida_desde is not None and tick - desconocida_desde >= 75:
                if not revisar('pantalla_desconocida'):
                    return terminar('pantalla_desconocida')
            continue
        secuencia = []
        desconocida_desde = None
        if consecutivos != 2:
            continue
        evidencia(etiqueta, tick, image)
        if etiqueta == CONFIGURACION:
            if configuracion_aceptada:
                continue
            if not revisar(etiqueta):
                return terminar('configuracion_inicial_pendiente')
            configuracion_aceptada = True
            if fase == 'ranura':
                postentrada = True
            continue
        if etiqueta == LECTOR:
            if (postentrada or fase not in ('titulo', 'ranura')
                    or any(r['estado'] == 'CIRCULO_enviado' for r in revisiones) or not revisar(LECTOR)):
                return terminar('lector_pendiente')
            continue
        if postentrada and etiqueta.startswith('HUD / '):
            medir_primer_tramo(etiqueta)
            return terminar('hud_jugable_verificado')
        if postentrada and etiqueta == 'SKIP CINEMATIC':
            medir_primer_tramo(etiqueta)
            return terminar('interfaz_de_cinematica_verificada')
        if etiqueta in ('NEW GAME', 'DIFFICULTY', 'SELECT DIFFICULTY', 'ACCESSIBILITY', 'LANGUAGE', 'BRIGHTNESS',
                        'GAME PAUSED / SKIP CINEMATIC'):
            if not revisar(etiqueta):
                return terminar('pantalla_de_configuracion_pendiente')
            if postentrada and etiqueta == 'GAME PAUSED / SKIP CINEMATIC':
                reanudo_cine, foto_pausa = True, image
            if etiqueta == 'NEW GAME':
                postentrada, fase = True, 'primer_tramo'
            continue
        if fase == 'titulo' and etiqueta == 'PRESS X TO START':
            fase = 'ranura'
            if configuracion_aceptada:
                postentrada = True
        elif fase in ('titulo', 'ranura') and etiqueta == 'SELECT SAVE SLOT / NEW GAME 1 / EMPTY':
            postentrada, fase = True, 'nueva_partida'
        elif fase in ('ranura', 'nueva_partida') and etiqueta == 'NEW GAME / START GAME':
            postentrada, fase = True, 'primer_tramo'
        else:
            continue
        hitos[-1]['qpc_entrada_x'] = time.perf_counter()
        game_key('j')
        cambio_antes_de = tick + (190 if configuracion_aceptada and postentrada else 120)
    return terminar('tiempo_agotado')
