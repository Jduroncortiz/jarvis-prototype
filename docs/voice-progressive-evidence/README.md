# Evidencia integrada A–C, 19 de octubre de 2026

Implementación C `4da6d4ad61b74d00b45759ebe9999140a518fac3`, sobre B
`8290284fcd295e6aad15a34489ac5abf62e03c88` y A
`1a9104c6ff3fa80765167c546be88d78f060cfe4`. #51 permanece intacto.
La referencia anterior de latencia es B `2d0f5e8bc5eefd0f3a907021e45090046da95a66`;
la propagación posterior conserva ese código de transporte y añade la protección
de creación/selección de A. Los resultados posteriores identifican la integración.
Datos, cuentas y audios publicados aquí son **sintéticos/públicos**. Ni MHT,
captura Android, transcripciones privadas, credenciales ni audio humano.

## Comprobaciones

- Suite integrada final Windows/Python 3.13: **417 pruebas, OK, 1 omitida**, 257,577 s.
  La omitida necesita crear symlinks sin privilegios, no disponible en Windows.
  No se amplió ningún timeout de red/LLM para conseguir este resultado.
- A: 31 pruebas focalizadas OK; [tap móvil, vídeo y resultado](../mobile-navigation.md).
- B: 31 pruebas OK; [reader perdido, GET 8 s, watchdog y comparación](../turn-transport-recovery.md).
- C: 25 pruebas focalizadas OK; propiedades/índices de segmentos, Unicode,
  negaciones/unidades/código, cola, errores, Origin/CSRF, FSM y shell.
  Node: 10 escenarios originales FSM +2 nuevos; 5 escenarios de cola de audio.
- Tres `docker compose ... config --quiet` correctos: básico, integrado con
  voz/reconocimiento/biblioteca, integrado LAN/HTTPS. No son pruebas Docker de ejecución.
- Guía: 3 bloques Bash (`bash -n`) y 3 bloques Python compilan sintácticamente;
  no se ejecutó el despliegue. `git diff --check` correcto.

VAD real Silero v5/ORT con artefactos verificados: ocho casos acústicos. Sí/no y
pausa de 600 ms dentro de frase en ES/EN producen un único final por VAD; ruido
no produce turno; silencio 25 s mantiene listening con idle=0 hasta detener
explícitamente. En este ensayo no se llamó a STT/chat (0/0). No se sustituyeron
frames reales por callbacks sintéticos. Las referencias se generan localmente
con Piper fijado a partir del corpus público de `prepare_voice_references.py`.
No acredita precisión Whisper humana ni ausencia universal de falsos positivos.

## Medición antes/después

Windows/i9-12900H, 14 cores/20 threads, Python 3.12 en venv aislado; Piper 1.3.0,
ORT 1.20.1 CPUExecutionProvider y voces existentes ES davefx/EN ljspeech,
revisiones/checksums de `config/voice*.json`. Ruedas Windows fijadas con hashes
contrastados con PyPI, sin sustituir los requisitos Linux de producción.
No GPU, APIs de IA, fallback ni cambio de modelo. STT **simulado** (0,2 s) y
LLM **simulado** (4 frases × 1,5 s), VAD y Piper **reales**.

Mismo fixture/corpus ejecutado contra copia aislada de B y C. No mide coste
real de planificación, prefill, generación 1,5B/4B o competencia de CPU con GGUF.
Ese coste se registra por separado en B con proveedor controlado y sigue
requiriendo prueba de los GGUF reales. No se anuncia fluidez del i7.

Por turno, milisegundos: STT/generación son duraciones de fase; primer audio y
total parten del final VAD. Antes, sobre B indicado arriba:

| Idioma/turno | STT cliente | Generación completa | Primer audio playing | Total |
| --- | --- | --- | --- | --- |
| ES, 1 | 341,8 | 6203,3 | 8753,1 | 16339,4 |
| ES, 2 | 356,0 | 6216,0 | 8744,0 | 16330,1 |
| EN, 1 | 352,9 | 6206,4 | 8925,3 | 17029,2 |
| EN, 2 | 347,8 | 6200,9 | 8991,7 | 16899,4 |

Después, sobre la implementación C indicada arriba, sin otras suites simultáneas:

| Idioma/turno | STT cliente | Generación completa | Primer audio playing | Total |
| --- | --- | --- | --- | --- |
| ES, 1 | 366,0 | 6280,0 | 5752,0 | 14069,4 |
| ES, 2 | 392,6 | 6317,6 | 5383,9 | 13339,9 |
| EN, 1 | 461,0 | 6281,6 | 5911,6 | 14500,3 |
| EN, 2 | 377,6 | 6281,6 | 5846,4 | 14549,6 |

Cada sesión posterior: dos peticiones de chat y dos de STT, cuatro segmentos
por respuesta, índices 0–3, cero recursos de cola tras finalizar.
El audio empieza antes del texto completo en este corpus; no se afirma que
lo haga para toda respuesta. No se calculan p95 con cuatro observaciones.

Datos y vídeos sintéticos: antes [ES](before/es.json), [EN](before/en.json),
[vídeo ES](before/es.webm), [vídeo EN](before/en.webm); después
[ES](after/es.json), [EN](after/en.json), [vídeo ES](after/es.webm),
[vídeo EN](after/en.webm). Los JSON incluyen fases, apertura/preparación de
micrófono, tiempos de generación, métricas por segmento y recursos finales.
Reproducción visual final [ES](after/es.png), [EN](after/en.png).

Referencias acústicas públicas: [sí](samples/es-yes.wav), [no](samples/es-no.wav),
[pausa](samples/es-pause.wav), [yes](samples/en-yes.wav), [no EN](samples/en-no.wav),
[pause](samples/en-pause.wav), [corpus/hashes](samples/manifest.json),
[ocho casos VAD](vad-result.json). El VAD se probó con las referencias cortas
y la sesión continua con referencias públicas ES/EN de `docs/language-evidence`.
No son grabaciones del usuario ni pruebas de pronunciación aceptadas por él.

Turno 1 es frío **de sesión** (nuevo navegador/contexto VAD), turno 2 reutiliza
VAD y reabre micrófono. No implica arranque frío de máquina/caché del SO ni
modelo Piper residente: cada síntesis crea un proceso. Se registran carga/
verificación y memoria por segmento, no solo el primer audio. Las muestras
preliminares C mostraron verificación 0,22–0,39 s y carga 1,06–1,28 s. Los 16
segmentos finales observan verificación 0,17–0,33 s, carga 1,02–1,30 s, worker
1,19–1,52 s y pico de worker 155,5–179,1 MiB. Segmentar añade trabajo aunque
solape etapas. Se conserva cada observación, no memoria integrada del 4B.

`playing` acredita el evento de reproducción del navegador sobre audio Piper
no vacío, no una medición acústica humana del primer sonido. Naturalidad,
altavoz/eco, interrupciones y conversación espontánea requieren evaluación real.

## Fallos intermedios y límites

Dos ejecuciones focalizadas fallaron con WinError 10053 al esperar rechazo
403/401 de headers enviando el cuerpo completo. Se conserva
[traceback y resultado esperado](windows-boundary-errors.txt). Es distinto del
AbortSignal del MHT. Hipótesis compatible: respuesta/cierre temprano mientras
el cliente sigue enviando un cuerpo que no se va a leer; no se atribuye a un
antivirus/componente concreto ni se declara eliminado en producción.
El harness ahora anuncia Content-Length y envía solo headers en comprobaciones
de rechazo previo a lecturas, como ya hacía MultiuserTest. Si Origin/CSRF fallan,
el test no obtiene el 403 esperado. No se relajó ninguna comprobación del servidor.

La primera auditoría VAD se detuvo en login de bob, que esa fixture no crea;
se corrigió la rotación para usar sus dos cuentas, sin quitar rate limits.
La primera generación de referencias no exportó PYTHONPATH al worker; se fijó
el entorno del script de QA, no el motor ni sus artefactos. No son pruebas
fallidas del VAD ni de compatibilidad física del i7.

La primera regresión continua quedó en ready, cero turnos y sin métricas:
crear conversación habilitaba prematuramente voz sobre la selección anterior;
al completar la creación se detenía aquella sesión. No era un fallo de VAD.
Se corrigió en A y se propagó a B/C: ejecución bloqueada hasta confirmar la
selección y una selección posterior prevalece sobre una creación lenta.
Después pasan tap móvil y voz continua escritorio/móvil (dos turnos), pausa,
segundo plano, salida, silencio y ruido. El [escenario TTS 503](voice-failure.json)
conserva el texto completo, cero cancelaciones LLM y cero controladores/timers/audio
pendientes. Sesiones [móvil](continuous-mobile.json) y
[escritorio](continuous-desktop.json), STT/LLM/TTS controlados y VAD real.

La matriz UI (dos roles × dos idiomas × dos tamaños) pasó sus ocho combinaciones.
La primera ejecución posterior de `ui_workspace_behaviour.cjs` reutilizó por
error esa fixture: falló `2 !== 0` al comprobar que Alice era una cuenta sin
mensajes. Los dos mensajes procedían del corpus anterior, no de otra cuenta.
Con fixture nueva pasan los [once escenarios](ui-behaviour.json), sin cambiar
aserciones de aislamiento ni límites de login. La [regresión táctil integrada](integrated-mobile-navigation.json)
incluye creación lenta y selección posterior. Se inspeccionaron capturas de
escritorio/móvil: sin desbordamiento horizontal ni superposición del compositor.

Pendientes: daemon Docker (pipe docker_engine inexistente), build/health/red
Docker integrados; Android/teclado/permisos/autoplay/micrófono humano; ambos
GGUF y Whisper reales en el i7; carga concurrente con 4B, calidad/naturalidad y
rendimiento. Hay GGUF locales pero el binario fijado es Linux y Ubuntu WSL no
está registrado. Piper Windows se probó aparte, no se infiere compatibilidad
AVX del i7 desde el i9. Los incidentes anteriores Whisper small -9 y límites
de la biblioteca/voz permanecen documentados, no aceptados por estos ensayos.

Segmentación usa puntuación conservadora; frases sin frontera completa esperan
o producen limitación de voz, nunca se completa/reformula la respuesta para
aparentar éxito. El texto sigue disponible con fallos TTS. No hay garantía de
respuestas universales, fluidez, fondo móvil o gramática TTS universal.

[Guía exacta de actualización/restauración de los 12 overlays](../mobile-recovery-voice.md).
Sin merge, cierres, despliegue remoto o aceptación física automática.
