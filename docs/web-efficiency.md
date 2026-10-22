# Búsqueda y coordinación: entregas A, B y C

**Instrucciones operativas sustituidas por la [guía física única](web-physical-validation.md).**
Los comandos de esta página son históricos; no combinarlos con otras guías.
El corpus original de A usaba `off` y no podía completar la tanda: usar el runner
y corpus corregidos de #57, extraídos sin cambiar #54 como indica la guía única.

[Entrega C: implementación, resultados, incidencias y aceptación pendiente](web-resolution-delivery.md).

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

## B: búsqueda y lectura

Opciones `search_language` y `time_range` validadas en catálogo/esquema,
servicio, adaptador, broker e hijo. El plan portable puede elegir idioma de
fuente/tema/ubicación (en/es/nl/fr/de y variantes regionales permitidas), no
se copia el idioma de respuesta. Sin propuesta se usa señal léxica de consulta;
incertidumbre/multilingüe => `all`, no se inventa el idioma de una ciudad.
Esto es una heurística de parámetros, no clasificación universal de intención.
No se modifica SafeSearch=0. Rangos any/day/month/year son filtros orientativos.

Comprobado contra el commit fijado de SearXNG
`22c64b8d394b680c7ea96be25f36dad14126420a`:
[parse_lang y time_range](https://github.com/searxng/searxng/blob/22c64b8d394b680c7ea96be25f36dad14126420a/searx/webadapter.py),
[JSON y Server-Timing por motor](https://github.com/searxng/searxng/blob/22c64b8d394b680c7ea96be25f36dad14126420a/searx/webapp.py).
El hijo conserva sólo tiempos numéricos permitidos. Un motor puede no aplicar
idioma/rango; no garantiza cobertura ni vigencia. No se cambian imagen/digest,
endpoint interno, TLS, DNS pinning o aislamiento de web/runtime.

Selección de cinco candidatos por pertinencia y diversidad de host; ni .gov
ni posición prueban fuente primaria. Se retiene procedencia de motores cuando
upstream la aporta. Hasta dos lecturas concurrentes y dos páginas distintas
retenidas; candidatos posteriores si error/duplicado. Seis peticiones HTTP
compartidas, incluidos redirects, cuatro segundos por descarga y mismo plazo
absoluto; extracción killable de dos segundos. Se unen workers antes de liberar
la operación; cancelación cierra sockets y reap de extractores. No hay pool
residente. Un semáforo global del servicio y cuotas por propietario siguen igual.

Extracción selecciona pasajes desde TODO el contenido principal dentro de
512 KiB de entrada, antes de recortar a 4800 caracteres; offsets NFC y longitud
original explicitan omisiones. Evaluación reparte 3600 caracteres entre hasta
cuatro fuentes, priorizando la pregunta en vez del prefijo fijo de 900.
No equivale a leer un sitio completo ni a verificar semántica. Scripts, menús,
subrecursos y HTML no se ejecutan. Caché privada de páginas por URL+pregunta y
búsqueda por consulta+idioma+motor+rango+SafeSearch+categoría (120/300 segundos).
Estado técnico de motores compartido sólo como nombres/fin de cooldown de 60 s:
CAPTCHA/bloqueo/timeout no se eluden; ambos caídos => fallo explícito sin consultas
equivalentes. No compartir consultas, páginas, selección o historial entre cuentas.

Publicación/actualización/consulta son campos distintos. Documentación general
no caduca sólo por edad; actualidad explícita hoy/semana/reciente sin precisión
aplica ventanas de 1/7/30 días y exige fecha de la fuente, nunca fetched_at.
Son puertas conservadoras de edad, no prueba de actualidad ni verdad; fecha
ausente no permite afirmar noticia actual. Interpretación temporal ambigua y
datos dinámicos siguen requiriendo aclaración/fuente capaz, no cifras inventadas.

Lecturas externas reales en Windows, 22-10-2026, no GGUF/Docker/i7:
Python.org/doc rechazó compresión (control intacto); Open-Meteo/en/terms produjo
una página y 3615 caracteres seleccionados, descarga 0,5134 s, extracción
0,8271 s, pared 1,3429 s. Son muestras puntuales, no benchmark ni p95.
Referencia controlada B (árbol sobre A): cinco candidatos, una página útil,
duplicados rechazados, 0,124824 s frente a cero páginas en la base. Hace más
trabajo útil: no se declara aceleración a partir de esa fixture.

Validación B: 41 pruebas focalizadas OK, 22,586 s (incluye broker + proceso hijo
real con aplicación SearXNG controlada, dos sockets HTTP lentos reales y cleanup).
No es ejecución del motor upstream. Se corrigió el harness inicial que importaba
la aplicación de producción en vez de la fixture. Configuración Compose integrada
OK con identidad de almacén **sintética sólo para interpolación**; sin daemon.
Una primera config falló correctamente por faltar JARVIS_MODEL_STORE_ID; no se
rellenan defaults en el despliegue real. No hay distribución Linux de usuario en
WSL (sólo docker-desktop/data), ni binario llama-server Windows disponible;
los GGUF locales y binario ELF no bastan para ejecutar ambos modelos aquí.

## Actualización integrada A–C

Seguimiento de B: la primera suite integrada (incluyendo C) ejecutó 442 pruebas,
503,342 s, con dos errores de harness: import por ruta de `searxng_job.py` sin
el directorio deploy en sys.path y fixture antigua del broker con SafeSearch=1
y sin time_range. Se actualizaron esos dos harness al protocolo actual, sin
alterar producción, SafeSearch=0, validación o limpieza de hijos. Sus 23 pruebas
(`test_content_neutrality`, `test_search_broker`, `test_search_efficiency`) pasan,
22,928 s. Este resultado focalizado no sustituye una nueva suite integrada.

Sólo para el operador, sin ejecución remota del agente. Usar la guía completa
de `docs/mobile-recovery-voice.md`, incluidos descubrimiento de los **12** archivos,
proyecto/working_dir, `sudo`, `--env-file .env.local`, copia coordinada de SQLite/
biblioteca, CA existente y comparación de entorno/perfil/rutas efectivos.
NO recuperar sólo archivos de etiquetas olvidando dotenv. Cambios concretos a
esa secuencia (no sustituirla por una lista nueva de overlays):

Antes del checkout, además del respaldo de web de esa guía:

```bash
TOOLS=$(sudo docker ps -q --filter "label=com.docker.compose.project=$PROJECT" --filter label=com.docker.compose.service=jarvis-tools)
test -n "$TOOLS"
TOOLS_IMAGE=$(sudo docker inspect "$TOOLS" --format '{{.Image}}')
sudo docker tag "$TOOLS_IMAGE" "jarvis-rollback:tools-$STAMP"
python3 - "$BACKUP/previous-image.json" "$STAMP" <<'PY'
import json,sys
p=sys.argv[1];d=json.load(open(p));d['services']['jarvis-tools']={'image':'jarvis-rollback:tools-'+sys.argv[2],'pull_policy':'never'}
with open(p,'w') as f:json.dump(d,f)
PY
chmod 600 "$BACKUP/previous-image.json"
```

Sustituir fetch/switch de aquella guía por la rama de la entrega escogida;
en integración final será `codex/web-resolution-efficiency`. Verificar SHA
publicado, árbol limpio y `config` idéntico ANTES de construir, como en la guía.
Sustituir únicamente build/up por:

```bash
"${DC[@]}" build jarvis-web jarvis-tools
"${DC[@]}" up -d --no-build --no-deps jarvis-tools
# Mismo digest: recrear para releer scripts/config bind-mounted; no una instancia pública.
"${DC[@]}" up -d --no-build --no-deps --force-recreate searxng
"${DC[@]}" up -d --no-build --no-deps jarvis-web
"${DC[@]}" ps
curl --fail --cacert "$CA" https://jarvis.home/ready
curl --fail --cacert "$CA" https://jarvis.home/health
sudo docker stats --no-stream
```

Restauración: seguir la guía original, mismo SHA previo, dotenv respaldado,
lista y orden de archivos intactos. Después del checkout anterior:

```bash
"${ROLLBACK[@]}" -f "$BACKUP/previous-image.json" up -d --no-build --no-deps jarvis-tools
"${ROLLBACK[@]}" up -d --no-build --no-deps --force-recreate searxng
"${ROLLBACK[@]}" -f "$BACKUP/previous-image.json" up -d --no-build --no-deps jarvis-web
curl --fail --cacert "$CA" https://jarvis.home/ready
```

No migración destructiva, no perfiles/secretos/CA nuevos, no descargas de modelo,
no `down -v`. Conservar datos posteriores al rollback de código. Si se interrumpe
el respaldo con web detenida, restaurar su imagen antes de continuar pruebas.
