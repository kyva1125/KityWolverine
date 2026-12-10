"""Ejecuta la medición con el perfil instalado cuando la GPU queda libre para Wolverine."""
from datetime import datetime
from pathlib import Path
import argparse
import json
import re
import subprocess
import sys
import time
import psutil

base = Path(__file__).resolve().parent
runtime = base.parent
players = {'robloxplayerbeta.exe', 'kyty_4060.exe'}
log = base/'espera-roblox.log'


def record(message):
    line = f'{datetime.now().isoformat(timespec="seconds")} {message}'
    print(line, flush=True)
    with log.open('a', encoding='utf-8') as stream:
        stream.write(line+'\n')


def active(names):
    return any((proc.info['name'] or '').lower() in names for proc in psutil.process_iter(['name']))


def player_started(trial):
    private_executable = trial/'runtime/kyty_emulator.exe'
    for proc in psutil.process_iter(['name']):
        name = (proc.info['name'] or '').lower()
        if name in players:
            return True
        if name == 'kyty_emulator.exe':
            try:
                if Path(proc.exe()).resolve() != private_executable:
                    return True
            except psutil.NoSuchProcess:
                continue
            except psutil.AccessDenied:
                return True
    return False


def stop_private_game(trial):
    pid_file = trial/'proceso.txt'
    if not pid_file.is_file():
        return
    try:
        game = psutil.Process(int(pid_file.read_text()))
        if Path(game.exe()).resolve() == trial/'runtime/kyty_emulator.exe':
            game.terminate()
    except (psutil.NoSuchProcess, ValueError):
        pass


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    variants = parser.add_mutually_exclusive_group()
    variants.add_argument('--fps', type=int, choices=range(1,241))
    variants.add_argument('--diagnostico', action='store_true')
    variants.add_argument('--lecturas-limpias', action='store_true')
    parser.add_argument('--precarga-leap', action='store_true')
    variants.add_argument('--dma-enviado', action='store_true')
    variants.add_argument('--escala-288', action='store_true')
    variants.add_argument('--modo-rendimiento', action='store_true')
    variants.add_argument('--diagnostico-perfil', type=int, choices=(30, 60),
                          help='Solicita el perfil interno y un volcado privado sólo hasta el menú.')
    variants.add_argument('--coste-render', action='store_true')
    variants.add_argument('--coste-cpu', action='store_true')
    variants.add_argument('--colas-paralelas', action='store_true')
    variants.add_argument('--histograma-sync', choices=('on', 'off'),
                          help='Activa o desactiva el histograma de sincronización de búferes.')
    variants.add_argument('--memo-buffers', choices=('off', 'on', 'stats', 'alternar'))
    variants.add_argument('--replay-indirecto', choices=('off', 'on'))
    variants.add_argument('--draw-pipe', choices=('off', 'on'),
                          help='Ejecuta los dibujos directos en un segundo hilo (KYTY_DRAW_PIPE).')
    variants.add_argument('--alternar', metavar='MODO',
                          help='Alterna un modo de KYTY_SYNC_TOGGLE_MODE cada 8 s en Shred (orden abba).')
    variants.add_argument('--entrenar-pgo', action='store_true')
    variants.add_argument('--viewport', choices=('off', 'on', 'stats'))
    variants.add_argument('--tirones-shred', action='store_true')
    variants.add_argument('--inicio-campana', action='store_true')
    binaries = parser.add_mutually_exclusive_group()
    binaries.add_argument('--binario-local', choices=('anterior', 'actual', 'sin-reloj'))
    binaries.add_argument('--binario-verificado', nargs=2, metavar=('EXE', 'SHA256'))
    parser.add_argument('--env', action='append', default=[], metavar='KYTY_VAR=VALOR',
                        help='Variable adicional del emulador; se puede repetir.')
    parser.add_argument('--sin-capturas-intermedias', action='store_true')
    parser.add_argument('--salida-720', action='store_true',
                        help='Salida del juego a 1280x720 en lugar de 1920x1080, con la escala interna de siempre.')
    parser.add_argument('--continuar-canon', action='store_true')
    options = parser.parse_args()
    if options.binario_verificado:
        binary, digest = options.binario_verificado
        binary = Path(binary).resolve()
        digest = digest.lower()
        if not binary.is_file() or not re.fullmatch(r'[0-9a-f]{64}', digest):
            parser.error('Se requiere un ejecutable existente y su SHA-256 completo.')
    if options.viewport and options.binario_local:
        parser.error('La caché de viewport se compara con la compilación local de su rama.')
    if options.viewport == 'stats' and options.sin_capturas_intermedias:
        parser.error('El censo de viewport usa el tramo corto para verificar actividad.')
    if options.continuar_canon and not options.sin_capturas_intermedias:
        parser.error('La continuación del cañón parte del final del recorrido continuo.')
    if options.inicio_campana and (options.precarga_leap or options.sin_capturas_intermedias or options.continuar_canon):
        parser.error('La partida nueva tiene su propio recorrido e imágenes del inicio.')
    if options.diagnostico_perfil and (options.precarga_leap or options.sin_capturas_intermedias or options.continuar_canon):
        parser.error('El diagnóstico del perfil termina antes de la partida.')
    if (options.coste_render or options.coste_cpu) and options.sin_capturas_intermedias:
        parser.error('El perfil de costes usa 16 s de Shred y la imagen de transición para iniciar la medición de GPU.')
    while True:
        record('Esperando a que se cierren Roblox y cualquier sesión de juego de Wolverine.')
        while active(players | {'kyty_emulator.exe'}):
            time.sleep(8)
        time.sleep(4)
        if active(players | {'kyty_emulator.exe'}):
            continue
        prefix = f'limite-{options.fps}-' if options.fps else 'despues-roblox-'
        if options.diagnostico:
            prefix = 'diagnostico-recorrido-'
        if options.lecturas_limpias:
            prefix = 'lecturas-limpias-'
        if options.dma_enviado:
            prefix = 'dma-enviado-'
        if options.escala_288:
            prefix = 'escala288-'
        if options.modo_rendimiento:
            prefix = 'modo-rendimiento-'
        if options.diagnostico_perfil:
            prefix = f'diagnostico-perfil-{options.diagnostico_perfil}-'
        if options.coste_render:
            prefix = 'coste-render-'
        if options.coste_cpu:
            prefix = 'coste-cpu-'
        if options.colas_paralelas:
            prefix = 'colas-paralelas-'
        if options.memo_buffers:
            prefix = f'memo-buffers-{options.memo_buffers}-'
        if options.histograma_sync:
            prefix = f'histograma-sync-{options.histograma_sync}-'
        if options.replay_indirecto:
            prefix = f'replay-indirecto-{options.replay_indirecto}-'
        if options.alternar:
            prefix = f'alternar-{options.alternar}-'
        if options.draw_pipe:
            prefix = f'draw-pipe-{options.draw_pipe}-'
        if options.entrenar_pgo:
            prefix = 'entrenamiento-pgo-'
        if options.viewport:
            prefix = f'viewport-{options.viewport}-'
        if options.tirones_shred:
            prefix = 'tirones-shred-'
        if options.inicio_campana:
            prefix = 'inicio-campana-'
        if options.binario_local:
            prefix = f'local-{options.binario_local}-' + ('' if prefix == 'despues-roblox-' else prefix)
        if options.binario_verificado:
            prefix = f'bin-{digest[:12]}-' + ('' if prefix == 'despues-roblox-' else prefix)
        if options.precarga_leap:
            prefix = 'precarga-leap-' if prefix == 'despues-roblox-' else prefix + 'precarga-leap-'
        if options.sin_capturas_intermedias:
            prefix += 'continuo-'
        if options.salida_720:
            prefix += 'salida720-'
        name = prefix+datetime.now().strftime('%Y%m%d-%H%M%S')
        trial = runtime/('estabilidad-5-'+name)
        record(f'GPU disponible. Iniciando {name}.')
        build = '--build-local' if options.fps or options.diagnostico or options.binario_local or options.viewport else '--build-4060'
        if options.binario_local == 'anterior':
            build = '--build-control-local'
        elif not options.binario_local and (options.memo_buffers or options.replay_indirecto or options.alternar or options.draw_pipe
                                            or options.entrenar_pgo or options.histograma_sync):
            build = '--build-local'
        elif options.binario_local == 'sin-reloj':
            build = '--build-sin-reloj'
        elif options.viewport in ('off', 'on'):
            build = '--build-viewport-verificado'
        if options.binario_verificado:
            build = '--build-verificado'
        command = [sys.executable, '-B', str(base/'probar.py'), name,
                   '--escala-baja',build,'--cache-jugador','--caches-nvme',
                   '--medir-disco','--sin-traza','--perfil-jugador','KYTY_GC_KEEP_TILED=1',
                   'KYTY_GC_DEFER_REPUBLISH=1','KYTY_GC_KEEP_HOST_ZONES=1','KYTY_PRECOMPILE=1',
                   'KYTY_PRECOMPILE_WAIT=1','KYTY_GPL_WARM=1','KYTY_GPL_WARM_WAIT=1',
                   'KYTY_PIPELINE_RECIPES=1','KYTY_VMA_BLOCK_MB=64']
        if options.binario_verificado:
            command.extend([f'--ruta-exe={binary}', f'--sha-exe={digest}'])
        if options.entrenar_pgo:
            profile = trial/'back-in-action.profraw'
            command.extend([f'KYTY_PGO_FILE={profile}', 'KYTY_PGO_DUMP_SECONDS=20'])
        if options.inicio_campana:
            command.append('--inicio-campana')
        elif options.diagnostico_perfil:
            command.remove('--medir-disco')
            command.append(f'--diagnostico-perfil={options.diagnostico_perfil}')
        else:
            command.extend(['--probar-ataque','--combate-largo','--precarga-lanzador'])
        if options.fps:
            command.append(f'KYTY_PRESENT_FPS_LIMIT={options.fps}')
        if options.diagnostico:
            command.extend(['KYTY_FLOOR_LOG=1', 'KYTY_APR_RANGE_TIMES=1', 'KYTY_HITCH_MS=300'])
        if options.tirones_shred:
            command.extend(['--medir-paginacion', 'KYTY_FLOOR_LOG=1', 'KYTY_FRAME_TIMES=0',
                            'KYTY_LONG_FRAME_MS=300', 'KYTY_HITCH_MS=0', 'KYTY_CPU_COST=0',
                            'KYTY_PRESENT_THREAD_CPU=1', 'KYTY_TEXTURE_CHANGE_STATS=1'])
        if options.lecturas_limpias:
            command.append('KYTY_FAST_FINISH_CLEANREAD=1')
        if options.precarga_leap:
            command.append('--precarga-leap')
        if options.dma_enviado:
            command.append('KYTY_DMA_INFLIGHT=1')
        if options.escala_288:
            command.append('--escala-288')
        if options.modo_rendimiento:
            command.append('--modo-rendimiento')
        if options.colas_paralelas:
            command.append('KYTY_ASYNC_THREAD=1')
        if options.histograma_sync:
            command.append('KYTY_SYNC_HISTOGRAM=' + ('1' if options.histograma_sync == 'on' else '0'))
        if options.replay_indirecto:
            command.extend(['KYTY_DRAW_PIPE=0', 'KYTY_ASYNC_THREAD=0',
                            'KYTY_INDIRECT_REPLAY=' + ('1' if options.replay_indirecto == 'on' else '0')])
        for extra in options.env:
            if not re.fullmatch(r'KYTY_[A-Z0-9_]+=[^\s]*', extra):
                raise SystemExit(f'Variable no válida: {extra}')
            command.append(extra)
        if options.draw_pipe:
            command.append('KYTY_DRAW_PIPE=' + ('1' if options.draw_pipe == 'on' else '0'))
        if options.alternar:
            command.extend(['--comparar-memo', 'KYTY_SYNC_TOGGLE=8', f'KYTY_SYNC_TOGGLE_MODE={options.alternar}',
                            'KYTY_SYNC_TOGGLE_ORDER=abba'])
        if options.memo_buffers == 'alternar':
            command.extend(['--comparar-memo', 'KYTY_SYNC_TOGGLE=8', 'KYTY_SYNC_TOGGLE_MODE=obtainmemo',
                            'KYTY_SYNC_TOGGLE_ORDER=abba', 'KYTY_HOT_PAGES=0', 'KYTY_OBTAIN_MEMO=0',
                            'KYTY_OBTAIN_MEMO_STATS=0'])
        elif options.memo_buffers:
            command.extend(['KYTY_SYNC_TOGGLE=0', 'KYTY_HOT_PAGES=0',
                            'KYTY_OBTAIN_MEMO=' + ('0' if options.memo_buffers == 'off' else '1'),
                            'KYTY_OBTAIN_MEMO_STATS=' + ('1' if options.memo_buffers == 'stats' else '0')])
        if options.viewport:
            command.append('KYTY_VIEWPORT_CACHE=' + {'off': '0', 'on': '1', 'stats': 'stats'}[options.viewport])
            if options.viewport == 'stats':
                command.append('--solo-combate')
        if options.coste_render or options.coste_cpu:
            command.extend(['--solo-combate', 'KYTY_CPU_COST=1'])
        if options.coste_render:
            command.extend(['KYTY_GPU_TIMING=0:24', 'KYTY_GPU_TIMING_WINDOW_ONLY=1', 'KYTY_GPU_TIMING_TOP=32',
                            'KYTY_GPU_TIMING_TRIGGER_FILE='+str(trial/'ataque-ventana.txt')])
        if options.sin_capturas_intermedias:
            command.append('--sin-capturas-intermedias')
        if options.salida_720:
            command.append('--salida-720')
        if options.continuar_canon:
            command.append('--continuar-canon')
        runner = subprocess.Popen(command)
        interrupted = False
        while runner.poll() is None:
            if not interrupted and player_started(trial):
                interrupted = True
                record('El jugador volvió a abrir un juego. Liberando la GPU de la prueba.')
            if interrupted:
                stop_private_game(trial)
            time.sleep(2)
        if interrupted:
            continue
        if options.diagnostico_perfil:
            summary = trial/'diagnostico-perfil.json'
            if runner.returncode or not summary.is_file():
                record(f'No se completó el diagnóstico del perfil en {trial.name}.')
                raise SystemExit(1)
            result = json.loads(summary.read_text(encoding='utf-8'))
            record(f"Diagnóstico del perfil {options.diagnostico_perfil}: {result['estado']} ({result['fin']}). {summary}")
            break
        if options.inicio_campana:
            summary = trial/'inicio-campana-resultado.json'
            if runner.returncode or not summary.is_file():
                record(f'Falta el resultado del arranque privado de campaña en {trial.name}.')
                raise SystemExit(1)
            subprocess.run([sys.executable, '-B', str(base/'resumen_campana.py'), str(trial)], check=True)
            record(f'Arranque privado de campaña observado. Revisar {summary}.')
            break
        if runner.returncode or not (trial/'seguimiento-fin.png').is_file():
            record(f'La prueba terminó incompleta. Revisar {trial.name}.')
            raise SystemExit(1)
        if options.entrenar_pgo:
            if not profile.is_file() or not profile.stat().st_size:
                record(f'El entrenador no produjo el perfil esperado en {profile}.')
                raise SystemExit(1)
            _, fight_end = map(float, (trial/'seguimiento-ventana.txt').read_text().split())
            last_dump = time.perf_counter() - (time.time() - profile.stat().st_mtime)
            if last_dump < fight_end - 25:
                record(f'El último perfil de {trial.name} es anterior al final del combate medido.')
                raise SystemExit(1)
            record(f'Entrenamiento completado. Perfil del recorrido en {profile}.')
            break
        subprocess.run([sys.executable,'-B',str(base/'medir.py'),str(trial)],check=True)
        if options.memo_buffers == 'alternar' or options.alternar:
            subprocess.run([sys.executable, '-B', str(base/'ventanas_memo.py'), 'resumir', str(trial)], check=True)
        if options.continuar_canon:
            subprocess.run([sys.executable, '-B', str(base/'resumen_campana.py'), str(trial)], check=True)
        record(f'Medición completa. Resultado en {trial/"resultado.json"}.')
        break
