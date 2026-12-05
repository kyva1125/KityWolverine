"""Cruza intervalos privados QPC con las presentaciones reales de Wolverine."""
import argparse
import csv
import json
import math
import os
import tempfile
from bisect import bisect_left, bisect_right
from decimal import Decimal
from fractions import Fraction
from pathlib import Path


def _intervalos(trial):
    ruta = trial / 'canon-intervalos.csv'
    if ruta.is_file():
        with ruta.open(encoding='utf-8-sig', newline='') as f:
            for r in csv.DictReader(f):
                yield (f"cañón / bloque {r['bloque']} / {r['estado_inicial']}",
                       r['qpc_inicio_s'], r['qpc_fin_s'], {})
    ruta = trial / 'inicio-campana-resultado.json'
    if ruta.is_file():
        dato = json.loads(ruta.read_text(encoding='utf-8-sig'), parse_float=Decimal).get('primer_tramo')
        if dato:
            yield (dato['origen'], dato['inicio_qpc_s'], dato['fin_qpc_s'],
                   {'entrada': dato['entrada'], 'completo_30s': dato['completo_30s']})


def _traza(path):
    series, incidencias = [], []
    anterior = None
    with path.open(encoding='utf-8-sig', newline='') as f:
        for linea, r in enumerate(csv.DictReader(f), 2):
            try:
                frame, tick, hz = (int(r[k]) for k in ('frame', 'ticks', 'frequency'))
                if hz <= 0 or frame < 0 or tick < 0:
                    raise ValueError
            except (KeyError, TypeError, ValueError):
                incidencias.append({'linea': linea, 'motivos': ['fila inválida']})
                anterior = None
                continue
            fallos = []
            if anterior is not None:
                if frame != anterior[0] + 1:
                    fallos.append('salto del contador de fotogramas')
                if hz != anterior[2]:
                    fallos.append('cambio de frecuencia QPC')
                if tick < anterior[1]:
                    fallos.append('retroceso del reloj QPC')
                if fallos:
                    incidencias.append({'linea': linea, 'frame_anterior': anterior[0],
                                        'frame': frame, 'motivos': fallos})
            if anterior is None or fallos:
                series.append((hz, []))
            series[-1][1].append(tick)
            anterior = frame, tick, hz
    return series, incidencias


def _medir(ticks, hz, inicio, fin):
    # (inicio, fin] cuenta una presentación en una sola ventana adyacente.
    a, b = inicio * hz, fin * hz
    i, j = bisect_right(ticks, a) - 1, bisect_left(ticks, b)
    n = bisect_right(ticks, b) - bisect_right(ticks, a)
    pares = [(x, y) for x, y in zip(ticks[i:j], ticks[i+1:j+1]) if y > x]
    esperas = sorted(y - x for x, y in pares)
    def ms(gap):
        return round(float(gap * 1000 / hz), 3)
    peor_1s = None
    if b - a >= hz:
        # Los recuentos sólo pueden bajar al salir un fotograma por la izquierda.
        comienzos = [a, b - hz, *ticks[bisect_right(ticks, a):bisect_right(ticks, b - hz)]]
        peor_1s = min(bisect_right(ticks, t + hz) - bisect_right(ticks, t) for t in comienzos)
    return {
        'fotogramas': n, 'fps': round(float(n / (fin - inicio)), 3),
        'min_fps_ventana_movil_1s': peor_1s,
        'p95_ms': ms(esperas[math.ceil(len(esperas) * .95) - 1]),
        'p99_ms': ms(esperas[math.ceil(len(esperas) * .99) - 1]),
        'peor_espera_ms': ms(esperas[-1]),
        'peor_espera_dentro_del_tramo_ms': ms(max(min(y, b) - max(x, a) for x, y in pares)),
    }


def resumir(trial):
    intervalos = list(_intervalos(trial))
    resultado = {'estado': 'sin_intervalos_de_juego', 'tramos': []}
    if not intervalos:
        return resultado
    path = trial / 'presentaciones.csv'
    series, incidencias = _traza(path) if path.is_file() else ([], [])
    resultado.update(estado='sin_tramos_medibles', incidencias_traza=incidencias)
    for nombre, ini, fin, detalles in intervalos:
        tramo = {'tramo': nombre, 'inicio_qpc_s': str(ini), 'fin_qpc_s': str(fin), **detalles}
        resultado['tramos'].append(tramo)
        try:
            a, b = Fraction(ini), Fraction(fin)
        except (TypeError, ValueError, ZeroDivisionError, OverflowError):
            tramo['estado'] = 'intervalo_invalido'
            continue
        tramo['segundos'] = round(float(b - a), 6)
        if b <= a:
            tramo['estado'] = 'intervalo_invalido'
            continue
        solapan = [(hz, ts) for hz, ts in series if ts[-1] > a * hz and ts[0] < b * hz]
        if len(solapan) != 1:
            tramo['estado'] = 'traza_discontinua_o_ambigua' if solapan else 'sin_cobertura'
            continue
        hz, ts = solapan[0]
        if ts[0] > a * hz or ts[-1] < b * hz:
            tramo['estado'] = 'sin_cobertura_de_ambos_limites'
            continue
        tramo.update(estado='medido', **_medir(ts, hz, a, b))
    medidos = sum(r['estado'] == 'medido' for r in resultado['tramos'])
    if medidos:
        resultado['estado'] = 'medido' if medidos == len(intervalos) else 'cobertura_parcial'
        resultado['esperas'] = ('p95, p99 y peor_espera_ms usan intervalos completos entre presentaciones '
                                'que solapan el tramo; peor_espera_dentro_del_tramo_ms recorta sus bordes.')
    return resultado


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ensayo', type=Path)
    trial = parser.parse_args().ensayo.resolve(strict=True)
    resumen = resumir(trial)
    texto = json.dumps(resumen, ensure_ascii=False, indent=2)
    temp = tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=trial, delete=False)
    try:
        with temp:
            temp.write(texto + '\n')
        os.replace(temp.name, trial / 'resumen-campana.json')
    finally:
        Path(temp.name).unlink(missing_ok=True)
    print(texto)
