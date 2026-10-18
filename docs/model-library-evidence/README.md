# Evidencia C, sin aceptación física

Solo entradas sintéticas, artefactos públicos y cuentas temporales. No se
publican exportaciones privadas, contraseñas ni claves de servicio.

## Pruebas controladas

Windows Python 3.13: 403 pruebas, 207,079 s, correctas con una omisión
(symlink sin privilegios en Windows). Linux/WSL Python 3.12: 403 pruebas,
208,335 s, siete fallos del cliente Compose que es un stub sin integración
Docker Desktop. Se conserva [la salida completa](linux-suite.txt), no se
declara verde. Gestor/API aislados en Linux: 20 correctas, 7,983 s, incluidos
enlaces simbólicos. La prueba Compose añadida después pasa en Windows con
las dos combinaciones, local y LAN/HTTPS.

Repetición final integrada: **Windows 404 pruebas en 219,751 s, correctas con
una omitida** ([salida](windows-final.txt)). **Linux 404 en 210,057 s, nueve
fallos de invocación Compose**, incluidos los dos subcasos del nuevo test;
ningún otro fallo ([salida](linux-final.txt)). No se ocultan los fallos WSL.
`config --quiet` básico, integrado y LAN/HTTPS: códigos 0/0/0 en Windows.
Idiomas ES/EN y aislamiento se repitieron con la biblioteca: Edge escritorio
y móvil correctos. FSM Node: diez escenarios correctos, sin timers pendientes.

Cobertura: hash/tamaño/GGUF erróneos, montaje/identidad, rutas/destinos, espacio,
cancelación/limpieza, propietario/idempotencia, caída entre publicación y registro,
respuesta de activación perdida, reconciliación histórica, escritura fallida,
cuotas persistentes, escritor único, artefactos compartidos, protecciones de
activo/rollback y separación de credenciales antes de leer el cuerpo.
Se conservan las regresiones anteriores de cuentas, contexto, voz y supervisión.

Edge/Playwright, 1280×900 y 390×844: registro de un cuarto perfil sintético,
respuesta HTTP perdida, recarga sin duplicar, instalación/activación controladas,
protección de eliminación y cuenta normal de solo lectura. Detalles abiertos
se conservan al refrescar; sin errores JS ni desbordamiento horizontal.
Capturas [escritorio](desktop-header.png), [móvil emulado](mobile-header.png),
[metadatos escritorio](desktop.png), [metadatos móvil](mobile.png).
No es Android físico ni una descarga real desde el navegador.

## Ensayos reales locales

Host i9-12900H, WSL Ubuntu 24.04, sin Docker; **no i7-3770**. Binario
llama.cpp fijado `8bb3cf0d216a5ae48360179f2931daf284be4d01`, compilación CPU
conservadora existente. Pesos originales intactos; almacén de desarrollo.
El script omite solo el requisito de bind mount en este ensayo, lo declara
en el informe y no acepta `/srv/data`.

Los [intentos 1](attempt-1.json) y [2](attempt-2.json) fallaron esperando
ready del 1,5B (120 y 15 s). No fueron negativas del modelo. `/props`
publica la plantilla efectiva sin el LF terminal del GGUF: SHA fuente
`d5495a1e…` frente a efectivo `4e991836…`. Se verificó el código del commit
de llama.cpp y se añadió un mapa de **esos hashes exactos y ese commit**;
no se acepta cualquier variación de espacios ni se debilita salud/alias/contexto.

[Ensayo real 1,5B → 0,5B → 1,5B](real-15b.json), árbol de desarrollo
identificado por SHA base y huella de fuentes, `worktree_dirty=true`:

| Acción | Segundos |
| --- | ---: |
| Descargar y verificar 491400032 bytes | 47,217 |
| Activar 0,5B con disponibilidad confirmada | 11,323 |
| Volver al 1,5B | 24,565 |
| Eliminar 0,5B | 0,215 |
| Descargar/reinstalar de nuevo | 46,746 |

Generación real «Say hello in one sentence.»: «Hello!», stop, 272/3 tokens,
primer texto 2,242 s, total 2,297 s. Muestra `/proc` VmRSS/VmHWM 587800 KiB.
Tras cerrar/reabrir gestor: instalado. No demuestra calidad general, p95,
memoria de pico del despliegue ni rendimiento del i7. No envía la conversación
a HF; las únicas consultas externas son metadatos y descarga públicos.

## Pendiente y limitaciones

No hay daemon Docker local: `docker info` falla al abrir `docker_engine`;
build/arranque/concurrencia real de contenedores pendientes. Las comprobaciones
Compose validan configuración, no ejecución ni red física. La evidencia del
usuario sobre #47 (4B, Whisper base y HTTPS) no valida A/B/C.

Faltan pruebas físicas de idiomas, micrófono/altavoz humano, Android, continuidad,
naturalidad, latencia/recursos con 4B y gestor, instalación/rollback/reinicio
en el i7. Familia/plantilla admitidas no equivalen a AVX comprobado allí.
Catálogo limitado a las familias/plantillas/Q4_K_M descritas, no HF universal.
Se mantienen incidentes históricos Windows HTTP 10053 y Whisper small -9,
sin causa demostrada ni cambios de Origin/CSRF para esconderlos.
