# #54: publicación estable de voz

Corrección exclusiva de `codex/voice-progressive-latency`, desde
`153b4a418ab62ed20ed2e0bc64fcffeeb0b9a914`. #51–#53 no se modifican.
Sin merge, cierres ni despliegue remoto. No cambia modelos, prompts, contenido,
presupuestos LLM, Piper/Whisper/VAD, artefactos ni overlays.

## Reproducción y causa comprobada

Proveedor TTS controlado y API HTTP real: pendiente ``Ejemplo: `Hola. Mundo``
y final «Ejemplo: `Hola. Mundo` no se lee. Esta frase sí.». En la base la
regresión nueva falla: HTTP 200 en lugar de 409 mientras el código está abierto.
El motivo no es Piper ni el GGUF: la preparación regex emitía un backtick abierto,
lo eliminaba al cerrar y recalculaba los índices; la cola comprobaba cantidad,
no identidad. Esa reproducción usa datos sintéticos, no transcripciones privadas.

## Contrato corregido

`spoken(..., final=False)` prepara solo un prefijo seguro con un escáner acotado,
no una sustitución regex retrospectiva. Una construcción abierta retiene su
contenido; las frases anteriores siguen progresando. Se conserva el margen
conservador de la última frase hasta que exista continuación o `stop`.
No se completa ni reformula lo generado. Un formato abierto al terminar produce
`voice_markdown_incomplete`, no un recorte silencioso ni una lectura de código.

SQLite guarda publicaciones versión 1 por propietario/conversación/mensaje:
fuente, idioma, prefijo de segmentos y fallo, si existe. La creación es aditiva,
transaccional y repetible; no reescribe cuentas, mensajes o preferencias.
El lock corto del store coordina snapshot/publicación/borrado, nunca síntesis ni
esperas de red. Una fuente idéntica usa lo ya publicado, sin reanalizar/escribir
el texto en cada comprobación del proceso Piper. Borrar el mensaje elimina la
publicación por trigger. Recargar el servicio conserva índices y fallos.

Cada identidad SHA-256 incluye versión, propietario, conversación, mensaje,
idioma, índice y texto NFC. `GET .../speech/{message}` devuelve versión y
manifiesto `{index,id}`, sin texto ni destinos del cliente. `/api/voice` valida
`segment_id` y devuelve `X-Jarvis-Segment-ID`; conserva la llamada antigua por
índice, pero con la misma publicación inmutable. La cola comprueba el prefijo
completo del manifiesto y la identidad del audio **antes de encolarlo**.
No deduplica por texto: dos frases iguales con índices distintos se leen ambas.

Cambiar contenido anterior, idioma o fuente terminal, o alterar un segmento,
produce `voice_source_changed` persistente para ese mensaje: detener y explicar,
sin resetear índices, repetir audio o forzar al LLM. Se acepta normalización
canónica/añadir una marca combinante al sufijo aún no publicado; la publicación
sigue en NFC. Se revalida durante y después de TTS. Una síntesis fallida o
cancelada no invalida un prefijo estable ni cancela el chat: el texto termina
y se conserva íntegro. No hay nuevos permisos, secretos, comandos ni red.

## Markdown de lectura

Es un subconjunto deliberado para voz, **no un renderizador CommonMark completo**:

- Código en línea: runs de backticks con cierre de longitud idéntica; excluido.
- Bloques: fences de al menos tres backticks/tildes al principio de línea
  (hasta tres espacios), cierre del mismo carácter/longitud igual o mayor en
  línea propia; código indentado con cuatro espacios/tabulador también excluido.
- Enlaces inline `[etiqueta](destino)` con paréntesis balanceados, escapes y
  título entre comillas: leer etiqueta, nunca destino. Las imágenes se excluyen.
  No se visita ninguna URL. Autolinks y URLs HTTP(S) desnudas se excluyen.
- Énfasis con runs coincidentes de asteriscos/guiones bajos y tachado `~~`:
  conservar contenido, quitar marcas; retener mientras falta cierre.
  Los delimitadores dentro de palabras no se reinterpretan como énfasis.
- Escapes de puntuación: el carácter escapado es literal, no abre código/enlace.
  Prefijos de cabecera, cita y viñeta simple se omiten; `[[...]]` se considera
  anotación de presentación y se excluye. Cabeceras heredadas exactas mantienen
  el contrato de `presented()`.
- HTML y referencias de enlace `[etiqueta][id]`/definiciones no se interpretan:
  `voice_markdown_unsupported`. Sintaxis sin cerrar: error explícito al terminar.
  No se interpreta LaTeX, tablas, extensiones o listas complejas como estructuras;
  su texto ordinario no obtiene semántica especial. No se garantiza gramática
  lingüística universal ni interpretación completa de Markdown arbitrario.

Un `!`, prefijo de URL o cabecera aún incompleto no se usa como evidencia de que
la frase anterior ya está fijada. Puntuación huérfana al excluir código/imagen
no renumera segmentos; números, unidades y negaciones se conservan. UTF-8/NFC,
tildes y ñ no se convierten a versiones sin diacríticos para hablar.

Límites: fuente 65 536 caracteres, preparación 20 000, profundidad 16,
64 segmentos, 6000 caracteres por segmento; errores explícitos al superarlos.
Se mantienen cola de dos audios/una síntesis, WAV 8 MiB, servidor 60 s/cliente
65 s y sesión de lectura 360 s. No hay truncamiento silencioso ni reintentos
de síntesis incierta. Los límites de voz no amplían el deadline del LLM.

## Pruebas reproducibles

```powershell
$env:PYTHONPATH='src;tests'
$env:PYTHONIOENCODING='utf-8'
python -m unittest test_voice_segments test_stable_speech test_speech_queue test_voice
python -m unittest discover -s tests
node tests/browser/speech_queue.cjs
git diff --check
```

`test_stable_speech`: corpus inocuo de código, enlaces, escapes, formatos abiertos,
URLs, imágenes, cabeceras, indented code, unidades y Unicode; carácter a carácter
y particiones 2/3/7/31. HTTP real comprueba cada publicación/relectura, identidad,
recarga, cambios de fuente durante TTS, CSRF, propietarios, límites y borrado.
Cola completa Node con HTTP real y TTS controlado: índices en orden una sola vez,
texto esperado sin código, inicio antes del terminal; audio de ese test es
simulado, no un navegador ni Piper. Otras pruebas ejercitan pausa/reanudación,
cancelación y audio con identidad equivocada o manifiesto modificado.

La comprobación de navegador/Piper usa el fixture y entorno fijados de
[la guía integrada](mobile-recovery-voice.md), `node voice_latency.cjs after`:
Edge/Playwright, VAD y Piper reales; micrófono de referencia pública y STT/LLM
controlados. Se registran cuatro segmentos/turno, primer audio frente al final,
peticiones y recursos finales. No equivale a ambos GGUF o Whisper reales.
[Resultados y revisión concreta de ejecución](stable-speech-evidence/README.md);
las mediciones del 19 de octubre siguen siendo históricas.

Otros escenarios de Edge: fixture limpia con `JARVIS_TEST_VOICE=1`,
`JARVIS_TEST_RECOGNITION=1`, `JARVIS_TEST_CONTINUOUS=1`, sin PERF/REAL_PIPER:
desde `tests/browser`, `node speech_protocol.cjs` y `node voice_failure.cjs`.
El primero altera solo un manifiesto en la respuesta de test para probar el
consumidor; no modifica texto o permisos del servidor. No atribuir ese fallo
inyectado al modelo ni confundir audio controlado con Piper real.

Archivos de implementación: `src/jarvis/voice/{markdown,segments,service,base}.py`,
`src/jarvis/interfaces/{account_http.py,continuous_voice.js,speech_queue.js,voice_ui.py}`
y `config/i18n-en.json`. Regresiones:
`tests/{test_stable_speech,test_voice_segments,test_speech_queue,test_voice}.py`,
`tests/browser/{stable_speech_http,speech_queue,speech_protocol,voice_latency}.cjs`.
Guía integrada enlazada en `docs/mobile-recovery-voice.md`; contrato y resultados
en este archivo y `docs/stable-speech-evidence/`. No cambian Compose ni requisitos.

## Actualización y restauración física

**No ejecutada remotamente.** Seguir íntegramente los bloques de
[actualización/restauración](mobile-recovery-voice.md#actualización-del-i7-conservar-los-12-overlays):
sudo Docker, `.env.local` explícito, lista/orden de los **12 archivos** verificados,
respaldo privado consistente, comparación de entorno/perfil/rutas, `umask 022`,
reconstruir únicamente web. Conservar CA/HTTPS existentes, biblioteca, cuentas,
historial, preferencias, modelos y voces. No activar otro modelo, reinstalar CA,
recrear estado o ejecutar `down -v`. Cerrar/reabrir las pestañas tras actualizar
para cargar juntos el nuevo manifiesto, cola y consumidor de voz.

La nueva tabla privada viaja en el respaldo SQLite. No necesita una migración
destructiva ni descargar modelos. Rollback por SHA/imagen anterior según la guía,
conservando mensajes recientes y sin restaurar automáticamente SQLite. La tabla
aditiva puede quedarse, pero retroceder a `153b4a4` **reintroduce este defecto**:
no usar lectura progresiva allí como si siguiera corregida.

Opcional, tras desplegar: pruebas HTTP controladas en un contenedor de QA aislado,
sin estado, secretos, red externa, puertos, privilegios o socket Docker:

```bash
# Usar WORK y DC del bloque verificado de los 12 overlays, no reconstruirlos aquí.
mapfile -t TEST_IMAGES < <("${DC[@]}" images -q jarvis-web)
test "${#TEST_IMAGES[@]}" -eq 1
sudo docker run --rm --network none --read-only --cap-drop ALL \
  --security-opt no-new-privileges:true --tmpfs /tmp:rw,nosuid,nodev,size=256m \
  --workdir /app -v "$WORK/src:/app/src:ro" -v "$WORK/tests:/app/tests:ro" \
  -v "$WORK/config:/app/config:ro" -e PYTHONPATH=/app/src:/app/tests \
  --entrypoint python "${TEST_IMAGES[0]}" -m unittest test_voice_segments test_stable_speech
# Node puede no estar instalado en esa imagen: registrar la omisión de la cola.
# Todo TTS de esos tests es controlado; no mide Piper ni el rendimiento del i7.
```

Aceptación pendiente en el i7 y Android: dos cuentas/HTTPS, varios turnos y frases
con código/enlaces y texto ordinario; comprobar lo realmente guardado/producido,
IDs inmutables en Network, exclusión de código y orden sin repetición/omisión.
Pausa/reanudar, detener, recargar, cerrar sesión y fallo TTS sin detener texto.
Pedir varias frases inocuas sin herramientas y registrar inicio de audio **y**
fin de generación, no solo `stop`. Probar ambos GGUF cuando el operador los
active voluntariamente, sin cambiar el perfil para aparentar rapidez.
Medir fases, CPU/memoria (`sudo docker stats --no-stream`, muestra puntual),
coste de verificación/carga Piper y efecto con 4B. Naturalidad, latencia acústica
y rendimiento no están aceptados por una suite simulada o por el i9.
