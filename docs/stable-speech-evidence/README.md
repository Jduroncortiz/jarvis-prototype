# Evidencia de la corrección #54

21 de octubre de 2026. Implementación `161c9f894ec7005b9a65bb358b65756d1fdc5784`,
desde `153b4a418ab62ed20ed2e0bc64fcffeeb0b9a914`. Los heads de #51–#53
permanecen intactos. Todas las solicitudes/cuentas publicadas son sintéticas.
Sin exportaciones, transcripciones, cookies, contraseñas o audio privados.

## Resultado comprobado

- Regresión HTTP contra la base, antes de editar implementación: falla `200 != 409`
  en la primera petición con código inline abierto. Un proveedor TTS controlado
  recibió texto que debía retenerse. No es una prueba de Piper ni del GGUF.
- Corrección: 23 pruebas focalizadas correctas, 69,868 s. HTTP real autenticado,
  propietario/CSRF, persistencia, índices/identidades, cambio durante TTS, formatos
  abiertos/cerrados, Unicode, cancelación, error, limpieza y texto inmutable.
- 11 familias, 784 prefijos HTTP carácter a carácter y 55 combinaciones de
  familia/partición (1/2/3/7/31); cada prefijo
  publicado debe coincidir con lo ya ofrecido y con el resultado esperado.
  Repetir literalmente una frase produce identidades distintas por índice,
  no se deduplica por texto. Límites y formatos no admitidos dan error explícito.
- Cola Node y HTTP real: manifiesto, solicitud autenticada de cada segmento,
  cabecera de identidad y contenido recibido por el proveedor; índices 0–3,
  una sola vez, antes del terminal, sin leer el código. Audio/temporización de
  reproducción de ese test **simulados**, no navegador ni Piper.
- Cola Node: cinco escenarios originales y seis nuevos; pausa/reanudar, límites,
  cancelación, IDs cambiados con igual cantidad, audio equivocado, manifiesto
  incompleto/malformado, TTS fallido y cero recursos de cola al terminar.
- Tres `docker compose ... config --quiet` correctos. Daemon Docker ausente
  (`docker_engine` pipe no existe); esto no valida build, arranque o integración.

- Suite completa final contra `161c9f8`: **426 pruebas, OK, una omitida**, 309,562 s.
  No elimina ni explica el fallo Windows de la primera ejecución, conservado abajo.
- Edge real, móvil emulado: [manifiesto alterado con igual cantidad](browser-protocol.json)
  produce aviso explícito, detiene audio sin repetir y deja terminar el texto.
  [Captura](protocol-mobile.png). [TTS 503](voice-failure.json) también conserva
  el texto y termina con cero cancelaciones LLM y cero recursos de cola pendientes.
  STT/LLM/TTS de esos dos escenarios son controlados, no motores reales.

## Navegador y Piper reales

Windows/i9-12900H (14 cores/20 threads), Edge/Playwright 1.62.1, Python 3.12
del venv de QA; Piper 1.3.0, ORT 1.20.1 CPU, voces/artefactos fijados existentes.
VAD Silero real con WAV públicos ES/EN; STT controlado (0,2 s) y LLM controlado
(cuatro frases, 1,5 s entre frases). Sin GGUF/Whisper, micrófono humano ni GPU.
No se ejecutaron otras suites simultáneamente durante esta medición.

Por turno, ms. STT/generación son duraciones; primer audio y total parten del
final VAD. `playing` es un evento real del navegador, no una medición acústica:

| Turno | STT | Generación completa | Primer audio | Total |
| --- | --- | --- | --- | --- |
| ES 1 | 349,1 | 6260,8 | 5740,6 | 14199,4 |
| ES 2 | 356,1 | 6265,5 | 5643,4 | 14120,5 |
| EN 1 | 349,2 | 6304,5 | 5579,7 | 14119,5 |
| EN 2 | 351,6 | 6249,7 | 5893,6 | 14739,7 |

Dos sesiones, cada una con dos turnos automáticos y cuatro mensajes nuevos,
cuatro segmentos/turno en índices 0–3, 16 identidades esperadas/recibidas
coincidentes, cero llamadas duplicadas y cero recursos de cola al acabar.
Se comprueba captura preparada antes de listening y todas las pistas detenidas.
Piper observó por segmento verificación 0,28–0,34 s, carga 1,08–1,33 s,
worker 1,23–1,58 s y pico 156,1–180,1 MiB. No es memoria conjunta con el 4B.

Primer turno: navegador/contexto VAD de sesión nuevo; segundo reutiliza VAD y
reabre captura. Piper es un proceso nuevo por segmento, no un motor residente.
No se vació caché del SO ni se atribuye arranque frío de máquina. Cuatro turnos
no permiten afirmar p95, calidad, fluidez o mejora universal de rendimiento.

Datos finales [ES](browser/es.json), [EN](browser/en.json), identidades
[ES](browser/es-identities.json)/[EN](browser/en-identities.json), vídeos
[ES](browser/es.webm)/[EN](browser/en.webm), capturas
[ES](browser/es.png)/[EN](browser/en.png). El [ensayo inicial](browser-initial/es.json)
y su [EN](browser-initial/en.json) también se conservan: pasó antes de añadir
los controles explícitos de selección inicial/vacío. La tabla corresponde a la
repetición con el harness corregido. Las mediciones del 19 de octubre no se
reescriben ni se presentan como esta ejecución.

## Fallos conservados

La primera suite completa: 426 pruebas, 313,076 s, **un error y una omitida**.
WinError 10053 al comprobar un Origin inválido en administración de servicios;
[traceback y 403 esperado](windows-suite-error.txt). No se cambió ese test ni se
relajó Origin/CSRF. Una repetición no demuestra que el problema TCP esté resuelto.
La omitida requiere creación de symlinks sin privilegios, no disponible en Windows.

Durante desarrollo, el corpus detectó también el `!` parcial de una imagen y
puntuación huérfana que retiraban/reindexaban prefijos. Se corrigieron sin relajar
las aserciones. Se añadieron prefijos de URL/cabecera a las regresiones.
El primer harness de cola HTTP usaba fetch de Node, que reescribió Host y fue
rechazado; se cambió **el cliente de test** a `http.request` con Host/Origin reales,
no el servidor. La fixture anterior de código tenía un cierre de fence seguido
de URL en la misma línea: ahora usa Markdown válido y además comprueba que un
cierre inválido termina explícitamente sin leer código.

El nuevo test de navegador falló inicialmente `3 != 2`: inventario comprobado
en la fixture mostró la conversación recién creada vacía y «Fuentes historicas»
con roles user,user,assistant (incluía su usuario sembrado). El harness había
creado por API mientras la selección inicial seguía cargándose; no era una
duplicación de mensajes por el servidor. Se espera ahora la selección inicial,
se fija el ID creado y se exige historial vacío antes de enviar. El escenario
de error pasa; la medición Piper se repite además con esos controles explícitos.

## Límites y aceptación

Navegador real, Piper real, VAD, STT/LLM controlados y i7 se documentan por separado.
No hay aún aceptación física del i7, Android, micrófono/altavoz humanos, calidad
de ambos GGUF, Whisper, naturalidad o rendimiento. El trabajo no cambia sus
artefactos, opciones o políticas. Persisten límites/errores anteriores, incluido
Whisper small -9 y el aborto Windows; no se declaran resueltos por estos tests.

[Contrato Markdown, comandos y guía física de 12 overlays](../stable-speech.md).
No merge, cierre de issues/hitos ni despliegue remoto.
