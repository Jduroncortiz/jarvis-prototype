# Búsqueda y coordinación: entregas A, B y C

Base confirmada: #54 `bb0697ea9ced6dffcce2ad53bf8f9b1ec00ff66c`.
El usuario confirma funcionamiento físico con lentitud elevada; no aporta
un benchmark. No se ejecuta despliegue remoto ni se modifican PR anteriores.

## A: referencia e instrumentación

Se reutilizan `inference_usage`, `generation.attempts`, traza de herramientas,
`voice_cycle`, `speech_queue` y Server-Timing de Piper. `metrics` resume cada
turno en su `web_runs` privado (mismos permisos que el historial), no en logs.
Duraciones con monotonic/performance.now; relojes servidor/navegador distintos.
TTFT visible no es TTFT del runtime. Tiempo de planificación incluye protocolo;
tiempo total incluye todo. No sumar fases paralelas ni tiempo de audio a ese total.
Ausencia de medición se representa como null, nunca cero inventado.
VAD/STT/primera síntesis/audio siguen en diagnóstico de voz del navegador;
no son medidas acústicas ni se pueden derivar de tiempos del servidor.

Corpus congelado: `evaluation/web-corpus.json`, 20 turnos ES/EN, rúbrica previa.
Comparar mismas preguntas, perfiles, muestreo, permisos, fecha y caché fría/caliente
por separado. Puntuar cumplimiento, respaldo y continuidad; guardar también
fallos, llamadas, tokens, truncamientos y latencias. No publicar contenido privado.

Referencia controlada ejecutada ANTES de cambios funcionales:
`python scripts/web_baseline.py`, SHA bb0697e, 2 lecturas intentadas, 0 leídas,
pasaje útil ausente; 0,063932 s. Dos primeros candidatos fallan con HTTP 503.
Es una fixture, NO SearXNG real, GGUF, Piper, navegador o i7.

### Referencia física antes de actualizar

No tengo acceso al i7. Operador: con cuenta exclusiva de evaluación, abrir
HTTPS existente (CA confiada, no desactivar TLS), ejecutar el corpus por orden
en conversaciones separadas según sus IDs y modos. Ambos perfiles, mismo
muestreo y longitud (auto y manual 192). Guardar diagnóstico privado por turno
y de voz; comparar con la misma secuencia después de actualizar. No usar el
historial personal como corpus. Registrar fecha, SHA real, parámetros y perfil.
En otra sesión del i7, durante cada prueba:

```bash
git rev-parse HEAD
sudo docker stats --no-stream
```

Comando desde un PC con Python y el certificado público de CA existente;
solicita contraseña sin argumentos, mantiene cookies sólo en memoria y no
activa modelos ni toca defaults. Crea conversaciones sintéticas en la cuenta
dedicada y configura sólo sus opciones; las conserva para auditar y eliminar
manualmente. Usar la copia del script de A también contra la base:

```bash
python3 scripts/evaluate_web_http.py --ca "$CA" --deployed-sha bb0697ea9ced6dffcce2ad53bf8f9b1ec00ff66c --profile '<perfil confirmado en Ajustes>' --length-mode auto --output "$HOME/jarvis-baseline-auto.json"
# Repetir con --length-mode manual, otro archivo y cada perfil confirmado.
```

El SHA/perfil son declaraciones del operador, no detección automática. Comparar
con /health y el checkout real. HTTP capturado no es validación de calidad.

Una muestra puntual no es p95 ni benchmark; para memoria pico tomar muestras
periódicas identificadas por tiempo y servicio. Anotar interferencia de STT/TTS.
Guía de actualización/restauración de 12 overlays, `sudo`, `.env.local`,
HTTPS/CA y copias de seguridad: `docs/mobile-recovery-voice.md`.
Recuperar archivos de etiquetas NO recupera las variables de Compose.
No recrear perfiles/rutas a partir de defaults, no `down -v`, no regenerar CA.

## Aceptación separada

Entrega A: 36 pruebas (`test_web_metrics`, `test_adaptive_sessions`,
`test_multiuser`, `test_general_search`) OK, 50,876 s en Windows/Python 3.13.
Una ejecución inicial dentro del sandbox falló por permisos de SQLite y red;
la ampliación posterior detectó y corrigió el cierre de métricas tras revocar
una cuenta. No se relajaron permisos/origen/CSRF. `git diff --check` OK.
`docker info` no alcanza daemon; build/arranque/integración Docker pendientes.

Fixtures demuestran mecanismos; consultas externas validan sólo esos casos;
GGUF reales necesitan rúbrica humana; rendimiento/compatibilidad i7 requieren
pruebas físicas. No se declara aceptación de calidad o latencia con mocks.
