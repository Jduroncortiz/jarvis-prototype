# C: conversación por voz local

Rama `codex/local-voice-conversation`, dependiente de B (#46), A (#45) y #44
exacto `9292f0fad59d756facc610dba8c0be8ec10e9341`. Los cuatro PR permanecen
separados; esta entrega no modifica #44, no hace merge ni despliega servidores.

## Diseño y límites

`/` conserva chat escrito; `/conversation` usa **el mismo** historial, sesión,
preferencias, idempotencia, API y coordinador. Solo cambia el compositor:
Hablar → detener → transcribir localmente → revisar/corregir → Enviar.
No se envía texto automáticamente, no hay detección de fin de frase, wake word,
otro agente ni reconocimiento del navegador conectado a la nube.

Captura AudioWorklet mono, máximo30 s; conversión PCM WAV16 kHz/16 bits antes
de subir. El WAV y los buffers viven solo durante la operación. No se persisten
audio ni transcripciones en DB/logs; únicamente el texto revisado que el usuario
decide enviar entra en el historial. El navegador exige contexto seguro y permiso.
Pendiente sin permiso, denegación, dispositivo ausente y STT no instalado tienen
estado propio; nunca destruyen ni sustituyen el estado del chat.

Contrato `RecognitionProvider`: audio, deadline/check/cancel → `Transcript`
con texto/tiempo/duración/métricas. Sustituible sin cambiar Qwen, coordinador o
`SpeechProvider`/Piper. Un proceso efímero; concurrencia1, cola0, 60 s absolutos
incluyendo verificación, WAV≤960128 bytes, JSON solo STT≤1300000 bytes; los demás
endpoints conservan64 KiB. Sesión/Origin/CSRF antes de leer y otra vez después.
Rechazo previo a leer para longitudes inválidas; nada de URLs/rutas/modelos
arbitrarios del cliente. Un propietario no cancela ni transcribe en otra cuenta.

Silencio energético y salida vacía/marcadores no se envían al coordinador.
El reconocimiento puede equivocarse en nombres, cifras o negaciones: no los
«corrige» otro modelo ni se declara precisión universal. Mostrar y revisar es
parte del contrato. Fallo de TTS no modifica respuesta ni transcripción.

Al grabar se detiene la reproducción; no se puede escuchar mientras el micrófono
está abierto. Cancelación, cambio/eliminación de conversación, salir, revocar o
abandonar la página liberan recursos. Un permiso resuelto tardíamente también
cierra sus tracks. La API tiene cancelación privada por UUID, sin socket Docker
ni privilegios. Hijo recolectado antes de borrar archivos temporales privados;
sin stdout/stderr de transcripción. POSIX CPU60 s, AS2 GiB, archivos128 KiB,
64 descriptores, dos threads; contenedor1536 MiB para base+Piper+web. No se
instala small por defecto. Su ensayo es temporal y no acepta coexistencia bajo
ese límite. Estado/progreso de chat y audio siguen separados.

## Artefactos fijados y licencia

[whisper.cpp1.7.6, commit a8d002cfd879315632a579e73f0148d06959de36](https://github.com/ggml-org/whisper.cpp/tree/a8d002cfd879315632a579e73f0148d06959de36),
MIT. Imagen Python3.12Bookworm por digest
`34386ef0cb081344d7ec1c103ba398e6e9f64e9ab3a1509accc92a4e24a07258`.
Dependencias Python/Piper conservan versiones y hashes existentes. Los paquetes
apt del compilador se resuelven al construir; no se afirma bit-reproducibilidad
entre compiladores/distribuciones. Se conserva el hash de **cada binario construido**.

[Conversión GGML multilingüe, revisión5359861c739e955e79d9a303bcbc70fb988958b1](https://huggingface.co/ggerganov/whisper.cpp/tree/5359861c739e955e79d9a303bcbc70fb988958b1),
metadata MIT; modelos originales [Whisper MIT](https://github.com/openai/whisper/blob/main/LICENSE).
No son `.en`, que no sirven para el corpus español.

| Modelo | Bytes exactos | SHA-256 |
| --- | --- | --- |
| base (inicial) |147951465|`60ed5bc3dd14eea856493d334349b405782ddcaf0028d4b5df4088345fba2efe`|
| small (comparación) |487601967|`1be3a9b2063867b937e64e2ec7483364a79917e157fa98c5d94b5c1fffea987b`|

Elección inicial base por tamaño/coste de carga menores, sustitución sencilla y
revisión humana obligatoria; no por una supuesta precisión aceptada del i7.
`config/recognition.json` fija revisión, licencia, tamaños, hashes y opciones.
No hay descargas en una petición; el operador las autoriza con el preparador.
Antes de cada Popen se verifican el modelo y el binario contra el audit readonly.

Compilación conservadora: `-march=x86-64 -mtune=generic`, native/AVX/AVX2/FMA/
F16C/BMI2/AVX512/AMX y backends GPU apagados; sin OpenMP ni descarga CURL.
`build_recognition.py` verifica commit, opciones reales de CMakeCache, cada
comando de compilación y desensamblado sin VEX/EVEX/FMA/BMI2; falla si alguna
opción no es efectiva. Conserva compile_commands y auditoría con tamaño/hash.
Esto no prueba las bibliotecas del SO ni el binario Debian en el i7. Los flags
físicos del i7 AVX sinAVX2/FMA no equivalen a aceptación del ejecutable.

## Pruebas reproducibles

```bash
PYTHONPATH=src:tests python3 -m unittest test_recognition test_voice test_response_generation -v
PYTHONPATH=src python3 -m unittest discover -s tests -q
bash scripts/validate_linux.sh
git diff --check
PYTHONPATH=src:tests JARVIS_TEST_RECOGNITION=1 JARVIS_TEST_VOICE=1 JARVIS_TEST_INLINE=1 python3 tests/browser/serve_chat_navigation.py
# Otro terminal: cd tests/browser && npm ci --ignore-scripts && node conversation_voice.cjs
```

Edge usa un **dispositivo sintético**, no accede al micrófono físico. Captura WAV
real en AudioWorklet, STT/TTS controlados; permiso denegado/dispositivo ausente
inyectados solo en el test. No se desactiva la seguridad del navegador. La prueba
local usa loopback seguro; HTTP LAN inseguro y confianza real en móviles requieren
la prueba física de abajo. No confundir handlers con navegador ni mocks con modelos.

Corpus fijado antes de evaluar: `config/recognition-cases.json`, ocho frases con
tildes, ñ, nombres, fechas, cifras y negaciones. Para generar fixtures temporales
con la voz **Piper real** ya instalada, no micrófono humano:

```bash
export PYTHONPATH=src
python3 scripts/prepare_recognition.py --directory .validation/stt-models
python3 scripts/prepare_recognition.py --directory .validation/stt-models --model small
# Solo evaluación local temporal, NO instalación global ni segundo runtime permanente:
git clone https://github.com/ggml-org/whisper.cpp.git .validation/whisper-source
git -C .validation/whisper-source checkout --detach a8d002cfd879315632a579e73f0148d06959de36
python3 deploy/build_recognition.py --source .validation/whisper-source --build .validation/whisper-build
python3 scripts/evaluate_recognition.py --models .validation/stt-models \
  --binary .validation/whisper-build/bin/whisper-cli --audio .validation/stt-synthetic \
  --output .validation/stt-comparison.json --model both --prepare-with-piper /srv/data/jarvis/voices
```

En otro ensayo, grabar cada frase humana en WAV16kHz mono16bit bajo el nombre
`id.wav` del corpus y usar `--audio DIRECTORIO` **sin** `--prepare-with-piper`.
El script no sobrescribe grabaciones. Publicar solo métricas/datos sintéticos;
mantener audio humano/transcripciones privadas salvo consentimiento explícito.
Palabras/NFC sin quitar ñ/tildes para comparar; WER no acepta semántica:
puntuar por separado nombres, cifras y negaciones. Registrar cada fallo/timeout.
No descartar frases difíciles ni cambiar la rúbrica después de escuchar.

## Actualizar y respaldar (operador, no ejecutado por el agente)

Primero [descubrir proyecto/WORKDIR/overlays reales, detener escritores y respaldar](clarification-progress-delivery.md#actualizar-y-restaurar-en-el-i7).
Guardar SHA e IDs de imagen previos, estado, secretos, `.env.local`, CA/origen y
configuración systemd. No copiar SQLite vivo, bootstrap, `down -v`, retirar
overlays externos o borrar modelos/voces. Usar el SHA completo publicado de C.

Después del checkout, con `dc`, `WORKDIR` y `COMPOSE_FILES` de esa guía:

```bash
python3 scripts/prepare_recognition.py --directory /srv/data/jarvis/recognition
# Usar sudo para este comando solo si la carpeta pertenece a root.
sudo chmod 755 /srv/data/jarvis/recognition
sudo chmod 644 /srv/data/jarvis/recognition/ggml-base.bin
# Conservar el overlay voice existente; recognition DEBE ser el último de imagen web.
COMPOSE_FILES+=("$WORKDIR/docker-compose.recognition.yml")
dc config --quiet
dc build jarvis-web jarvis-ingress llama-runtime
dc up -d --force-recreate jarvis-web jarvis-ingress llama-runtime
dc ps
curl -fsS http://127.0.0.1:8080/health
curl -fsS http://127.0.0.1:8080/ready
sha256sum src/jarvis/recognition/*.py src/jarvis/interfaces/conversation_page.py
dc exec -T jarvis-web sh -c 'sha256sum /app/src/jarvis/recognition/*.py /app/src/jarvis/interfaces/conversation_page.py'
dc exec -T jarvis-web cat /opt/whisper/cpu-audit.json
dc exec -T jarvis-web sha256sum /opt/whisper/whisper-cli /recognition/ggml-base.bin
```

Comparar hash del ejecutable con **su propia** auditoría de la imagen, no con el
binario Ubuntu de desarrollo. Añadir el `-f` al comando real de arranque/systemd
después de validar, conservando `RequiresMountsFor=/srv/data`, secretos y proyecto.
Nada añade salida a internet ni puertos web/runtime; solo relay expone LAN.

## HTTPS sin interrumpir la transición

Micrófono en HTTP `jarvis.home`: no disponible por seguridad del navegador,
no un error del modelo. [getUserMedia exige contexto seguro](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia).
Reutilizar **la CA y hoja existentes**, no regenerarlas ni distribuir claves.
Si no existen, usar el bloque de generación de [HTTPS local](multiuser-auth.md#https-local-optativo)
con comprobaciones de no sobrescritura; puerto443 libre antes de publicar.

```bash
sudo openssl verify -CAfile /srv/data/jarvis/pki/ca.crt /srv/data/jarvis/tls/jarvis.crt
sudo openssl x509 -in /srv/data/jarvis/tls/jarvis.crt -noout -dates -ext subjectAltName
sudo openssl x509 -in /srv/data/jarvis/pki/ca.crt -noout -fingerprint -sha256
sudo ss -ltnp 'sport = :443'
# Si443 no está libre, identificar propietario antes de continuar; no reemplazarlo.
# Añadir HTTPS solo si no estaba ya en la lista, antes de recognition:
# COMPOSE_FILES+=("$WORKDIR/docker-compose.https.yml")
```

El orden final es los overlays reales + voice + HTTPS (si faltaba) + recognition.
Conservar HTTP80, diagnóstico127.0.0.1:8080, DNS10.42.0.11, reserva y los overlays
LAN. Reutilizar `/srv/data/jarvis/tls`; `docker-compose.https.yml` publica443 en
10.42.0.127 y fija origen `https://jarvis.home`; el navegador HTTP redirige después
del cambio. No aceptar simultáneamente orígenes HTTP en las mutaciones HTTPS.
No instalar HSTS irreversible ni abrir el router. Probar confianza antes de
convertir HTTPS en acceso cotidiano y guardar el comando HTTP anterior.

Transferir **solo** `ca.crt` al cliente y verificar su huella por canal independiente.
En Windows, desde la carpeta que contiene ese certificado público:

```powershell
certutil -hashfile .\jarvis-local-ca.crt SHA256
certutil -user -addstore Root .\jarvis-local-ca.crt
curl.exe --fail https://jarvis.home/ready
```

El hash del archivo y la huella del certificado no son el mismo cálculo; comprobar
la huella con `certutil -dump` o visor antes de confiar. En Android instalar como
CA desde Seguridad/credenciales; en iOS instalar perfil de CA y activar confianza
total en Ajustes > General > Información > Ajustes de confianza de certificados.
Las rutas varían por versión; verificar la huella y que el navegador no advierta.
Nunca instalar la clave de CA/servidor en el teléfono. No usar `-k`, flags para
tratar HTTP como seguro ni servicios externos de reconocimiento.

Abrir `https://jarvis.home/conversation`, iniciar sesión nueva (cookie Secure),
conceder micrófono del sitio; probar Android/iOS real y Windows. El texto de `/`
sigue disponible. Certificado no confiado, HTTP LAN, permiso denegado y micrófono
ausente no deben iniciar grabación ni enviar un mensaje inventado.

## Medición física y restauración

Con ambos modelos, voz de herramientas y respuestas del LLM: corpus fijo, revisión
de transcripción, envío, cancelar durante STT y generación, pausar/detener voz,
cambio de conversación, logout, dos usuarios y recarga. Silencio y timeout dejan
el historial intacto. Reinicio: mismos datos/modelo/overlays/voz y HTTPS confiado.
WOL no se valida. Esta aceptación **no está ejecutada** en el i7.

Medir por separado `transcription_seconds`, intentos de generación/TTFT/total
de B, `Server-Timing: tts`, `audio_start_ms` del turno. Tiempo hasta primer audio
incluye transferencia/gesto del navegador; no es duración de síntesis. Tomar
30–60 muestras `sudo docker stats --no-stream $(dc ps -q)` y fecha por separado,
registrar concurrencia y swap; no llamar a una muestra puntual pico o p95.
Comparar base/small solo en ensayo aislado, al menos tres repeticiones frío/caliente;
no instalar ambos permanentemente. Medir efecto sobre4B por separado, sin
afirmar que STT/Piper es gratuito para CPU. Compatibilidad/precisión/latencia
en i7 y naturalidad Piper requieren sus propias pruebas.

Restaurar: detener web/runtime, guardar backup posterior con turnos nuevos,
volver al SHA e imágenes anteriores, lista de overlays y comando systemd previos.
Quitar solo recognition de aquella lista, no borrar GGUF, Piper, HDD, CA o backup.
Si se vuelve de HTTPS a HTTP, reponer el origen/overlay previo y borrar **solo**
cookies Jarvis en el cliente; Secure no se debe usar por HTTP. `/conversation`
deja de estar disponible en la base, `/` sigue. Para estado exacto restaurar el
backup consistente conservando el posterior aparte. No downgrade de auth ni
asignación de historial a otra cuenta; esta entrega no modifica el esquema.

## Resultados de esta entrega

[Evidencia completa, incluidos fallos](recognition-evidence/README.md) y
[cuatro muestras Piper/WAV reproducibles](recognition-samples/README.md).
Suite integrada Windows:371 correctas183,107s; UbuntuWSL:364 correctas y7 omitidas
176,978s. Tanda focalizada posterior29:28 correctas y **un error Win10053** al
esperar403 para Origin no permitido; traceback conservado, sin relajar controles
ni declarar aceptación global. La regresión adicional de ambos adaptadores no
invoca al LLM; no es una prueba GGUF real. Ambos Compose config y diff correctos.

Edge real escritorio1280×900/móvil390×844 correcto, micrófono sintético y
STT/TTS controlados, incluidos permiso denegado, micrófono ausente, silencio,
timeout, cancelación, revisión explícita y logout. Un origen HTTP inseguro real
con red controlada bloquea el micrófono sin llamadasSTT ni flags de inseguridad.
El certificado/dispositivo físico móvil sigue pendiente.

Whisper base real sobre ocho muestras de Piper:15,088–17,332 s y RSS máximo
muestreado378772KiB; tres coincidencias léxicas exactas, cinco no exactas con
errores visibles (algunas diferencias son cifras/unidades equivalentes, no
fallos semánticos). Small falló ocho veces con salida-9, causa no demostrada.
Se conservan los dieciséis casos y el intento inicial sin binario disponible.
No se subieron límites ni se ocultaron frases para producir una comparación
«correcta». Medición puntual parcialmente concurrente con tests, no benchmark,
p95, calidad humana aceptada ni i7. Base queda provisional, no precisión garantizada.

Sin daemon Docker: no build/up/healthy de imágenes. No despliegue remoto,
GGUF real nuevo, micrófono humano, confianza TLS en teléfono, reinicio de esta
entrega ni rendimiento del i7/4B. Todo ello permanece pendiente con los comandos
anteriores. #44 permanece intacto y no se cierran issues ni hitos.
