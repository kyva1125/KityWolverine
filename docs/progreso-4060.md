# Wolverine en la RTX 4060

El objetivo es sostener **30 FPS renderizados por el juego desde el comienzo de la campaña hasta los créditos**. Las mediciones se hicieron en Windows con una RTX 4060 de 8 GB, un i5-14600KF y 32 GB de RAM. Los datos del juego siguieron en el HDD y las cachés precalentadas del emulador estaban en NVMe. La generación de fotogramas estuvo apagada.

## Pruebas del 9 de diciembre de 2026

Pasaron los tres controles Vulkan en la RTX 4060. El control de reutilización de búferes ejecutó `ObtainMemoHotPage`, registró el primer acierto en la quinta consulta y comprobó el contenido después de una escritura. El de crecimiento de texturas registró 196608 bytes en la subida parcial. El de imágenes retiradas registró cinco esperas y verificó la liberación de las asignaciones.

Con el mismo ejecutable de Frank `62264ab2`, el segundo hilo de cómputo dio **13,36 FPS en los 192 s de Shred**. El peor segundo tuvo 8 fotogramas y la pausa máxima fue de 551,19 ms. El control del día anterior había dado 17,29 FPS, con 11 en el peor segundo y una pausa máxima de 377,17 ms. Tras pulsar cuadrado, Vulkan devolvió `ErrorDeviceLost` al enviar una operación de lectura y el juego salió. El rendimiento del recorrido completo quedó sin medir. Las 191 muestras de Shred marcaron 640 × 360 y la generación de fotogramas estuvo apagada. [Medición parcial](mediciones-4060-2026-12-09.csv)

Se probó la reutilización de búferes durante el mismo aviso de Shred. Con el ejecutable `ff14a411d5c3…` se alternó la opción cada 8 s en cinco bloques completos con orden apagado, encendido, encendido, apagado. Excluyendo el primer y el último segundo de cada ventana, el resultado fue **16,71 FPS apagada y 16,49 FPS encendida**. Cuatro de los cinco bloques favorecieron al control. Al incluir los extremos y considerar cuándo se observó cada cambio, las tasas quedaron entre 16,41 y 16,82 FPS apagada y entre 16,34 y 16,80 FPS encendida. Los intervalos se solapan.

Se entrenó una compilación de Frank durante el recorrido de Back In Action. LLVM 21 verificó actividad en las cuatro unidades instrumentadas, correspondientes al intérprete de órdenes gráficas, la caché de búferes, la preparación de dibujos y la asociación de recursos. El perfil combinado tiene SHA-256 `5a96b7f548cca1e5f774204a767a476cdf6e8ae18dd8fa9c7ff0b979b71a8a75`. El ejecutable de control tiene SHA-256 `faa3248049e91ae2de4f0781cf81459c3ff740c621a212689a795f82640e1df6` y el optimizado `08cdeb8dc5e62e2aedc0008e4d38c42f09e209b48b3ae78beba1e035d764a122`. La comparación de juego utiliza estas dos copias sin contadores de entrenamiento.

La primera ejecución del control PGO completó Shred a **16,70 FPS en 192 s** con 9 fotogramas en el peor segundo y 459,48 ms de pausa máxima. La traza terminó 3,61 s antes de la primera entrada de ataque durante el reinicio de Windows. La comparación del combate requiere ambos recorridos completos tras el reinicio.

La compilación optimizada con PGO presentó **4713 fotogramas en 307,72 s (15,32 FPS)**, con 4 fotogramas en el peor segundo y 688,10 ms entre los dos fotogramas más separados. Se verificaron el aviso Shred al principio y Leap Attack al final. Shred dio 16,36 FPS y el primer ataque, 12,53. Ninguna ventana móvil de un segundo sostuvo 30 FPS. Durante la pausa de 688,10 ms el HDD registró 3,50 MiB de lecturas en 62 operaciones.

En el arranque de campaña desde New Game del 8 de diciembre, una ventana de 30,00 s a partir del primer plano de Logan contiene 479 presentaciones (15,97 FPS), con 0 en el peor segundo y una pausa máxima de 2244,87 ms. Había capturas activas y no se pulsaron botones durante el intervalo. Otra toma narrativa quedó registrada 31,77 s después de la primera. Faltan imágenes intermedias para distinguir la película de posibles transiciones.

En Shred, 2928 de los 3140 intervalos entre fotogramas del optimizado quedaron cubiertos por muestras con cero bytes leídos de E. La mediana de esos 2928 intervalos fue **49,02 ms**. Todos superaron los **33,33 ms** disponibles a 30 FPS. El tiempo habitual de renderizado y presentación también debe bajar.

## Cambios de Kyty en Frank, 8 de diciembre de 2026

Cuando crece un array de texturas compatible, Frank copia las capas existentes desde la imagen de Vulkan y sube desde memoria invitada sólo las capas nuevas. La copia conserva los cambios que hizo la GPU en las capas anteriores. El código comprueba el formato y la disposición de los mipmaps antes de usar esta ruta. Cuando añade un nivel de mipmap además de capas, utiliza la subida completa. [Propuesta original #2716](https://github.com/KytyPS5/KytyPS5/pull/2716)

Frank también cuenta los bytes que ocupan las imágenes retiradas de la caché mientras la GPU aún puede utilizarlas. Si esos bytes superan la cuarta parte del umbral de presión de la caché, el emulador espera a la GPU en un límite entre comandos para poder liberar memoria. Una imagen que todavía tenga una referencia sigue contando hasta que se destruye. [Propuesta original #2717](https://github.com/KytyPS5/KytyPS5/pull/2717)

Se compiló el emulador en Release. Las pruebas Vulkan `texture_cache_array_growth` y `texture_cache_retired_image_release` pasaron en la RTX 4060 con `KYTY_RECORD_THREAD=0` y con `KYTY_RECORD_THREAD=1`. Verifican los texels de las capas 7 a 9, los bytes subidos y la vida de las imágenes al dibujar o despachar cómputo indirecto.

También se recompiló la base `62264ab2` y se compararon los mismos diez controles. En ambas compilaciones pasaron los kernels de tiling y el solapamiento de mipmaps. Los otros ocho controles reprodujeron los mismos fallos en la caché de funciones de shader, la política de formatos de render target o el cambio de asociación de stencil.

### Back In Action en la RTX 4060

Cada versión empezó en una copia idéntica del autoguardado de Back In Action, con FG apagado. En Shred, ambas capturas muestran a Wolverine frente a los mismos tres enemigos y las 190 muestras de resolución interna de cada ensayo dieron 640 × 360. El peor segundo es el mínimo sobre todas las ventanas móviles de un segundo. El recorrido completo incluye las transiciones entre los tres tramos.

| Tramo | Duración | FPS de Frank | FPS con #2716 y #2717 | Peor segundo de Frank / con cambios | Pausa máxima de Frank / con cambios |
| --- | ---: | ---: | ---: | ---: | ---: |
| Shred | 192 s | 17,29 | 16,97 | 11 / 5 | 377 / 728 ms |
| Primer ataque | 36 s | 15,31 | 14,39 | 10 / 8 | 236 / 290 ms |
| Combate siguiente | 48 s | 16,67 | 14,15 | 10 / 0 | 232 / 1050 ms |
| Recorrido completo | 307,72 s | 16,98 | 16,32 | 10 / 0 | 425 / 1050 ms |

En ninguna de las dos versiones hubo un segundo móvil con 30 FPS. Se midió primero la versión con cambios y después el control. La precarga de 974 MiB, anterior al arranque, tardó respectivamente 182,21 s y 5,53 s. En los 307,72 s medidos, ambas recibieron las mismas entradas, pero al final del combate el control estaba en un camino sin aviso y la versión con cambios mostraba un enemigo y «Leap Attack». En Shred, el control tuvo mayor media y menos tirones en esta prueba. La diferencia de escena limita la comparación del combate. [Mediciones por versión y tramo](mediciones-4060-2026-12-08.csv)

La compilación de control corresponde a `62264ab2` y tiene SHA-256 `afc99bc18425585448cee1eb96a688f70dd3b6319c53ba4eff4834ee837a0c00`. El ejecutable con ambos cambios tiene SHA-256 `a1ed545d8bb1d3efcbcbbd3be9377d7dc7724a44f5e03792493e153be023e592`.

### Última prueba del 8 de diciembre

Con el mismo ejecutable, guardado y caché se activó `KYTY_INDIRECT_REPLAY=1`. En 307,72 s se presentaron 4975 fotogramas, con **16,17 FPS de media**, 6 fotogramas en el peor segundo y una pausa máxima de 593,68 ms. Shred dio 17,27 FPS, el primer ataque 13,42 y el combate siguiente 12,73. Ninguna ventana móvil de un segundo alcanzó los 30 FPS. Los 46 informes del motor mostraron dibujos preparados para reutilizar. Ninguno registró una reutilización efectiva. Con la opción apagada, el mismo ejecutable había dado 16,32 FPS de media. [Datos de los tres ensayos](mediciones-4060-2026-12-08.csv)

En una partida privada distinta, la primera cinemática de Logan y un nuevo autoguardado de Back In Action confirmaron el inicio de la campaña. Queda pendiente medir esa cinemática durante un intervalo identificado de 30 segundos. También queda pendiente ejecutar la regresión de búferes tras corregir su filtro de CTest. El primer intento terminó en una comprobación antigua de shaders antes de llegar a la regresión. La prueba de colas paralelas se canceló antes de arrancar.

## Qué se midió el 5 de diciembre de 2026

En Back In Action se usó una copia del mismo autoguardado. El juego marcó 640 × 360 internos en Shred. Los recorridos largos incluyen 192 s en ese aviso, 36 s desde el primer ataque, otros 48 s de combate y las transiciones entre estos tramos. Se calcularon las medias con las presentaciones reales y el tiempo transcurrido. La columna de peor segundo cuenta los fotogramas en la ventana móvil menos favorable.

| Recorrido largo | Duración | FPS medios | Peor segundo | Pausa máxima |
| --- | ---: | ---: | ---: | ---: |
| Control con la precarga corregida | 307,72 s | 15,07 | 4 | 711,50 ms |
| Primera pasada sin el reloj diagnóstico por búfer | 307,72 s | 17,28 | 0 | 1127,78 ms |
| Repetición con el mismo ejecutable | 307,72 s | 15,09 | 6 | 378,76 ms |
| Diagnóstico final de tirones | 307,72 s | 15,98 | 4 | 810,27 ms |

En el primer ataque las dos pasadas del mismo ejecutable dieron 16,47 y 12,89 FPS. El tramo adicional entre Leap Attack y el aviso de parada llegó a 11,32 FPS de media durante nueve segundos. La campaña completa sigue pendiente de verificación. [Datos por escena](mediciones-4060-2026-12-05.csv)

En la medición final la pausa más larga ocurrió al salir de Shred. De los 810 ms entre imágenes, el emulador contabilizó 800 ms dentro del procesamiento de comandos y 2 ms esperando a la GPU. En la ventana de disco que incluyó esa pausa, el proceso registró cero lecturas y el HDD leyó 0,005 MiB. En otro tirón de 519 ms, la espera de GPU sí sumó 344 ms. El tiempo que se pasó dentro de una función incluye el tiempo en que el hilo pudo estar desprogramado. Falta localizar el coste dentro de esa ruta. Ninguna ventana móvil de un segundo del recorrido final alcanzó 30 FPS.

## Cambios guardados

- Frank inicializa la tabla de recursos antes de arrancar los trabajadores que precalientan los shaders. El informe de tiempos por fotograma permite localizar los tirones. Se conserva la prueba que evita dos consultas de reloj por obtención de búfer cuando las estadísticas están apagadas.
- La caché experimental de viewport y scissor se activa con `KYTY_VIEWPORT_CACHE=1`. El modo `stats` contó 4 096 000 dibujos desde el arranque y evitó el 81,59 % de las actualizaciones de viewport y el 80,99 % de las de scissor. En el recorrido corto de 123,30 s se midieron 13,40 FPS de media y seis en el peor segundo. La comparación larga con la caché activada y desactivada quedó pendiente.
- La revalidación del código de funciones de shaders se guarda aparte en la rama `prueba/validacion-funciones-shader`. Las pruebas de la caché de expansión pasaron. La ejecución más amplia todavía encontró fallos en tres comprobaciones de render.
- El primer arranque limpio de campaña llegó a la selección del lector de pantalla. El controlador privado ya reconoce la opción de conservarlo activo. La comprobación con imágenes archivadas pasó. Falta medir la primera escena de juego desde esa ranura vacía.

## Herramientas

Para reproducir la optimización guiada por perfiles con la configuración Release local de Windows, `python tools/lab-4060/pgo.py check` comprueba la cadena de compilación. La etapa `train <nombre>` guarda el control y el entrenador en `_Build/bench-4060/pgo/<nombre>/manifest.json`. El controlador privado acepta `--binario-verificado <entrenador> <sha256> --entrenar-pgo --precarga-leap --sin-capturas-intermedias`. Después, `pgo.py optimize <nombre> --profile <ensayo>/back-in-action.profraw` verifica el ensayo, construye el optimizado y restaura las opciones habituales de compilación. [Herramienta](../tools/lab-4060/pgo.py)

Desde la raíz del repositorio, `python tools/benchmark.py frametimes --help` muestra cómo analizar una traza. `python tools/lab-4060/verificar_viewport.py --check-mutants` comprueba la caché con un controlador simulado y requiere un compilador g++ compatible con C++20 y las cabeceras Vulkan del submódulo. Los scripts de medición y control están en [tools/lab-4060](../tools/lab-4060).

Para recuperar el controlador en el laboratorio existente, se copian sus fuentes a `KytyPS5-Frank-v0.5/estabilidad-5-20261205/` junto a los ensayos anteriores, y se define `KYTY_LAB_CACHE_ROOT` con la carpeta local de cachés del NVMe. El controlador de Windows utiliza Python, pywin32, psutil, NumPy y Pillow. Para reconocer las escenas necesita las capturas de referencia privadas, el autoguardado de prueba y la instalación local del juego. El análisis de una traza existente se puede ejecutar por separado con `python tools/lab-4060/pausa_fotograma.py --help`.

Para comprobar el perfil interno, ejecuta desde el laboratorio instalado `python -B esperar_roblox.py --diagnostico-perfil 30` y después `python -B esperar_roblox.py --diagnostico-perfil 60` con la misma compilación. Cada arranque solicita su perfil y `-dump-settings` en una copia privada del archivo de inicio. Termina en la pantalla de título, al registrar una revisión válida o al cumplirse 150 segundos de observación. El resumen privado `diagnostico-perfil.json` enumera las salidas nuevas que pueden revisarse.

Revisa el contexto en los registros o archivos del ensayo. Si contiene una sección identificada como ajustes efectivos con ambos valores, puedes registrar la evidencia con `python -B diagnostico_perfil.py ENSAYO ARCHIVO_RELATIVO LINEA_INICIAL LINEA_FINAL --confirme-estado-efectivo`. El fragmento incluye la cabecera y ambas asignaciones. La revisión guarda la procedencia, la huella del fragmento y los dos valores. Ante declaraciones de opciones, argumentos de inicio o un formato desconocido, el resultado queda inconcluso. Para confirmar el cambio se esperan `kPS5_30` y `kPS5_60X` respectivamente, ambos con `Shared.OverridePerfSpec=true`. Los tiempos de estos dos arranques corresponden al diagnóstico.
