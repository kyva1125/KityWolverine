"""Pruebas offline del diagnóstico; no lanzan procesos ni consultan la GPU."""
import json
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch, mock_open

import diagnostico_perfil as diag


VOLCADO = 'Effective settings:\nShared.PerfSpec = kPS5_30\nShared.OverridePerfSpec = true\n'


class Diagnostico(unittest.TestCase):
    def test_argumentos(self):
        original = b'-ejemplo\r\n'
        self.assertEqual(diag.argumentos_privados(original, '60', False), original+b'-perf_spec_ps5_60\r\n')
        for perfil in ('30', '60'):
            self.assertEqual(diag.argumentos_privados(original, perfil, True),
                             original+f'-perf_spec_ps5_{perfil}\r\n-dump-settings\r\n'.encode())
        with self.assertRaises(ValueError):
            diag.argumentos_privados(original+b'-perf_spec_ps5_30\r\n', '60', True)

    def test_fragmentos(self):
        for perfil in ('kPS5_30', 'kPS5_60X'):
            for override in ('true', 'false'):
                muestra = VOLCADO.replace('kPS5_30', perfil).replace('true', override)
                self.assertEqual(diag.valores_revisables(muestra),
                                 {'perfil_observado': perfil, 'override': override == 'true'})
        for texto in (VOLCADO.partition('\n')[2], VOLCADO.replace('Effective', 'Default'),
                      '--perf_spec_ps5_30 { Shared.PerfSpec = kPS5_30\nShared.OverridePerfSpec = true }',
                      'argv: -perf_spec_ps5_60 -dump-settings', VOLCADO + 'Shared.PerfSpec = kPS5_60X\n',
                      VOLCADO + 'Shared.OverridePerfSpec = false\n', 'echo ' + VOLCADO,
                      VOLCADO.replace('kPS5_30', 'kPS5_30 | kPS5_60X'), VOLCADO.replace('true', '$1')):
            with self.subTest(texto=texto):
                self.assertIsNone(diag.valores_revisables(texto))

    def test_requiere_revision_de_una_salida_nueva(self):
        with TemporaryDirectory() as tmp:
            trial = Path(tmp).resolve()
            (trial/'app0').mkdir()
            (trial/'app0/commandline.txt').write_text(VOLCADO)
            diag.preparar_inventario(trial, '60')
            (trial/'motor.log').write_bytes(VOLCADO.encode())
            with self.assertRaises(ValueError):
                diag.revisar(trial, 'app0/commandline.txt', 1, 3)
            with self.assertRaises(ValueError):
                diag.revisar(trial, '../motor.log', 1, 3)
            self.assertEqual(diag.finalizar(trial)['estado'], 'inconcluso')
            revision = diag.revisar(trial, 'motor.log', 1, 3)
            (trial/diag.REVISION).write_text(json.dumps(revision))
            result = diag.finalizar(trial)
            self.assertEqual(result['solicitado'], '60')
            self.assertEqual(result['revision']['perfil_observado'], 'kPS5_30')
            self.assertFalse(result['coincide_con_solicitado'])
            (trial/'motor.log').write_bytes(b'eco: '+VOLCADO.encode())
            self.assertEqual(diag.finalizar(trial)['estado'], 'inconcluso')

    def test_controlador_limpia_el_proceso_sin_avanzar(self):
        plantilla = ("primero = True\n"
                     "def patch(im,region): pass\n"
                     "try:\n avanzar_partida()\n"
                     "finally:\n if event.WaitForSingleObject(hp,0)==258:\n  cerrar()\n")
        codigo = diag.controlador_diagnostico(plantilla, Path('.'))
        self.assertIn('observar(trial,captures', codigo)
        self.assertIn('cerrar()', codigo)
        self.assertNotIn('avanzar_partida()', codigo)

    def test_cierra_al_menu_revision_salida_o_limite(self):
        with TemporaryDirectory() as tmp:
            trial = Path(tmp).resolve()
            diag.preparar_inventario(trial, '30')
            imagen = Mock()
            with patch('inicio_campana._siguiente_fotograma', return_value=('imagen', imagen)), \
                    patch('inicio_campana._pantalla_menu', return_value='PRESS X TO START'):
                diag.observar(trial, trial/'imagenes', lambda: True)
            self.assertEqual(diag.finalizar(trial)['fin'], 'PRESS X TO START')
            imagen.save.assert_called_once_with(trial/'perfil-menu.png')
            diag.observar(trial, trial/'imagenes', lambda: False)
            self.assertEqual(diag.finalizar(trial)['fin'], 'proceso cerrado')
            with patch.object(diag, 'LIMITE_SEGUNDOS', 0):
                diag.observar(trial, trial/'imagenes', lambda: True)
            self.assertEqual(diag.finalizar(trial)['fin'], 'tiempo agotado')
            (trial/'juego.log').write_bytes(VOLCADO.encode())
            (trial/diag.REVISION).write_text(json.dumps(diag.revisar(trial, 'juego.log', 1, 3)))
            diag.observar(trial, trial/'imagenes', lambda: True)
            self.assertEqual(diag.finalizar(trial)['fin'], 'valores revisados')

    def test_rutas_del_lanzador(self):
        class Capturado(Exception):
            pass
        launcher = str(Path(__file__).with_name('esperar_roblox.py'))
        for args, flag, recorre in [([], None, True), (['--modo-rendimiento'], '--modo-rendimiento', True),
                                    (['--diagnostico-perfil', '30'], '--diagnostico-perfil=30', False),
                                    (['--diagnostico-perfil', '60'], '--diagnostico-perfil=60', False)]:
            with self.subTest(args=args), patch.object(sys, 'argv', [launcher, *args]), \
                    patch('psutil.process_iter', return_value=[]), patch('time.sleep'), \
                    patch.object(Path, 'open', mock_open()), patch('builtins.print'), \
                    patch('subprocess.Popen', side_effect=Capturado) as crear:
                with self.assertRaises(Capturado):
                    runpy.run_path(launcher, run_name='__main__')
                comando, = crear.call_args.args
                if flag:
                    self.assertIn(flag, comando)
                for opcion in ('--probar-ataque', '--combate-largo', '--precarga-lanzador', '--medir-disco'):
                    self.assertEqual(opcion in comando, recorre)
                self.assertIn('--cache-jugador', comando)


if __name__ == '__main__':
    unittest.main()
