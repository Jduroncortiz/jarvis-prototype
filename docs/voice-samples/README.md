# Muestras espanolas locales

Generadas el 14-10-2026, CPU en WSL Ubuntu24.04/Python3.12.3 sobre i9-12900H
local (14 cores/20 hilos), no el i7. Piper1.3.0/davefx y Kokoro-ONNX0.4.9/int8
ef_dora, ORT1.20.1 con un hilo. Texto fijo scripts/voice_samples.py: weather
incluye fecha, decimal, temperaturas, probabilidad y negacion; uncertainty
conserva duda y diferencia prevision/observacion. Audio PCM mono, Piper22050Hz,
Kokoro24000Hz. No grabaciones personales ni sintesis remota.

| Archivo | SHA-256 |
| --- | --- |
| [Piper weather](piper-weather.wav) | 71f7eaf61b82de5e236a1a30544f19b89e5b23048834c47bcb066988daba3c54 |
| [Kokoro weather](kokoro-weather.wav) | 734e623f179324c472a25a9272cb067d4b18b6f5c8ba0339236e5afd0dec0f38 |
| [Piper incertidumbre](piper-uncertainty.wav) | 6f4588d490ffe8e0d533be2c115ef07204e823afe148710176fc9f205404a43f |
| [Kokoro incertidumbre](kokoro-uncertainty.wav) | ee33fb727a5a3160d983375fe2f5b878d3edd7b25cee00b8922c9ed6e0853bc7 |

No se afirma evaluacion auditiva humana ni naturalidad aceptada. La herramienta
del agente permite producir/publicar audio, no una evaluacion perceptiva fiable.
Escuchar ambas muestras a igual volumen, sin revelar motor inicialmente, y
puntuar 0..2 inteligibilidad, prosodia, fechas/numeros/unidades, negacion/duda y
fatiga. No aceptar perdida de negacion/unidades, texto omitido ni fragmentos
duplicados. Preferencia humana y rendimiento en i7 pendientes; seleccion Piper
provisional por integracion/recursos, no porque se declare una voz mas natural.

Artefactos y dependencias fijados: config/voice*.json y requirements.voice*.txt.
Licencias: Piper motor GPL-3.0-or-later; repositorio voz/modelo MIT y dataset
davefx CC0 segun MODEL_CARD. Kokoro-ONNX MIT, pesos y voz ef_dora Apache-2.0.
No se confunde licencia del motor con la voz. Fuentes primarias en voice-delivery.
Los WAV son salidas sinteticas de esas voces; no contienen codigo del motor.

Para reproducir el procedimiento (no necesariamente bytes identicos, ruido de
sintesis), usar los comandos de voice-delivery.md. Las muestras largas se
generan tambien alli; copias locales .validation/voice-samples/*-long.wav.
No se incluyen modelos/entornos virtuales en Git ni se instalan dos motores
permanentemente. Conservar hashes de las nuevas salidas al evaluar.
