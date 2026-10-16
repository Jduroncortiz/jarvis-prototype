# Evidencia de C, exclusivamente sintética/local

- `cpu-audit.json`: compilación real Ubuntu24.04 WSL, GCC13.3,35 unidades;
  flags conservadores verificados y desensamblado sin instrucciones prohibidas.
  Hash de este ejecutable, no del futuro build Debian ni aceptación del i7.
- `initial-unavailable.json`: primer intento no llegó a inferir: el ejecutable
  situado en `/tmp` ya no estaba disponible. No es un fallo de precisión.
- `comparison-real.json`: ocho WAV iguales, Piper real → Whisper base/small
  reales, ejecutable persistente. Base ocho respuestas, tres coincidencias
  léxicas exactas; errores de Lovaina, «hará frío» y fecha quedan visibles.
  Small ocho fallos, salida del hijo -9 observada en consola. No se deduce
  automáticamente OOM, SIGILL o CPU a partir de SIGKILL; no hay precisión medida
  para small. El evaluador sale con código1 por esos errores.
- `windows-origin-traceback.txt`: fallo posterior de una tanda focalizada de
 29 pruebas: 28 correctas y un error de transporte esperando403. Los controles
 no se relajan ni se declara aceptación por una repetición aislada.

Corpus y rúbrica fijados antes de sintetizar en config/recognition-cases.json.
Audio de Piper sintético, no humano. Inferencia Whisper CPU local i9-12900H,
24GiB asignados a WSL; no i7 ni imagen Docker. Los primeros casos coexistieron
con suite unitaria: medidas puntuales, no benchmark limpio, comparativa de
rendimiento aceptada ni p95. Una ejecución fría por caso incluye hash/carga.

Base:15,088–17,332 s, RSS máximo muestreado378772KiB (~369,9MiB).
WER literal17/69; conversiones correctas de palabras a cifras/unidades también
cuentan como diferencia léxica. Esa métrica no determina corrección semántica.
No se reparan transcripciones; deben revisarse antes de enviar.

Suite integrada previa Windows:371 correctas183,107s. UbuntuWSL:371 ejecutadas,
364 correctas y7 omitidas176,978s (CLI Compose ausente). Después se añadió una
regresión que prueba independencia de ambos adaptadores LLM; la tanda focalizada
posterior es la que conserva el aborto Windows indicado. No se afirma372 en verde.
Edge real1280×900/390×844: captura sintética AudioWorklet, STT/TTS controlados,
revisión explícita, permiso/dispositivo simulados, silencio/timeout controlados,
cancelación y logout. Origen HTTP inseguro real con respuestas de red controladas:
micrófono bloqueado, cero llamadasSTT, sin flags que desactiven seguridad.

Ambos Compose config y diff correctos. Sin daemon Docker, build/up/healthcheck
de imágenes pendientes. Sin GGUF real nuevo, micrófono humano, confianza del
certificado en teléfono ni ejecución física de esta revisión en el i7.
