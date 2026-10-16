# A: texto y lectura separados

Base exacta de #44: `9292f0fad59d756facc610dba8c0be8ec10e9341`.
Rama `codex/clean-response-speech`. PR separado, en borrador, sin despliegue.

La cabecera del coordinador ya no forma parte del texto generado ni guardado.
Su procedencia se guarda en la evidencia del turno y se muestra como nota
compacta. Piper conserva motor, artefactos y voz. Las filas antiguas no se
migran: `display_content` es una proyección NFC, mientras `content` conserva
el original. Solo se separa una cabecera exacta al inicio de la respuesta;
citas, menciones posteriores y advertencias semánticas no se eliminan.
No se corrigen nombres, cifras ni respuestas del modelo mediante sustituciones.

## Pruebas

```bash
PYTHONPATH=src:tests python3 -m unittest test_response_presentation test_voice test_conversation_completion -v
node tests/browser/voice.cjs
git diff --check
```

La prueba de navegador requiere el servidor efímero, no cuentas reales:

```bash
PYTHONPATH=src:tests JARVIS_TEST_VOICE=1 JARVIS_TEST_INLINE=1 python3 tests/browser/serve_chat_navigation.py
# En otro terminal: cd tests/browser && npm ci --ignore-scripts && node voice.cjs
```

No hay reescritura del historial ni bypass de propietario. Se prueba incertidumbre,
negación, tildes/ñ compuestas y descompuestas, cabecera sola y código sin texto
legible. Las pruebas con audio sintético no demuestran naturalidad de Piper.

## Operador: actualización y restauración

Seguir el respaldo consistente y descubrimiento de **los overlays reales** en
[la guía de #43](clarification-progress-delivery.md#actualizar-y-restaurar-en-el-i7).
Usar esta rama y el SHA completo publicado del PR. Detener escritores antes de
copiar SQLite; conservar `.env.local`, origen, CA, secretos, voces y modelos.
No bootstrap, `down -v` ni sustitución de los overlays LAN/HTTPS externos.
Construir/recrear `jarvis-web` con el mismo proyecto y lista `-f`; no requiere
cambiar runtime, Piper ni esquema SQL. El agente no ejecuta comandos remotos.

Antes de recrear, guardar `git rev-parse HEAD` y los IDs de imágenes anteriores.
Después comprobar `/health`, `/ready` y:

```bash
sha256sum src/jarvis/presentation.py src/jarvis/voice/service.py src/jarvis/core/sessions.py src/jarvis/interfaces/chat_page.py
dc exec -T jarvis-web sh -c 'sha256sum /app/src/jarvis/presentation.py /app/src/jarvis/voice/service.py /app/src/jarvis/core/sessions.py /app/src/jarvis/interfaces/chat_page.py'
```

`dc` debe ser la función de la guía que conserva proyecto, entorno y overlays.
Abrir una respuesta nueva y otra antigua, escuchar/pausar/detener, recargar y
comprobar el original por API. Otra cuenta y un administrador no deben leerla.
Para restaurar, detener escritores, respaldar también el estado posterior,
volver al SHA e imágenes anteriores y recrear con la lista original de overlays.
No borrar artefactos ni respaldos. Si se restaura estado, hacerlo consistentemente
con la copia previa y conservar aparte los turnos nuevos.

Validación física de esta revisión en i7, ambos GGUF y Piper: pendiente.

Resultados locales: 20 pruebas focalizadas correctas (10,997 s, Windows/Python
3.13). Edge real con Playwright: 1280×900 y 390×844 correctos, audio sintético,
pausa/reanudación sin segunda síntesis, cancelación, recarga, sin overflow ni
errores JavaScript. Capturas locales en `tests/browser/.validation/voice-*.png`.
`git diff --check` correcto. No se ejecutó Piper real ni Docker en esta entrega.
