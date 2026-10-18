# B: sesión de voz semidúplex

Rama `codex/continuous-voice`, depende de A/#48
`a0a6fb323d407117cedbc13bdbae0bb46664f5dc`, a su vez sobre #47. No modifica
PR anteriores ni despliega remotamente. Se conserva `/` y revisión manual.

## Contrato y límites

`/conversation`: iniciar explícitamente, escuchar, fin de intervención por VAD,
STT local, envío por la **misma API de chat y clave idempotente**, respuesta
guardada autorizada, Piper y reproducción; después escucha de nuevo.
Estados separados: preparado, escuchando, transcribiendo, respondiendo,
hablando, pausado y error. Los estados de audio no reemplazan errores del chat.
La transcripción enviada permanece visible; Corregir la lleva al editor para
un turno nuevo, sin reescribir mensajes ya guardados.

Silero v5 en el navegador, mediante `@ricky0123/vad-web` 0.0.27, commit
`7563d6d77ef871d4a021287bf1749b487227d282` (ISC; modelo Silero MIT),
ONNX Runtime Web 1.22.0 (MIT). `config/vad.json` fija URLs de paquetes,
integridad SHA-512, tamaños y SHA-256 de cada asset/licencia. Instalación
explícita durante build, nunca CDN o descarga implícita durante una petición.
Solo WASM CPU, un hilo; no WebGPU. API comprobada en ese paquete: márgenes en
milisegundos, `AudioNodeVAD`, `onSpeechRealStart`, `submitUserSpeechOnPause`.

Pregrabación 800 ms, margen de silencio 1400 ms, voz mínima 400 ms;
umbrales 0,70/0,35. No es reconocimiento por energía ni una inferencia del LLM.
Los frames RNN se serializan, cola máxima 12; sobrecarga termina explícitamente
en vez de descartar sílabas. Drenaje de captura máximo 2 s. Se cierran pistas,
nodos/contextos y sesiones ORT mediante `release`, también al cancelar carga.

Es **semidúplex**, no barge-in acústico: no hay micrófono durante STT, generación
ni TTS. Interrumpir cancela la respuesta y permite volver a hablar tras liberar
la operación. No se declara control de eco para escucha simultánea.
Espera sin voz 20 s; máximo de intervención 30 s (corte de seguridad previo);
audio excesivo no se envía ni se presenta como intervención completa.
Sesión máxima 10 min/20 intervenciones, además de presupuestos originales por
turno/tarea. Los errores no reintentan ni reinician la escucha automáticamente.

Pausa/fin/salida/logout/cambio de conversación/segundo plano invalidan la
generación de sesión y cancelan STT, chat y audio pertinentes. Resultados
tardíos no se insertan en otra conversación. Recarga no reinicia el micrófono.
Los envíos sin ACK se reconcilian mediante la clave persistida; no se deduplica
por texto ni se vuelve a enviar automáticamente un turno sin confirmar.
Android en segundo plano pausa; **no se promete escucha con pantalla bloqueada**.
Si el navegador bloquea audio automático o falta la voz adecuada, queda el texto
y la sesión se detiene. ES/EN y el GGUF siguen siendo selecciones independientes.

## Medición y comprobaciones

Diagnóstico desplegable por ciclo: estimación VAD de último frame vocal y
demora de fin, duración de audio, STT cliente/servidor, generación y primer
contenido, primer audio tras solicitud TTS y tras fin VAD. La estimación VAD
no es una anotación humana ni TTFT del GGUF. Métricas de modelos reales de A
no se suman como si fuesen una ejecución física integrada de B.

Windows: suite completa **383 pruebas correctas en 185,164 s**; focalizadas
FSM/assets/streaming/multiusuario 21/21 y contratos idiomas/UI/STT/TTS 26/26.
FSM Node: 10 escenarios controlados, duplicados, dos turnos, silencio,
audio excesivo, errores, inicialización/transcripción/TTS tardíos y limpieza.
Playwright Edge con **VAD real**, audio Piper sintético ES, STT/LLM/TTS
controlados: varias intervenciones sin Enviar, 1280×900 y 390×844; IDs únicos,
micrófono cerrado durante reproducción, pausa y corrección. Silencio y ruido
blanco determinista: cero llamadas a STT/chat. Segundo plano se simula mediante
evento/estado del documento; no es Android físico. Sesiones ORT/pistas/nodos y
temporizadores comprobados al detener; no prueba ausencia universal de fallos.
Compose integrado y `git diff --check` correctos. Docker daemon no disponible.

Capturas y métricas finales se conservan en `docs/continuous-voice-evidence/`.
En el último ciclo completo sintético: fin VAD estimado 1470/1472 ms,
STT cliente 379/372 ms, generación controlada 978/1090 ms, primer audio tras
petición TTS 675/688 ms (escritorio/móvil emulado). No son cifras del 4B ni
Whisper reales. Capturas: [escritorio](continuous-voice-evidence/desktop.png),
[móvil](continuous-voice-evidence/mobile.png).

La regresión manual detectó una carrera real: el indicador del micrófono se
ponía a falso mientras grababa. Corregido el orden (pausar sesión antes de
abrir captura manual). La repetición pasó en ambos tamaños; el selector del
ensayo HTTP inseguro se acotó al aviso principal al existir también el manual.
Una ejecución sobre el fixture compartido agotó la espera del login; no se
atribuye una causa demostrada ni se relajaron límites. Repetir cada archivo de
QA con un fixture nuevo, evitando acumular intentos de login entre ensayos.
Son ensayos sintéticos, no rendimiento de Whisper/4B/Piper en el i7.
Siguen pendientes precisión humana, pausas naturales, ruido real, altavoces,
Android físico, latencia y memoria integrada con ambos GGUF. Se conservan
los incidentes históricos Windows HTTP y Whisper small `-9`, sin causa inferida.

## Reproducir y actualizar

```bash
PYTHONPATH=src python -m unittest discover -s tests
node tests/browser/voice_cycle.cjs
python scripts/prepare_vad.py --directory /ruta/de/ensayo/vad
```

Para QA de navegador usar el servidor sintético `tests/browser/serve_chat_navigation.py`
con `JARVIS_TEST_RECOGNITION=1`, `JARVIS_TEST_VOICE=1`,
`JARVIS_TEST_CONTINUOUS=1`, `JARVIS_VAD_DIR` al directorio verificado y
`PYTHONPATH=src:tests`; únicamente en desarrollo. Preparar los tres WAV con
`tests/browser/prepare_vad_audio.py` (`--noise`, `--silence` para los controles),
`npm ci --prefix tests/browser` y ejecutar allí `node continuous_voice.cjs`.
Estos flags **no** forman parte del despliegue de producción.

En el i7, primero [descubrir overlays, respaldar y guardar imágenes/SHA](language-voice-library-design.md).
Con el array `DC` real, conservar recognition después de voice y verificar que
la imagen efectiva sigue siendo Recognition. No regenerar CA ni bootstrap:

```bash
"${DC[@]}" config --quiet
"${DC[@]}" build jarvis-web
"${DC[@]}" up -d
curl --fail https://jarvis.home/ready
curl --fail https://jarvis.home/health
```

En escritorio y Android, abrir `https://jarvis.home/conversation` con CA ya
confiada. Probar tres turnos naturales, pausa intermedia, silencio, ruido,
negaciones, interrupción del 4B, logout, cambio de conversación y segundo plano.
Repetir ES/EN y con ambos GGUF; incluir respuesta de Open-Meteo autorizada y
voz ausente. Registrar todos los errores, métricas separadas y
`docker stats --no-stream` como muestra puntual, no p95. No aceptar solo mocks.

Restauración: detener web, conservar respaldo posterior si hay nuevos turnos,
volver al SHA/imágenes y **lista Compose real guardada** de A/#47. No eliminar
Whisper/Piper/GGUF, certificados, secretos, cuentas ni volúmenes. La sesión
continua no añade una migración del historial.
