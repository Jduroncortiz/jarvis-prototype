# Primera lectura local de respuestas

Actualización de evidencia: el usuario confirma que Piper se escucha en el i7.
No equivale a aceptación de naturalidad ni rendimiento. La medición puntual
tts=2608.497 ms / audio_start_ms=2900 y la corrección de estados están registradas
en [la entrega de aclaraciones](geographic-clarifications.md), separadas de las
pruebas locales del agente. Las cifras y pendientes originales de esta guía
pertenecen a la entrega #39, no a una validación física de la corrección.

Rama codex/local-response-voice, PR dependiente de #38 corregido; no merge ni
cierres. Diseno previo continuity-design.md. Voz opcional e independiente del
LLM y del coordinador de herramientas. No microfono, STT, wake word ni nube.

## Eleccion y licencias

Piper1.3.0, commit fee9b9cefae4ebf9e196cfe994dea418f051506c, motor
GPL-3.0-or-later ([metadata publicada](https://pypi.org/project/piper-tts/1.3.0/),
[fuente fijada](https://github.com/OHF-Voice/piper1-gpl/tree/fee9b9cefae4ebf9e196cfe994dea418f051506c)).
Voz es_ES-davefx-medium, revision c10ece1aade47bb51c153c893d14e5bf8e5b7117;
modelo63,2 MB ONNX y configuracion con tamanos/SHA-256 exactos en config/voice.json.
Repositorio MIT; [card individual](https://huggingface.co/rhasspy/piper-voices/blob/c10ece1aade47bb51c153c893d14e5bf8e5b7117/es/es_ES/davefx/medium/MODEL_CARD)
identifica dataset CC0. Motor/voz/modelo son licencias distintas; conservar
avisos y fuentes correspondientes al redistribuir, no asumir que todo es MIT.

Candidato comparado: Kokoro-ONNX0.4.9 MIT ([proyecto](https://github.com/thewh1teagle/kokoro-onnx)),
modelo Kokoro82M v1.0 int8 y voz ef_dora, Apache-2.0
([modelo/voz upstream](https://huggingface.co/hexgrad/Kokoro-82M/tree/f3ff3571791e39611d31c381e3a41a3af07b4987)).
Conversion publicada:92,4 MB +28,2 MB paquetes de voces, release model-files-v1.0;
hashes calculados sobre esas descargas primarias y fijados en voice-comparison.json
(no atribuidos como firma/hash publicados por upstream). Comparacion solamente,
NO instalado por Dockerfile/overlay de Jarvis. Dependencias completas con hashes
en requirements.voice-comparison.txt. Espana/es, no voz clonada.

Se elige Piper provisionalmente por artefacto menor y una integracion con menos
dependencias, un proceso efimero y coste acotado. [Muestras equivalentes](voice-samples/README.md)
reales locales disponibles; naturalidad y preferencia auditiva humana NO aceptadas.

## CPU y contrato

ONNX Runtime1.20.1 CPU, commit5c1b7ccbff7e5141c1da7a9d963d660e5741c319;
wheels Linuxamd64 CPython3.12 con hashes. Sin Torch/CUDA/GPU. La
[seleccion de kernels MLAS](https://github.com/microsoft/onnxruntime/blob/5c1b7ccbff7e5141c1da7a9d963d660e5741c319/onnxruntime/core/mlas/lib/platform.cpp)
depende de CPUID/estado AVX/FMA/AVX2; no se fuerza AVX2/FMA ni -march=native.
Esto es inspeccion de fuente, NO prueba de todas las instrucciones del wheel.
Piper/espeak-ng/numpy/ORT binarios concretos deben sintetizar en el i7 AVX,
sin AVX2/FMA. Un fallo/SIGILL devuelve error controlado, no fallback.
Imagen base Python3.12Bookworm por digest34386ef0cb081344d7ec1c103ba398e6e9f64e9ab3a1509accc92a4e24a07258;
requisitos completos con hashes, solo wheels; no se declara soporte ARM.

SpeechProvider separado: texto -> Audio, deadline/check/cancel. El servicio web
autoriza cuenta y conversacion ANTES de leer una respuesta assistant guardada
complete/stop. Admin sin bypass. No acepta texto arbitrario, URL, ruta, voz o
modelo del navegador. Prueba de voz utiliza texto fijo. CSRF/Origin/sesion como
chat; revocacion/logout/delete detienen voz propia, no ajena. Preferencias v1
privadas y persistentes (auto=false, velocidad0,75..1,25); no cambian opciones
del modelo ni auth v1. Fake-test usa exactamente la misma autorizacion.

Concurrencia1, cola de espera0 (429 ocupado), deadline absoluto60s incluyendo
verificacion de modelo/config antes de CADA Popen. Un hilo intra/inter ORT,
CPU45s por hijo, salida8MiB/duracion180s, texto6000 caracteres; rechaza exceso,
no trunca silenciosamente. Directorio temporal privado; hijo eliminado/recolectado
antes de limpiar archivos. No timers/workers de fondo, shell, socket Docker o
privilegios. Hijo hereda solo entorno minimo, no secretos. Stdout/stderr externos
descartados; diagnostico codigo de salida/senal sin texto, cookies o tokens.

Overlay aumenta limite web a768MiB, /tmp tmpfs64MiB y voz bind SOLO lectura;
mantiene red local-only interna, secretos, state y overlays existentes. No otro
servicio/puerto/salida externa. Sintesis no toma slot LLM; compiten por CPU y
debe medirse con4B, no asumirse despreciable. No cache compartida ni audio en DB.

Navegador: Escuchar/Pausar/Reanudar/Detener por respuesta, audio completo, un
Blob activo. Auto lectura inicialmente off; si autoplay se bloquea exige clic,
sin sintetizar otra vez. No lectura de streaming, URLs largas/Markdown/codigo ni
metadatos de diagnostico. Conserva negacion, duda y unidades. Falla voz sin tocar
texto. Limpia audio/Blob/cancela al salir, borrar/cambiar conversacion o pagehide.
Velocidad de reproduccion personal, sin duplicar sintesis ni alterar texto.

## Evidencia local, no i7

Windows/Python3.13:226 tests OK108,370s; una corrida anterior fallo en socket
WinError10053 al rechazar Origin, caso aislado OK y suite repetida OK, sin cambiar
la asercion. No causa raiz demostrada. Linux nativo temporal WSL/Python3.12:
226 tests OK92,609s,7 omitidos por Docker cliente ausente (219 ejecutados).
8 regresiones voz focalizadas OK, incluida revocacion durante sintesis y
independencia de ambos adaptadores. Compose fake+voz+tools/search y CPU+LAN/HTTPS+voz
config --quiet OK. Docker daemon ausente: build/healthy/i7 pendientes.

Edge/Playwright voice.cjs OK1280x900 y390x844: audio sintetico controlado (NO
Piper), pausa/reanudar sin segunda consulta, stop durante sintesis, preferencias
tras reload, voz de texto y herramientas, logout, sin overflow/error JS.
idempotency.cjs OK ambas pantallas: doble submit, ACK perdido, replay, mismo
texto con UUID nuevo. No se atribuye captura anterior a causa no observada.

Sintesis REAL WSL Ubuntu24.04/Python3.12.3 sobre i9-12900H14c/20t local,
artefactos descargados explicitamente/verificados; no i7 ni Docker. Una muestra
por caso, no benchmark ni medicion bajo inferencia4B:

| Caso | Piper total s / audio s / pico hijo KiB | Kokoro sintesis s / audio s / pico proceso KiB |
| --- | --- | --- |
| weather | 3,074 /10,739 /269384 | 9,666 /10,624 /558160 |
| uncertainty | 3,683 /15,081 /239456 | 11,800 /14,955 /639468 |
| long | 12,938 /122,056 /263516 | 96,447 /119,808 /693112 |

Piper incluye verificacion/import/carga por peticion (primer chunk weather1,849s).
Kokoro reutiliza modelo, carga inicial3,447s separada; su RSS es maximo acumulado
del proceso, no comparable directamente a un hijo nuevo. Primer chunk NO es
inicio audible del navegador. No generalizar estas cifras al i7.
Consultas externas realizadas: metadatos publicos y descargas HF/GitHub/PyPI;
NO pruebas reales nuevas Open-Meteo/SearXNG, conversaciones a APIs o TTS remoto.

## Actualizacion exacta del i7 (operador)

1. Usar el bloque de adaptive-delivery.md para descubrir WORKDIR, PROJECT,
   COMPOSE_FILES, dc(), hacer backup CONSISTENTE de estado/secretos/overlays y
   previous-sha. Detener escritores antes de backup; conservar CA y origen.
   Sustituir SOLO rama de fetch/switch por codex/local-response-voice y comprobar
   SHA del nuevo PR. No bootstrap ni down -v. No reusar una lista de overlays
   inventada: el bloque lee los reales del despliegue existente.
2. Despues del backup y checkout, antes del build/up del bloque, ejecutar:

```bash
python3 scripts/prepare_voice.py --directory /srv/data/jarvis/voices
# Si requiere privilegios: sudo python3 scripts/prepare_voice.py --directory /srv/data/jarvis/voices
# Solo instalacion explicita, descargas verificadas; no sobrescribe artefacto distinto.
sudo chmod 755 /srv/data/jarvis/voices
sudo chmod 644 /srv/data/jarvis/voices/es_ES-davefx-medium.onnx*
COMPOSE_FILES+=("$WORKDIR/docker-compose.voice.yml")
dc config --quiet
dc build jarvis-web jarvis-tools
dc up -d --force-recreate jarvis-web jarvis-tools searxng
dc up -d llama-runtime
dc ps
curl -fsS http://127.0.0.1:8080/health
# Anadir ese -f al comando REAL de arranque/systemd del operador antes de reiniciar.
# Conservar RequiresMountsFor=/srv/data y todos los -f/origen/secretos anteriores.
```

No sustituir el puerto80/443 ni el relay. HTTP LAN sigue sin cifrar password/
sesion; preferir HTTPS existente con CA confiada, no -k. Abrir jarvis.home con
origen actual, login; Mi voz > Probar voz. En una respuesta completada: Escuchar,
Pausar, Reanudar y Detener. Auto off hasta evaluar; guardar velocidad personal.
Si faltan wheels/voz o incompatibilidad, el texto sigue funcionando; diagnostico
voice_child_failed/exit_code en logs sin prompts. No activar fallback.

## Muestras y aceptacion fisica

Preparar SOLO entorno temporal de comparacion, nunca instalar Kokoro en web:

```bash
python3 -m venv .validation/voice-comparison
. .validation/voice-comparison/bin/activate
python -m pip install --only-binary=:all: --require-hashes -r requirements.voice-comparison.txt
python scripts/prepare_voice.py --directory .validation/compare-voices
python scripts/prepare_voice.py --comparison --directory .validation/compare-voices
export PYTHONPATH=src
python scripts/voice_samples.py --engine piper --directory .validation/compare-voices --output .validation/voice-samples
python scripts/voice_samples.py --engine kokoro --directory .validation/compare-voices --output .validation/voice-samples
# Reproducir WAV en Windows/navegador, no requiere audio fisico en el servidor.
```

Fijar rubrica voice-samples/README.md antes de escucha; igual volumen y corpus,
registrar evaluador/fecha/voz/hashes. Tres repeticiones frio/caliente y ambas
voces. En web repetir secuencia meteorologica continuity-delivery.md, respuestas
de ambos modelos, herramientas, incertidumbre, fechas/decimales/unidades/larga.
Dos usuarios: texto, prefs y audio privados; variar conversation_id/message_id/
request_id, CSRF, logout/deshabilitacion/cancelacion. Ninguna fuga aceptable.

Medir separadamente: Server-Timing tts total (hash/carga/sintesis), primer chunk
worker en muestras, inicio audible navegador (diagnostico audio_start_ms, incluye
transferencia y eventual espera de gesto), chat completo y TTFT runtime por
evaluate.py de guia CPU. Media/mediana/p95, errores/cortes y memoria por servicio:

```bash
for n in $(seq 1 60); do
  date -u +%FT%TZ
  sudo docker stats --no-stream --format '{{.Name}} {{.MemUsage}} {{.CPUPerc}}' $(dc ps -q)
  sleep 1
done
```

Comparar4B solo vs4B+TTS activo, mismos mensajes/opciones, contador inferencias,
TTFT, tiempo total y RSS. docker stats muestras puntuales, no pico absoluto;
RSS worker es pico de ese proceso. Compatibilidad AVX sinAVX2/FMA, rendimiento,
audio real escritorio/movil y naturalidad pendientes hasta probar binarios en i7
y escuchar. Reiniciar i7: estado/prefs/origen/CA/overlays/voz readonly conservados,
healthy y pruebas de propietario repetidas; WOL no se valida con esto.

## Restaurar

Detener escritores y guardar estado posterior en directorio distinto primero.
Seguir restauracion consistente de adaptive-delivery.md con previous-sha y lista
ORIGINAL de compose-files del backup (sin overlay voz). Reponer comando real de
arranque/systemd anterior y CA/origen/secretos si cambiaron. No borrar GGUF/voz ni
backup, ni copiar SQLite vivo. Tablas aditivas no reasignan/borran historial; para
rollback completo usar backup, preservando copia posterior con turnos nuevos.
Volver al SHA de #38 corregido permite texto sin instalar motor de voz.
