# C: coordinación y respuesta basada en extractos

**Corrección posterior del evaluador: [guía física única](web-physical-validation.md).**
Sustituye los bloques operativos fragmentados de esta página. Los 444 tests de
esta entrega no ejecutaban el runner completo: `off` causaba HTTP 400 y abortaba
antes de los 20 turnos. No acreditan un corpus real completo. Usar los artefactos
corregidos y tiempos de esquema 2; los comandos de esta página son históricos.

Cadena en borrador: #54 → A (#55) → B (#56) → C.
Base física aportada por el usuario: `bb0697ea9ced6dffcce2ad53bf8f9b1ec00ff66c`.
El funcionamiento confirmado de esa base NO acredita esta revisión ni su rapidez.
Implementación C: `c69ab5095adbf1b7a964f260ad6a90bee694b0ec`, más ajuste acotado
`b5a2623` de reserva de publicación y equivalencia entre motores. Los commits
posteriores de documentación/evidencia no cambian modelo, plantilla o muestreo.

## Contrato y compromisos CPU

- Recuperación técnica sin inferencia `revise` para un motor fallido y otro
  autorizado aún no usado. Ambos fallidos => límite explícito, sin CAPTCHA bypass.
  Las alternativas vuelven al mismo validador de herramientas, permisos, cuotas,
  cancelación y plazo. No repetir URLs que B ya intentó ni consultas equivalentes
  por cambiar espacios/motor; un `both` no autoriza repetir luego cada motor.
- La evaluación semántica sigue siendo portable. Cuando hay contenido leído,
  decide pertinencia, suficiencia para la solicitud, contradicciones y vigencia.
  Un éxito HTTP, palabras coincidentes o una cita literal no certifican verdad.
- La redacción breve se integra en esa evaluación: `quote` literal verificable
  puede acompañarse de `claim`, paráfrasis acotada que debe responder al turno.
  Se valida identidad de fuente y presencia literal del extracto. No se puede
  demostrar automáticamente que una paráfrasis sea fiel: se etiqueta como síntesis
  del modelo, no verificación independiente. Sin `claim`, se entrega el extracto
  atribuido; no se inventa una redacción sustitutiva. Interpretación y conflictos
  se muestran por separado. No hay cuarto pase obligatorio del LLM.
- No aumentan contexto, inferencias, consultas, salida de evaluación (384 tokens
  máximo) o timeouts. Se reservan hasta dos segundos (10 % si queda menos) para
  validar/publicar/limpiar. La redacción usa el mismo pase y los pasajes de B
  (3600 caracteres en total); si el protocolo se trunca/falla se registra como tal,
  no como respuesta satisfactoria. Un fallo terminal devuelve esa reserva, nunca
  concede un nuevo plazo absoluto ni renueva consumos de una tarea continuada.
- Seguimiento: sólo extractos usados de la tarea propia, guardados en SQLite,
  120 s para actualidad / 300 s para referencia; reutilizar no renueva fecha/TTL.
  La continuidad necesita decisión de contexto, y el nuevo turno se evalúa de
  nuevo contra esos datos. No consultar de nuevo si bastan. Si no bastan, revisión
  acotada o limitación; cambio de tema no hereda el bundle. No compartirlo entre
  cuentas/conversaciones. La fecha consultada nunca sustituye publicación/actualización.
- Respuestas conversacionales y escritura privada mantienen la salida terminal
  sin herramientas ni fuentes obligatorias. No se cambian políticas temáticas,
  proveedor, perfiles, voces, biblioteca, autenticación o controles de red.

Las citas `[[n]]` sólo se asignan a fuentes usadas por la evaluación. Sus enlaces
numerados y fechas completas viven junto al turno/diagnóstico. El formato de
metadatos ya soportado en #54 queda fuera del TTS; no se reescriben índices ni
segmentos publicados. El texto guardado permanece íntegro incluso si falla audio.

## Resultados reproducibles

Windows, i9-12900H (14 cores / 20 threads), Python 3.13; NO i7.

1. Suite en la primera integración: 442 tests, 503,342 s, dos errores de harness
   SearXNG, una omitida. Corregidos en B sin modificar SafeSearch=0 ni producción.
2. Suite integrada tras actualizar B: **442 tests OK, 470,223 s, una omitida**.
   Validó el contenido de `c69ab50`; omisión: symlinks Windows sin privilegios.
3. Las siete regresiones puras de C, incluidos los dos ajustes finales de
   `b5a2623`, pasan (0,018 s). **Suite final de ese contenido: 444 tests OK,
   266,810 s, una omitida** (symlink Windows sin privilegios). El menor tiempo
   de una suite no mide aceleración de Jarvis ni rendimiento del i7. Sin más
   cambios funcionales posteriores; sólo documentación y artefactos sintéticos.
4. 29 focalizadas de C/SafeSearch/broker/búsqueda OK, 36,278 s antes de esos dos
   ajustes. HTTP de prueba y procesos reales con herramientas/modelo controlados.
5. Edge/Playwright 1.62.1 real, 1280×900 y móvil emulado 390×844: citas compactas,
   métricas privadas, recarga sin duplicados, cero errores JS y sin overflow.
   El harness antiguo `adaptive.cjs` falló por un selector de Ajustes obsoleto;
   se conserva intacto. Nuevo `web_efficiency.cjs` usa la interfaz/API actuales.
   Un primer intento detectó que el renderizador efectivo usa enlaces directos,
   no `section p a`; se corrigió el renderizador, no se eliminó la aserción.
6. Cola completa HTTP/JS, pause/resume, cancelación, errores TTS y aislamiento
   están cubiertos por la suite heredada de #54 y las regresiones nuevas. No
   atribuir el audio controlado a Piper ni el móvil emulado a Android físico.

```powershell
$env:PYTHONPATH='src;tests'
python -m unittest discover -s tests
python -m unittest test_web_resolution test_search_efficiency test_search_broker test_content_neutrality
python scripts/web_baseline.py
python scripts/compare_web_recovery.py --revision <SHA-confirmado>
git diff --check
# Fixture aislada, nunca estado de producción:
$env:JARVIS_TEST_ADAPTIVE='1'
python tests/browser/serve_chat_navigation.py
# Otro terminal, con el fixture nuevo para evitar contaminación entre ensayos:
cd tests/browser
node web_efficiency.cjs
```

Comparación de mecanismo, misma petición sintética y proveedor/tools controlados:

| Revisión | Inferencias | Consultas | Tokens entrada/salida simulados | Tiempo local |
|---|---:|---:|---:|---:|
| bb0697e, copia aislada | revise + evaluate (2) | 2 | 500 / 80 | 0,010377 s |
| C | evaluate (1) | 2 | 250 / 40 | 0,009905 s |

Son tokens fijados por la fixture, NO contadores de un GGUF ni mejora medida del
i7. Calidad no puntuada con mocks. Para reproducir la base sin cambiar ramas:

```powershell
git archive --format=zip --output=.validation/web-efficiency-base.zip bb0697ea9ced6dffcce2ad53bf8f9b1ec00ff66c
Expand-Archive .validation/web-efficiency-base.zip .validation/web-efficiency-base
python scripts/compare_web_recovery.py --source .validation/web-efficiency-base/src --revision bb0697ea9ced6dffcce2ad53bf8f9b1ec00ff66c
```

No extraer sobre una copia ya modificada. `--revision` etiqueta el código elegido;
no certifica por sí solo una ruta arbitraria. La comparación registrada usó el
archive del SHA base confirmado, no otro checkout ni otro modelo silencioso.

### Fallo HTTP Windows separado

Una tanda focalizada previa (27 tests, 21,441 s) tuvo un WinError 10053 en
`AdaptiveApiTest.test_legacy_chat_authenticated_persists_owned_trace`, al esperar
HTTP 401 para `/api/chat` sin sesión. Resumen fiel del traceback, sin datos privados:

```text
test_adaptive_sessions.py:115 -> self.call('/api/chat', ...)[0]
test_multiuser.py:54 -> conn.getresponse()
http.client.getresponse -> response.begin -> _read_status
socket.readinto -> recv_into
ConnectionAbortedError: [WinError 10053] An established connection was aborted
by the software in your host machine
Expected: HTTP 401, no provider/tool execution for an unauthenticated request.
```

No se modificó esa prueba ni Origin/CSRF/autenticación para lograr verde.
La suite completa posterior pasó; eso no demuestra la causa ni resuelve la
intermitencia TCP Windows documentada anteriormente. Salidas completas locales:
`.validation/web-efficiency-suite.txt`, `...-final.txt` y `...-published.txt`;
no publicar logs privados.

## Piper y artefactos

[Capturas y muestra](web-efficiency-evidence/README.md), sólo contenido sintético.
Piper real local en venv Windows Python 3.12, voz existente verificada, sin
descargas: muestra de 3,3553 s, síntesis 6,406 s, primer chunk 5,219 s, carga
4,187 s, verificación 0,140 s, pico del worker 168876 KiB. Medición puntual con
otra suite local activa, no benchmark aislado, p95, latencia acústica o i7.
El navegador de las capturas NO reprodujo ese Piper: ambas validaciones son distintas.
Preparación verificada: `año` conserva U+00F1, NFC, negaciones; se excluyen citas
y diagnóstico. La consola inicial mostró mojibake de su codificación de salida;
la comprobación UTF-8/JSON escapado confirmó el texto real, no `ano`.
Sin aceptación humana de naturalidad o rendimiento.

## Despliegue y aceptación física pendientes

[Guía integrada](web-efficiency.md#actualización-integrada-ac): 12 overlays reales,
`sudo docker`, **`--env-file .env.local`**, mismos perfiles, rutas, secretos y CA.
Conservar los respaldos y comparación de config efectiva de la guía original.
Antes del checkout, una vez coordinada ausencia de operaciones, añadir:

```bash
"${DC[@]}" stop jarvis-tools searxng
git fetch origin codex/web-resolution-efficiency
read -r -p 'SHA completo aprobado del PR C: ' EXPECTED_SHA
test "$(git rev-parse origin/codex/web-resolution-efficiency)" = "$EXPECTED_SHA"
umask 022
git switch --detach "$EXPECTED_SHA"
"${DC[@]}" config --quiet
# Seguir comparación JSON/env/perfil/rutas, build/up, health y rollback de la guía.
```

No desplegar flags JARVIS_TEST. Un fallo del build no justifica inicializar estado,
restaurar una SQLite vieja automáticamente ni cambiar modelo. La restauración
recrea web/tools con imágenes respaldadas y SearXNG con el mismo digest/scripts
del SHA anterior. No `down -v`, nueva CA, bootstrap de cuentas o pérdida de datos.

Compose config validado para fake-test y conjunto de repositorio con tools,
search, voz, reconocimiento, biblioteca y LAN/HTTPS. Identidad de almacén
sintética sólo para interpolación en QA. El duodécimo overlay privado no está
en este equipo. Docker daemon no disponible: no build, healthcheck ni conexión
real web→tools→SearXNG acreditados aquí.

Los GGUF están en disco, pero sólo hay binario llama-server ELF y WSL de Docker,
sin distribución Linux de usuario/runtime Windows verificado disponible. **No se
ejecutó el corpus completo con ambos GGUF ni se acredita calidad de sus `claim`.**
Tampoco se acredita CPU compatible de la imagen SearXNG sólo por linux/amd64.

Operador: obtener referencia de #54 ANTES de actualizar y repetir exactamente
`evaluation/web-corpus.json` (20 turnos/rúbrica congelados) tras actualizar, ambos
perfiles confirmados por administrador, modo auto y manual 192, condiciones y
cachés fría/caliente identificadas. Runner HTTPS, sin contraseña en argumentos:

```bash
python3 scripts/evaluate_web_http.py --ca "$CA" --deployed-sha "$EXPECTED_SHA" --profile '<identidad confirmada en Ajustes>' --length-mode auto --output "$HOME/jarvis-C-auto.json"
# Repetir --length-mode manual y el otro perfil, sin activaciones automáticas.
sudo docker stats --no-stream
```

Registrar también fallos, truncamientos/timeouts, tokens reales, número de
llamadas/consultas, fases solapadas y memoria. Puntuar cumplimiento, respaldo y
continuidad; no aceptar sólo por JSON válido o `stop`. Actualidad fuera de
Wikipedia, documentación EN con respuesta ES, información al final, fecha ausente,
conflicto, seguimiento sin recarga y tras SQLite, dos cuentas y audio sin leer
código/URLs/citas ni omitir/repetir. Confirmar que las consultas privadas no salen.
Una tarifa/inventario dinámico sigue sin verificarse mediante una página genérica.
Páginas con login/JS y motores bloqueados siguen limitados. Si no bastan datos,
se reconoce el límite; no se prometen respuestas universales o rendimiento.
