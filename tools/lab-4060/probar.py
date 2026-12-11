from pathlib import Path
import hashlib, json, os, shutil, struct, subprocess, sys, time
from threading import Thread
base = Path(__file__).resolve().parent
frank = base.parent
previous = frank/'trim-vram-20261205-70'
if not (previous/'privado.py').is_file():
    raise SystemExit('Instala el controlador en el laboratorio privado existente antes de iniciar la prueba.')
experiment = (frank/f'estabilidad-5-{sys.argv[1]}').resolve()
assert experiment.parent == frank and not experiment.exists()
rt = experiment/'runtime'
rt.mkdir(parents=True)
(experiment/'imagenes').mkdir()
baseline = frank/'memoria-grande-20261130-195935-control'/'runtime'
cache_source = previous/'runtime'
if '--cache-ataque' in sys.argv:
    attack_trial = frank/'estabilidad-5-publicacion-media-a'
    assert (attack_trial/'ataque-fin.png').is_file()
    cache_source = attack_trial/'runtime'
if '--cache-trask' in sys.argv:
    trask_trial = frank/'estabilidad-5-zonas-cache-a'
    assert (trask_trial/'seguimiento-fin.png').is_file()
    cache_source = trask_trial/'runtime'
if '--cache-leap' in sys.argv:
    leap_trial = frank/'estabilidad-5-trask-360-a'
    assert (leap_trial/'seguimiento-fin.png').is_file()
    cache_source = leap_trial/'runtime'
if '--cache-lista' in sys.argv:
    trained_trial = frank/'estabilidad-5-lista-360-a'
    assert (trained_trial/'seguimiento-fin.png').is_file()
    cache_source = trained_trial/'runtime'
if '--cache-ssd-prev' in sys.argv:
    ssd_trial = frank/'estabilidad-5-precargado-ssd-360-a'
    assert (ssd_trial/'seguimiento-fin.png').is_file()
    cache_source = ssd_trial/'runtime'
if '--cache-jugador' in sys.argv:
    cache_source = frank/'Perfil-4060-SSD'
    assert (cache_source/'lecturas-trask.json').is_file()
for path in baseline.glob('*'):
    if path.is_file() and path.suffix.lower() in {'.exe','.dll'}:
        if path.name=='kyty_emulator.exe' and '--build-verificado' in sys.argv:
            source, = [Path(arg.removeprefix('--ruta-exe=')) for arg in sys.argv if arg.startswith('--ruta-exe=')]
            digest, = [arg.removeprefix('--sha-exe=') for arg in sys.argv if arg.startswith('--sha-exe=')]
            shutil.copy2(source, rt/path.name)
            with (rt/path.name).open('rb') as stream:
                actual = hashlib.file_digest(stream, 'sha256').hexdigest()
            if actual != digest:
                raise ValueError(f'El ejecutable de la prueba tiene SHA-256 {actual}; se esperaba {digest}.')
            (experiment/'sha256-binario.txt').write_text(actual+'\n', encoding='ascii')
        elif path.name=='kyty_emulator.exe' and '--build-4060' in sys.argv:
            shutil.copy2(frank/'kyty_4060.exe',rt/path.name)
        elif path.name=='kyty_emulator.exe' and '--build-local' in sys.argv:
            shutil.copy2(frank.parent/'KityWolverine/_Build/local-rel'/path.name,rt/path.name)
        elif path.name=='kyty_emulator.exe' and any(flag in sys.argv for flag in ('--build-control-local', '--build-sin-reloj', '--build-viewport-verificado')):
            if '--build-control-local' in sys.argv:
                trial_name = 'estabilidad-5-diagnostico-recorrido-20261205-134827'
                checksum = '7d8b2210b95a2fbac5a5f4797cbe4585b70409bacfa076a670caa58480d5bb92'
            elif '--build-viewport-verificado' in sys.argv:
                trial_name = 'estabilidad-5-viewport-stats-precarga-leap-20261205-162243'
                checksum = '846a6d8d9ce4da6e3e61d194ec6e346d2ae39ca568409cd4f3c8a3dbf26652fc'
            else:
                trial_name = 'estabilidad-5-local-sin-reloj-precarga-leap-continuo-20261205-155240'
                checksum = 'd286999fe5434c25f6ab4bd9aae6d1164718139bc01edf3b317e7fb91eaa8c00'
            control = frank/trial_name/'runtime'/path.name
            with control.open('rb') as stream:
                assert hashlib.file_digest(stream, 'sha256').hexdigest() == checksum
            shutil.copy2(control, rt/path.name)
        else:
            os.link(path, rt/path.name)
cache_root = rt
if '--caches-nvme' in sys.argv:
    # Todas las pruebas viven en el disco del proyecto (E:), también sus cachés (Nick, 11-12-2026).
    lab_caches = Path(os.environ.get('KYTY_LAB_CACHE_ROOT') or frank/'caches-laboratorio')
    if lab_caches.resolve().drive.upper() != frank.resolve().drive.upper():
        raise SystemExit(f'Las cachés del laboratorio deben estar en el disco del proyecto, no en {lab_caches}.')
    cache_root = lab_caches/experiment.name
    cache_root.mkdir(parents=True, exist_ok=False)
for name in ['_PipelineCache','_ShaderCache','_ShaderList','_Textures']:
    shutil.copytree(cache_source/name,cache_root/name)
    if cache_root != rt:
        import _winapi
        _winapi.CreateJunction(str(cache_root/name), str(rt/name))
        assert (rt/name).resolve() == (cache_root/name).resolve()
if '--lista-trask' in sys.argv:
    title_list = rt/'_ShaderList/PPSA03671/list.bin'
    if title_list.exists():
        with title_list.open('rb') as existing_list:
            assert hashlib.file_digest(existing_list, 'sha256').hexdigest() == 'ae5f303d65fed1744799a91ff499473590b2c94a3ab473b1ac37ba2c74a548bd'
    else:
        shutil.copy2(base/'lista-trask.bin',title_list)
if '--lista-sprint' in sys.argv:
    title_list = rt/'_ShaderList/PPSA03671/list.bin'
    with title_list.open('rb') as old_list:
        assert hashlib.file_digest(old_list, 'sha256').hexdigest() == 'ae5f303d65fed1744799a91ff499473590b2c94a3ab473b1ac37ba2c74a548bd'
    sprint_list = base/'lista-trask-sprint.bin'
    with sprint_list.open('rb') as new_list:
        assert hashlib.file_digest(new_list, 'sha256').hexdigest() == '480bf3b5fda060f86072d03cf656ff310b03229ba401225fc11db34712eb570b'
    shutil.copy2(sprint_list,title_list)
(experiment/'origen-cache.txt').write_text(str(cache_source), encoding='utf-8')
if '--precalentar-trask' in sys.argv:
    output = subprocess.check_output([sys.executable, '-B', str(base/'lecturas_escena.py'),
                                      str(base/'lecturas-trask.json')], text=True)
    (experiment/'precarga-archivos.txt').write_text(output, encoding='utf-8')
if '--precarga-lanzador' in sys.argv:
    warmer = frank.parent/'KityWolverine/tools/Warm-WolverineScene.ps1'
    plan = base/'lecturas-trask-leap.json' if '--precarga-leap' in sys.argv else frank/'Perfil-4060-SSD/lecturas-trask.json'
    output = subprocess.check_output(['pwsh','-NoProfile','-File',str(warmer),
                                      '-GameDir',str(frank.parent/'PPSA03671-app0'),
                                      '-PlanFile',str(plan)],text=True)
    (experiment/'precarga-archivos.txt').write_text(output,encoding='utf-8')
if '--inicio-campana' in sys.argv:
    from inicio_campana import preparar_ranura_nueva
    preparar_ranura_nueva(experiment)
else:
    save_source = frank/'prueba-lecturas-154306'/'partida-inicial'
    if '--continuar-canon' in sys.argv:
        from checkpoint_privado import origen_para_ensayo, verificar_copia_privada
        save_source, _ = origen_para_ensayo(experiment)
    shutil.copytree(save_source, rt/'_SaveData'/'PPSA03671')
    if '--continuar-canon' in sys.argv:
        verificar_copia_privada(experiment)
for name in ['_DownloadData','_TempData']:
    (rt/name/'PPSA03671').mkdir(parents=True)
code = (previous/'privado.py').read_text(encoding='utf-8')
score_start = 'def score(im,index):'
old_threshold = '(.88 if stage>=3 else .78)'
assert code.count(score_start) == code.count(old_threshold) == 1
code = code.replace(score_start, f"""sys.path.insert(0, {str(base)!r})
from reconocer_continuar import UMBRAL_CONTINUAR, puntuacion_continuar
def score(im,index):
 if index==2:return puntuacion_continuar(im)""")
code = code.replace(old_threshold, '(UMBRAL_CONTINUAR if stage==2 else (.88 if stage>=3 else .78))')
options = sys.argv[2:]
profile_option = next((option for option in options if option.startswith('--diagnostico-perfil=')), None)
if profile_option:
    from diagnostico_perfil import preparar_inventario, controlador_diagnostico
    requested_profile = profile_option.split('=', 1)[1]
    if requested_profile not in ('30', '60'):
        raise ValueError('Se esperaba el perfil 30 o 60.')
if '--modo-rendimiento' in options or profile_option:
    import _winapi
    from diagnostico_perfil import argumentos_privados
    source_game = frank.parent/'PPSA03671-app0'
    private_game = experiment/'app0'
    private_game.mkdir()
    original = (source_game/'commandline.txt').read_bytes()
    settings_text = (source_game/'pkg_settings.set').read_text()
    flag = '-perf_spec_ps5_' + (requested_profile if profile_option else '60')
    assert '-'+flag+' ' in settings_text and 'Shared.OverridePerfSpec = true' in settings_text
    if profile_option:
        assert '# -dump-settings' in settings_text
    private_arguments = argumentos_privados(original, requested_profile if profile_option else '60', bool(profile_option))
    for item in source_game.iterdir():
        destination = private_game/item.name
        if item.name == 'commandline.txt':
            destination.write_bytes(private_arguments)
            assert not os.path.samefile(item, destination)
        elif item.is_dir():
            _winapi.CreateJunction(str(item), str(destination))
        else:
            os.link(item, destination)
    assert (source_game/'commandline.txt').read_bytes() == original
    game_arg = "str(root/'PPSA03671-app0')"
    assert code.count(game_arg) == 1
    code = code.replace(game_arg, "str(trial/'app0')")
    (experiment/'modo-rendimiento.txt').write_text(
        'Argumento solicitado en la copia privada: '+flag+'\n'
        + 'SHA-256 del archivo de inicio original: '+hashlib.sha256(original).hexdigest()+'\n')
settings = dict(item.split('=',1) for item in options if not item.startswith('--'))
assert all(k.startswith('KYTY_') for k in settings)
if settings.get('KYTY_FLOOR_LOG') == '1':
    settings.setdefault('KYTY_HITCH_MS', '500')
if '--solo-combate' in options:
    assert code.count('start_tick+192')==2
    code=code.replace('start_tick+192','start_tick+16')
    code=code.replace('192 s','16 s')
    (experiment/'duracion.txt').write_text('16')
if '--combate-largo' in options and '--sin-traza' not in options:
    settings['KYTY_TIMELINE'] = '0:18'
    settings['KYTY_TIMELINE_TRIGGER_FILE'] = str(experiment/'shred-fin.png')
if '--escala-media' in options or '--escala-baja' in options:
    patch = frank.parent/'KityWolverine/docs/patches/PPSA03671_01.001.005_performance.json'
    profile = json.loads(patch.read_text(encoding='utf-8-sig'))
    steps = profile['mods'][0]
    assert steps['memory'][0]['offset'] == '09B7E898'
    low_scale = '--escala-baja' in options
    steps['name'] = '360p floor for dynamic resolution' if low_scale else 'Half-size internal dynamic resolution steps'
    steps['hint'] = ('Render at three eighths of the original width, aligned to 32 pixels, with 16:9 aspect.'
                     if low_scale else 'Render at half the original width and height at every dynamic step.')
    if '--escala-288' in options:
        assert low_scale
        steps['name'] = '288p floor for dynamic resolution'
        steps['hint'] = 'Render at five sixteenths of the original width, aligned to 32 pixels, with 16:9 aspect.'
    steps['memory'] = []
    for i, width in enumerate((3840,3584,3328,3072,2816,2560,2304,2048,1920,1792,1664)):
        height = width * 9 // 16
        target = ((width*3//8 + 16)//32)*32 if low_scale else width//2
        if '--escala-288' in options:
            target = ((width*5//16 + 16)//32)*32
        steps['memory'].append({
            'offset': f'{0x9B7E7D0+20*i:08X}',
            'off': struct.pack('<II',width,height).hex().upper(),
            'on': struct.pack('<II',target,target*9//16).hex().upper()
        })
    if '--salida-720' in options:
        # The game's output target (and every pass sized to it) at 1280x720 instead of 1920x1080.
        output = profile['mods'][1]
        assert [m['offset'] for m in output['memory']] == ['03B0D28D', '03B0D2C7', '03B0D2CD']
        output['name'] = 'Output at 1280x720 (was 3840x2160)'
        output['memory'][0]['on'] = struct.pack('<II', 1280, 720).hex().upper()
        output['memory'][1]['on'] = struct.pack('<I', 1280).hex().upper()
        output['memory'][2]['on'] = struct.pack('<I', 720).hex().upper()
    new_patch = experiment/'resolucion-interna.json'
    new_patch.write_text(json.dumps(profile,indent=2)+'\n',encoding='utf-8')
    pattern = "str(root/'KityWolverine/docs/patches/PPSA03671_01.001.005_performance.json')"
    assert code.count(pattern)==1
    code = code.replace(pattern,"str(trial/'resolucion-interna.json')")
needle = "(trial/'perfil.txt').write_text"
assert code.count(needle)==1
if '--probar-ataque' in options:
    # Only after the last image of the 192-second reference run is secured.
    finish = "    verified=True;break"
    assert code.count(finish) == 1
    code = code.replace(finish, """    verified=True
    # Make room for an optional post-benchmark working-set sample at the same prompt.
    time.sleep(15)
    attack_begin=time.perf_counter()
    attack_end=attack_begin+36
    captures.rename(parked)
    handle=game_window()
    try:
     for index in range(12):
      if not handle or event.WaitForSingleObject(hp,0)!=258:break
      gui.PostMessage(handle,msg,ord('k'),1)
      try:time.sleep(.35)
      finally:gui.PostMessage(handle,msg,ord('k'),0)
      time.sleep(.55)
     time.sleep(max(0,attack_end-time.perf_counter()))
    finally:
     parked.rename(captures)
    (trial/'ataque-ventana.txt').write_text(f'{attack_begin:.9f} {attack_end:.9f}')
    limit=time.monotonic()+24
    while time.monotonic()<limit and event.WaitForSingleObject(hp,0)==258:
     time.sleep(.3)
     files=[p for p in captures.glob('frame_*.bmp') if p!=file and p.stat().st_mtime>file.stat().st_mtime]
     if not files:continue
     try:
      with Image.open(max(files,key=lambda p:p.stat().st_mtime)) as fresh:
       after=fresh.convert('RGB')
     except OSError:continue
     after.save(trial/'ataque-fin.png')
     print('Tras pulsar cuadrado, correlacion del indicador Shred:',score(after,4),flush=True)
     break
    break""")
    if '--combate-largo' in options:
        after_photo = "     after.save(trial/'ataque-fin.png')"
        assert code.count(after_photo) == 1
        code = code.replace(after_photo, after_photo + """
     captures.rename(parked)
     follow=time.perf_counter()
     try:
      still_shred=score(after,4) >= .88
      mode='cuadrado repetido en Shred' if still_shred else 'avance y carrera durante cuatro segundos'
      (trial/'seguimiento-entrada.txt').write_text(mode)
      if still_shred:
       while time.perf_counter()<follow+47.6 and event.WaitForSingleObject(hp,0)==258:
        gui.PostMessage(handle,msg,ord('k'),1)
        try:time.sleep(.25)
        finally:gui.PostMessage(handle,msg,ord('k'),0)
        time.sleep(.18)
      else:
       for key in 'wc':gui.PostMessage(handle,msg,ord(key),1)
       try:time.sleep(4)
       finally:
        for key in 'cw':gui.PostMessage(handle,msg,ord(key),0)
      time.sleep(max(0,follow+48-time.perf_counter()))
     finally:
      parked.rename(captures)
     (trial/'seguimiento-ventana.txt').write_text(f'{follow:.9f} {follow+48:.9f}')
     last_write=max(f.stat().st_mtime_ns for f in captures.glob('frame_*.bmp'))
     deadline=time.monotonic()+24
     while time.monotonic()<deadline and event.WaitForSingleObject(hp,0)==258:
      time.sleep(.3)
      frames=[f for f in captures.glob('frame_*.bmp') if f.stat().st_mtime_ns>last_write]
      if not frames:continue
      try:
       sample=max(frames,key=lambda f:f.stat().st_mtime_ns)
       with Image.open(sample) as stage_after:
        visible=stage_after.convert('RGB')
       end_photo=trial/'seguimiento-fin.png'
       scene_visible=visible.convert('L').getextrema()[1]>16
       if not end_photo.exists():
        visible.save(end_photo)
       elif scene_visible:
        visible.save(trial/'escena-despues-del-tramo.png')
       last_write=sample.stat().st_mtime_ns
       if scene_visible:break
      except OSError:continue""")
if '--sin-capturas-intermedias' in options:
    start_marker = '   end_tick=time.perf_counter()'
    end_marker = "   print('192 s completos',flush=True)\n   continue"
    assert code.count(start_marker) == code.count(end_marker) == 1
    i = code.index(start_marker)
    j = code.index(end_marker, i) + len(end_marker)
    code = code[:i] + f"""   import sys
   sys.path.insert(0, {str(base)!r})
   from recorrido_sin_capturas import medir_recorrido
   handle=game_window()
   assert handle
   def pulsar(down):
    gui.PostMessage(handle,msg,ord('k'),int(down))
   def activo():
    return event.WaitForSingleObject(hp,0)==258
   medir_recorrido(trial,start_tick,captures,parked,pulsar,activo)
   verified=True
   break""" + code[j:]
    if '--continuar-canon' in options:
        anchor = '   medir_recorrido(trial,start_tick,captures,parked,pulsar,activo)'
        assert code.count(anchor) == 1
        code = code.replace(anchor, anchor + """
   from recorrido_canon_aa import medir_defensa_canon
   def tecla_privada(key, down):
    h = game_window()
    if not h:
     raise RuntimeError('La ventana privada se cerró')
    gui.PostMessage(h,msg,ord(key),int(down))
   print(medir_defensa_canon(trial,captures,parked,tecla_privada,activo),flush=True)""")
setup = ""
if '--perfil-jugador' in options:
    setup += "for diag in ('KYTY_PROFILE_SPARSE_BLOCKS', 'KYTY_LOG_PACKED_R8', 'KYTY_LOG_LARGE_UPLOADS'):\n environ.pop(diag, None)\n"
setup += "environ.update("+repr(settings)+")\n"
if profile_option:
    code = controlador_diagnostico(code, base)
    preparar_inventario(experiment, requested_profile)
if '--inicio-campana' in options:
    import re
    prefix = code[:code.index('def patch(im,region):')]
    prefix, replaced = re.subn(r"^assert hashlib\.sha256\(\(runtime/'_SaveData/[^\n]+$", """saves = runtime/'_SaveData/PPSA03671'
assert saves.resolve(strict=True) == trial/'runtime/_SaveData/PPSA03671' and not any(saves.iterdir())
assert (trial/'inicio-campana-origen.json').is_file()""", prefix, flags=re.MULTILINE)
    assert replaced == 1
    cleanup = code[code.rindex('finally:\n if event.WaitForSingleObject(hp,0)==258:'):]
    code = prefix + f"""sys.path.insert(0, {str(base)!r})
from inicio_campana import observar_inicio_campana
def tecla_breve(key):
 if key not in ('j', 'l'):raise ValueError('Se esperaba X o Círculo en el inicio de campaña')
 h=game_window()
 if not h:raise RuntimeError('La ventana privada se cerró')
 gui.PostMessage(h,msg,ord(key),1)
 try:time.sleep(.22)
 finally:gui.PostMessage(h,msg,ord(key),0)
try:
 resultado=observar_inicio_campana(trial,captures,tecla_breve,lambda: event.WaitForSingleObject(hp,0)==258)
 print(resultado['estado'],flush=True)
""" + cleanup
    compile(code, str(experiment/'privado.py'), 'exec')
(experiment/'privado.py').write_text(code.replace(needle,setup+needle),encoding='utf-8')
print(experiment, hashlib.sha256((rt/'kyty_emulator.exe').read_bytes()).hexdigest(), settings, flush=True)
helper = frank/'trim-vram-20261205'/'preparar_y_correr.py'
namespace = {'__file__':str(helper)}
exec(compile(helper.read_text(encoding='utf-8').split('\nfor v in valores:')[0],str(helper),'exec'),namespace)
def monitor_resolution():
    for _ in range(300):
        log = experiment/'juego.log'
        if log.exists() and (experiment/'proceso.txt').exists() and '[module] eboot.bin at ' in log.read_text(errors='replace'):
            if '--comparar-memo' in options:
                subprocess.Popen([sys.executable, '-B', str(base/'ventanas_memo.py'), 'observar', str(experiment)])
            if '--medir-disco' in options:
                monitor = [sys.executable, '-B', str(base/'disco.py'), str(experiment)]
                if '--continuar-canon' in options:
                    monitor.append('--hasta-salida')
                subprocess.Popen(monitor)
            if '--medir-paginacion' in options:
                subprocess.Popen([sys.executable, '-B', str(base/'hilos_y_paginacion.py'), str(experiment)])
                subprocess.Popen([sys.executable, '-B', str(base/'memoria_gpu.py'), str(experiment), '--motores'])
            subprocess.run([sys.executable,'-B',str(base/'resolucion.py'),str(experiment)])
            break
        time.sleep(1)
if not profile_option:
    Thread(target=monitor_resolution,daemon=True).start()
if settings.get('KYTY_CPU_COST') == '1':
    def mark_profile_offsets():
        log = experiment/'motor.log'
        with (experiment/'reloj-perfil.csv').open('x', buffering=1) as marks:
            marks.write('qpc_s,offset\n')
            while not (experiment/'seguimiento-fin.png').exists():
                if log.exists():
                    marks.write(f'{time.perf_counter():.9f},{log.stat().st_size}\n')
                time.sleep(.5)
    Thread(target=mark_profile_offsets,daemon=True).start()
try:
    status = namespace['correr'](experiment,'Estabilidad'+sys.argv[1].replace('-',''))
finally:
    if profile_option:
        from diagnostico_perfil import finalizar
        finalizar(experiment)
raise SystemExit(status)
