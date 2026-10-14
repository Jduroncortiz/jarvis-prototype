# Muestras de español y ñ

Piper real `es_ES-davefx-medium`, artefactos/ruedas fijados por config/voice-lock.json
y requirements.voice.txt. Máquina del agente: i9-12900H, WSL Ubuntu 24.04,
Python 3.12.3, CPU, un hilo de síntesis. No i7 ni Docker. Modelo 4B cargado
pero sin generación durante estas muestras; no prueba de interferencia.
Las cifras son una muestra por texto, no p95 ni aceptación de rendimiento.

| WAV | Texto exacto NFC | Síntesis total s | Audio s | Pico hijo KiB |
| --- | --- | --- | --- | --- |
| [manana.wav](piper-manana.wav) | Mañana hará frío | 2,9917 | 1,2190 | 155840 |
| [ano.wav](piper-ano.wav) | El año próximo | 2,3364 | 1,1146 | 153624 |
| [minima.wav](piper-minima.wav) | mínima de siete grados | 2,4841 | 1,4745 | 159688 |
| [negation.wav](piper-negation.wav) | No se ha confirmado lluvia | 2,7440 | 1,4745 | 160640 |

SHA-256 WAV:

```text
8a8f80b9d40cf67ce46e4290bebb4e552a2d5b62fc6187a627047b56d10def13  piper-manana.wav
f75e5e2caf7236a2f7f8b33c792df1b00bc95066e0e27d5b5e638e2468f66929  piper-ano.wav
54e31d4bd71bd94c6dca00cbdc2d474c14ce6a94c736064f78f4416dc7794274  piper-minima.wav
1df916ba767cd5dd46ab46b03c8169d1232da8c22154f0c80d5a9ce757e71033  piper-negation.wav
```

Reproducir los WAV desde el navegador/PC del usuario. Escucha y naturalidad
pendientes; no inferirlas de WAV no vacío. Antes de evaluar: registrar evaluador,
fecha/hardware/hash/volumen, verificar ñ/tildes, cifras, negaciones y unidades,
puntuar inteligibilidad/naturalidad 0..2. Cualquier pérdida de ñ o negación falla.
Aplicar también la rúbrica de ../README.md. El usuario aportó escucha correcta
en el i7 para la voz anterior; no es aceptación de estas cuatro muestras.

Para generar con el Piper ya instalado, sin descarga ni segundo motor:

```bash
export PYTHONPATH=src
# En una venv temporal con requirements.voice.txt fijado y verificado:
python scripts/voice_samples.py --engine piper --directory /srv/data/jarvis/voices --output .validation/voice-spanish
```

Registrar por separado Server-Timing TTS, primer chunk del worker y comienzo
audible en navegador. No llamar TTFT del LLM a ninguna de esas medidas.
