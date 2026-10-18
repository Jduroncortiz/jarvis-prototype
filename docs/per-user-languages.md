# A: idiomas por cuenta

Base #47 `063c921ec89b362d45beea87683a1b539dc994a8`, rama
`codex/per-user-languages`. Entrega independiente de voz continua y biblioteca.

## Uso y almacenamiento

Antes del login: selector Español / English (preferencia no secreta del
navegador). Tras login prevalece la cuenta. En Mi cuenta hay dos selectores
independientes: interfaz y respuesta predeterminada, inicialmente `es`.
`GET/POST /api/languages` solo admite `ui` y `response` de la cuenta autenticada,
exige Origin/CSRF para escritura; no acepta propietario desde el navegador.
Tabla aditiva `language_preferences`, versión 1, transacción repetible; no
reescribe mensajes ni modifica opciones del modelo o preferencias ajenas.

El proveedor recibe el idioma por petición, preservando turnos y roles.
Las instrucciones explícitas de idioma/traducción prevalecen. No se traduce
ni repara a posteriori su salida. Las herramientas renderizan nuevos datos
en el idioma efectivo; las fechas ISO conservan su significado y zona local.
Los nombres propios y fuentes no se traducen con sustituciones genéricas.
Cada turno nuevo guarda su idioma para reproducirlo con la voz correspondiente.
Los mensajes anteriores sin metadatos conservan la voz española original.
Whisper base recibe `es`/`en` de la preferencia del propietario, sin cambiar
un campo mutable compartido ni descargar nada durante una petición.

## Voces fijadas

Se mantiene `config/voice.json`. La voz inglesa está en `config/voice-en.json`:
Piper 1.3.0 GPL-3.0-or-later, ONNX Runtime CPU 1.20.1; LJSpeech medium,
repositorio de voces MIT, conjunto LJ Speech de dominio público según su
[ficha fijada](https://huggingface.co/rhasspy/piper-voices/blob/c10ece1aade47bb51c153c893d14e5bf8e5b7117/en/en_US/ljspeech/medium/MODEL_CARD).
Revisión `c10ece1aade47bb51c153c893d14e5bf8e5b7117`.
ONNX 63 531 379 bytes, SHA-256
`6f52a751e2349abe7a76735eb09dc1875298c77ea2342ffd2fef79ff81b87f22`;
config 4 972 bytes, SHA-256
`141d612cc0a95ed7efc1ca936b845c2364967f2e9217c5dbfcf69fc4d6c65860`.
Falta/integridad inválida produce indisponibilidad controlada, nunca fallback
a español o nube. El texto se conserva.

## Actualización y prueba física

Primero seguir [descubrimiento y respaldo](language-voice-library-design.md).
Conservar exactamente la lista y orden de Compose del contenedor real;
reconstruir la imagen efectiva de reconocimiento, no sustituirla por Voice.
No ejecutar bootstrap ni regenerar CA, secretos o certificados.

Instalar explícitamente la voz inglesa en el **directorio de voces ya montado**,
obtenido de `docker inspect "$WEB" --format '{{json .Mounts}}'` (no confundir
voces con `/srv/data/jarvis/models`):

```bash
python3 scripts/prepare_voice.py --directory /ruta/real/de/voces --language en
# No reemplaza artefactos existentes distintos. El usuario del servicio debe
# poder leerlos; no cambiar propietarios de todo /srv/data recursivamente.
PYTHONPATH=src python3 -m unittest discover -s tests
git diff --check
# Usar el array DC obtenido de las etiquetas, no una lista supuesta:
"${DC[@]}" config
"${DC[@]}" build jarvis-web jarvis-tools
"${DC[@]}" up -d
curl --fail https://jarvis.home/ready
```

Dos cuentas: ES/ES y EN/EN; repetir con UI EN/respuesta ES. Comprobar recarga,
reinicio, error de permisos, todas las páginas, reloj, previsión con fecha,
instrucción de traducir para un turno y el historial antiguo intacto.
Probar voz inglesa instalada y ausente, negaciones y cifras; probar STT de
grabaciones humanas ES/EN y ambos GGUF. No equiparar audio sintético a micrófono.
Restaurar SHA/imágenes/lista Compose guardados; conservar la tabla aditiva o
restaurar el respaldo con web detenido si hiciera falta. No borrar volúmenes.

## Validación

Windows Python 3.13: suite completa, 378 pruebas correctas en 189,238 s;
después se añadieron dos regresiones de voz y las 8 pruebas de idioma pasaron
en 6,860 s. Playwright Edge: 1280×900 y 390×844, persistencia, controles EN,
historial Unicode intacto y sin desbordamiento; emulación, no Android humano.
Compose básico e integrado local/app/tools/search/voice/recognition:
`config --quiet` correcto en Windows. `git diff --check` correcto.
Repetición completa final Windows: **380 correctas en 196,292 s**.
Capturas: [escritorio](language-evidence/desktop.png),
[móvil emulado](language-evidence/mobile.png).
Muestras Piper sintéticas: [ES](language-evidence/es.wav),
[EN](language-evidence/en.wav); todavía sin evaluación humana de naturalidad.

WSL Ubuntu: 380 pruebas, **8 fallos**, no suite verde: siete dependen del
ejecutable `docker` que es un stub de Docker Desktop sin integración WSL
(comando directo confirma indisponibilidad). Uno fue polling de disponibilidad,
0,597 s frente a 0,5 s, durante ejecución simultánea del ensayo GGUF. Repetida
aisladamente la clase completa: 8 pruebas correctas en 3,273 s, sin cambiar
el umbral ni atribuir una causa demostrada. Se mantiene esta primera observación.

Ensayo local real en i9-12900H/WSL, entradas sintéticas, árbol de desarrollo
sobre #47 (informes declaran `worktree_dirty=true`): ambos GGUF, cuatro casos
cada uno, idioma efectivo correcto 8/8, cero truncamientos/timeouts.
1,5B: 4,37–7,13 s; 4B: 13,58–15,18 s. El 1,5B incumplió dos frases en el
caso EN y produjo afirmaciones defectuosas/repetitivas sobre la Luna en ES;
**idioma correcto no implica calidad aceptada**. Se conservan entradas
efectivas, tokens, respuestas y métricas en `docs/language-evidence/`.

Piper ES/EN reales, dos muestras sintéticas: TTS 2,80/2,66 s, RSS de worker
175956/196972 KiB; Whisper base real 17,82/16,61 s, RSS muestreada
378800/378720 KiB. Conserva negaciones y cifras en estas dos muestras, con
diferencias de puntuación/números escritos. No es benchmark, p95 ni prueba de
naturalidad; no mide inicio de audio en navegador. Las muestras son sintéticas,
no grabaciones ni transcripciones privadas.

Reproducir localmente (con entorno y artefactos fijados ya preparados):

```bash
PYTHONPATH=src python scripts/probe_languages.py \
  --profile qwen2.5-1.5b-instruct-q4_k_m --models /ruta/modelos \
  --llama-binary /ruta/llama-server --output /ruta/nueva/languages-15b
# Repetir con --profile qwen35-4b-hauhaucs-q4km y otro directorio de salida.
PYTHONPATH=src python scripts/probe_languages.py --voices /ruta/voces \
  --recognition-models /ruta/whisper --whisper-binary /ruta/whisper-cli \
  --output /ruta/nueva/languages-speech
```

Docker daemon local no disponible: build/arranque de esta iteración pendientes.
Las confirmaciones físicas del usuario son de #47, no de este código nuevo.
No se declara aceptación de precisión, naturalidad o rendimiento en el i7.
