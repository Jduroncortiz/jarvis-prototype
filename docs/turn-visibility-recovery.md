# Recuperación visible del turno y voz

PR de UI separado sobre #59 corregido (`3e62d2cb68840e9fbb55d3b5ab4cc5196f570fd0`),
que depende de #58 (`2194eae914f0d3a46b0874886f4ee861c822e926`). No modifica esos
PR ni #51–#54, modelos, muestreo, límites LLM, secretos, esquemas u overlays.
Todos siguen en borrador; no hay merge, cierres o despliegue remoto.

## Hallazgos y cambios

Los MHT privados tienen mensajes en el DOM, pero no demuestran su visibilidad,
el SHA instalado ni el origen STT de una transcripción. No se publican los archivos,
sus transcripciones o el JSON original. El estado `conversation_followup` sin
consultas se aborda en #58, no se atribuye al motor ni a SafeSearch.

Reproducción local con Edge real, página y cuentas sintéticas: a 390×632,
Voz/Revisión manual abierta/editor expandido dejaban 63,8125 px de historial.
El panel de voz ocupaba 227,1875 px. Es un mecanismo reproducible, **no** prueba
de que explique por completo las capturas. Se acota voz y compositor (desplazables)
y se reservan al menos 96 px de historial. El seguimiento evita terminar mostrando
sólo controles/diagnóstico bajo el texto. No desplaza a quien lee mensajes anteriores.
Viewport se recalcula al volver, rotar o restaurar la página.

Selecciones tienen identidad antes de cualquier espera de limpieza: una respuesta
o error antiguo no puede sustituir la selección nueva. Un GET fallido conserva
la instantánea válida. Regresar del segundo plano recupera por conversación/turno
guardado incluso con un stream aún abierto; no hace otro POST. Texto/Voz comparten
permiso explícito y endpoint. Audio/captura se detienen al salir y los callbacks
obsoletos no pueden reproducir mensajes de otra conversación. No se reactiva el
micrófono automáticamente al volver.

La vista mantiene el bloqueo de envío/reset si el mensaje aún figura pendiente,
aunque una consulta separada de operaciones ya diga inactiva. Una prueba de
recuperación esperaba sólo esa inactividad y observó una instantánea intermedia;
ahora exige además el terminal guardado antes de comparar el texto completo.

La transcripción original opcional y el texto corregido se guardan sólo al enviar,
por el contrato privado de #58. Es procedencia reportada por el cliente, no audio
ni confianza STT certificada. El borrador no enviado no se convierte en evidencia.
Los enlaces se anotan como propuestos, búsquedas generadas, encontrados, leídos
o fuentes utilizadas. Ninguna etiqueta promete verificación independiente. El
texto original permanece íntegro; las URLs del modelo no se ejecutan ni se vuelven
enlaces clicables automáticamente. No se añaden filtros temáticos.

## Reproducir localmente

Dependencias existentes: Python y `tests/browser/package-lock.json` (Playwright
fijado), Edge instalado y assets VAD locales ya preparados según la guía de voz.
No descarga modelos durante peticiones. Terminal 1 (Bash):

```bash
PYTHONPATH=src:tests JARVIS_TEST_VOICE=1 JARVIS_TEST_RECOGNITION=1 JARVIS_TEST_CONTINUOUS=1 JARVIS_VAD_DIR="$PWD/.validation/vad-assets" python3 tests/browser/serve_chat_navigation.py
```

Terminal 2, desde el repositorio:

```bash
node tests/browser/turn_visibility_recovery.cjs
node tests/browser/mobile_navigation.cjs
PYTHONPATH=src:tests python3 -m unittest discover -s tests -q
git diff --check
```

Windows usa PYTHONPATH `src;tests`; definir las variables anteriores con `$env:`.
La prueba nueva usa navegador real y dispositivos de captura simulados; proveedor,
herramientas, STT y TTS controlados. Hace hit testing y comprueba rectángulos de
texto dentro del viewport, no sólo DOM. Evidencias sintéticas locales en
`.validation/turn-visibility/`; no contienen las conversaciones privadas.
Las pruebas de latencia/voz reales del i7 y las suspensiones del SO móvil están
pendientes; eventos de visibilidad simulados no prueban suspensión física.

## Guía física y restauración

Usar [guía única](web-physical-validation.md), **dentro de tmux**, rama
`codex/turn-visibility-recovery` y SHA completo publicado. Primero contrastar
checkout/archivos del contenedor; los MHT no identifican revisión. Extraer runner
y corpus sin tocar checkout; comparar ambos perfiles auto/manual 192 en una
sesión autenticada por tanda. Conservar todos los fallos y esperas separados.
La guía respalda estado, imágenes, dotenv, registro y CA; exige 12 overlays reales
en orden y `sudo docker compose --env-file .env.local`. La integración desde #54
construye sólo web/tools y recrea SearXNG. Si ya está #59 comprobado, el operador
puede limitar el cambio de UI a web; no reconstruir runtime/Piper/Whisper/ingress
ni regenerar CA, cambiar perfil, secretos o rutas. Rollback de código/imágenes
no restaura automáticamente SQLite antigua ni elimina mensajes nuevos.

Con una cuenta de prueba y otra de aislamiento, en escritorio y móvil:
1. Pregunta general → corrección → identificación de una canción pública → enlace,
   en ES/EN y Texto/Voz. Conservar transcripción original/corrección. Verificar
   permisos aparte de consultas/pasos; candidatos inciertos no son hechos.
2. Leer/transformar texto con URL/instrucciones citadas: cero consultas por esos
   datos. Solicitar documentación primaria: obligación externa conservada.
3. Respuesta lenta: cambiar conversación, Texto/Voz, pestaña/segundo plano/regreso,
   recarga y atrás/adelante. Comprobar texto **visible**, selección y conteo de
   mensajes, POST único y ninguna voz de otra conversación. Probar editor ampliado,
   panel manual abierto, teclado móvil y rotación. Errores conservan la vista válida.
4. Medir por separado inferencias, herramientas, transporte, texto y audio. El fallo
   físico anterior network_error a 38545 ms y total_seconds 103,4651 sigue sin causa
   demostrada; no se elimina de la baseline ni se resuelve aumentando timeouts.

Abortos HTTP Windows al esperar 403 por Origin inválido siguen siendo un pendiente
independiente. No se relaja Origin/CSRF ni se convierten abortos en rechazos HTTP
correctos. Pasar mocks o navegador de Windows no acepta GGUF/Piper/calidad/rendimiento
ni recuperación física del i7. Resultados de esta revisión se registran en el PR.

## Resultados locales

- Núcleo final #58: 47 focalizadas correctas en 34,959 s tras corregir caducidad.
  Suite integrada posterior: **475 pruebas, 474 correctas y 1 omitida**, 372,576 s.
  La omisión es symlink Windows sin privilegios. No implica que se haya resuelto
  el aborto intermitente HTTP Windows: el ensayo anterior tuvo un WinError 10053
  esperando HTTP 503 de migración no iniciada; se conserva su traceback en el
  informe del núcleo. Origin/CSRF y sus expectativas siguen intactos.
- UI/API/idiomas/voz/segmentos/geografía: 36 correctas, 28,389 s antes del último
  ajuste de bloqueo visual pendiente. Ese ajuste se verifica además en la prueba
  de navegador nueva, sin alterar presupuestos o producción para obtener verde.
  Tras ese ajuste: UI/navegación/idiomas/contrato/geografía/guía, 33 correctas
  en 24,599 s, incluida validación de Compose y sintaxis Bash.
- `turn_visibility_recovery.cjs`: correcto en ES/escritorio y EN/móvil. Selección
  lenta/error antiguo, limpieza asíncrona lenta, GET fallido, cambio de modo y
  pestaña, eventos de visibilidad/restauración, reload/back/forward, envío único,
  texto visible, aislamiento, audio obsoleto rechazado, metadatos de enlace,
  transcripción original/corregida y permiso explícito en voz y texto.
- Historial con editor expandido/voz: 383 px a 1280×900; 154,6875 px a 390×632;
  96 px a 390×500 y 844×390. Hit testing confirma texto visible en todos. Son
  dimensiones de un corpus sintético, no percentiles ni aceptación física móvil.
- `mobile_navigation.cjs`: correcto. `turn_recovery.cjs`, fixture TRANSPORT:
  stream perdido + GET con plazo 8 s, auto/desactivado, back/reload y watchdog
  acelerado sólo en el test; ningún POST duplicado. Watchdog de producción intacto.
- `voice_failure.cjs`: el error TTS deja terminar texto, no cancela LLM y libera
  cola/controladores/timers. El primer ensayo descubrió el chequeo de identidad
  prematuro (antes de vincular ID optimista al SSE start), corregido conservando
  el rechazo de otras conversaciones. No se debilitó el test de fallo TTS.
- `continuous_voice.cjs`: escritorio/móvil, VAD Silero real, micrófono simulado,
  STT/LLM/TTS controlados; dos ciclos, pausa y limpieza. Silencio y ruido: cero
  envíos STT/chat. No son Piper, Whisper ni GGUF reales ni prueba de naturalidad.
- Compose base y los 11 overlays versionados: `config` correcto; el duodécimo es
  privado del operador y se exige en la guía. Bash de los bloques y diff --check
  correctos. Docker daemon ausente (`docker_engine` no existe): sin build/arranque
  o integración real Docker, sin consultas externas nuevas ni SSH remoto.

Los MHT originales conservan sus hashes previos tras el trabajo. Los artefactos
de navegador son sintéticos; no se publican los informes privados originales.

Capturas de Edge, no del teléfono/i7 del usuario:

![Escritorio con datos sintéticos](evidence/turn-visibility/desktop-1280x900.png)
![Móvil simulado 390×632 con datos sintéticos](evidence/turn-visibility/mobile-390x632.png)
