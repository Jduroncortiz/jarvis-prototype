# Voz: origen del fallo y CPU por hijo

Dependiente de #61, `7a705752264b9681ade8bdbedd5c9e20342ecf19`, sobre #60
`ae8d31456c6b7ce033151bb62ff290cbb8aadbc7`. No cambia modelos, prompts,
muestreo, presupuestos LLM, límites de Whisper, cuentas, historial o overlays.
Sin despliegue remoto, merge ni cierres. Los MHT permanecen privados.

## Diagnóstico separado

STT correcto no se reclasifica como recognition_failed por fallar después una
búsqueda. El ciclo conserva métricas STT también en fallos posteriores, y publica
origen/fase/código: recognition, search, coordinator o lifecycle (background).
Un timeout del coordinador no prueba que falle un motor; una pausa de navegador
no prueba un timeout. Sin terminal conocido se informa resolución incompleta,
sin atribuir una negativa temática al modelo. El texto guardado no se sustituye.

Volver de segundo plano recupera la identidad del turno por GET: no reenvía la
transcripción, no reanuda el micrófono ni repite audio. Se mantienen controles de
propietario, sesión/CSRF, cancelación y cola acotada. Las pruebas headless no
demuestran suspensión real del proceso por Android/iOS.

## Whisper: medición, no diagnóstico por señal

El límite existente es 60 segundos de CPU POSIX, con dos hilos; no se modifica.
Se mide pared monotónica desde el retorno de Popen hasta salida detectada y CPU usuario/sistema
del PID, no RUSAGE_CHILDREN agregado. En Linux waitid/WNOWAIT permite muestrear
el hijo terminado antes de Popen.wait; el padre sigue siendo el único reaper.
child_cpu_final indica muestra final válida; CPU no disponible es null, no cero.
cpu_limit_seconds es el límite configurado, no una lectura del límite efectivo
del kernel; no se deduce su aplicación sólo de ese campo.
VmHWM se muestrea por PID. No hay worker/timer nuevo, socket Docker ni privilegios.
El proceso aplica los mismos límites y exec del binario que antes.

Éxito y error HTTP autenticados devuelven métricas al propietario. No se guardan
audio, transcripción, cookies o prompts en estos registros. El probe opt-in no
guarda texto reconocido; hash del WAV y contadores cgroup sólo como contexto.
OOM de un cgroup es compartido: sus cambios no atribuyen la causa al hijo.
Una salida -9 anterior con OOM cero sigue sin diagnóstico confirmado. CPU cerca
del límite con pared menor sería compatible con la hipótesis de dos hilos, no
una demostración por sí sola. Medir en el i7, mismo binario/WAV y carga conocida.

## Resultados locales y límites

- Windows: 19 focalizadas, 18 correctas y una omitida (CPU Linux), 10,239 s.
  Incluyen API autenticada/propietario, rechazo CSRF, cancelación, limpieza,
  origen del fallo y config Compose HTTP/HTTPS. No son motores/GGUF reales.
- Linux Docker local: 4 pruebas de medición y API correctas, 2,437 s. CPU final,
  pared, salida normal y SIGKILL controlado, sin atribución agregada a otros hijos.
- Edge real 1280×900 y390×632, ES/EN: STT/LLM/herramientas/TTS controlados.
  STT correcto → búsqueda fallida o timeout; estados/métricas/texto guardado,
  recarga, segundo plano, un único POST y rechazo de otra cuenta. Primer ensayo
  falló por fixture sin resolución habilitada; segundo por asumir una cola
  existente tras recarga. Se conserva la prueba estricta: cola inexistente o
  todos sus contadores en cero; no se incrementaron esperas para aprobar.
- Probe **Whisper real** local: i9-12900H, Docker/WSL2 glibc2.39, 4CPU/3GiB,
  CLI del commit fijado y modelos por SHA verificados. WAV público sintético
  «Mañana hará frío», 1,219 s, no micrófono humano ni aceptación de precisión.
  Base: CPU29,53 s (29,34 usuario/0,19 sistema), pared15,4163 s, total16,1656 s,
  salida0, RSS muestreado378316KiB. Small: CPU59,96 s (59,4/0,56), pared31,5941 s,
  total33,9151 s, salida-9, RSS777092KiB. Ambas muestras CPU finales; OOM y
  oom_kill del cgroup antes/después cero. El probe sale1 por small, no se oculta
  como éxito. Es evidencia compatible con el límite de CPU en **este** ensayo;
  el incidente anterior y el i7 siguen sin causa confirmada.

Los tiempos totales incluyen verificación del artefacto; pared/CPU del hijo no.
No son percentiles, benchmark ni medición de efecto sobre el 4B. Se ejecutó
el reconocimiento sin un GGUF simultáneo; repetir coexistencia controlada en
el i7. Piper real, micrófono humano, suspensión real del móvil y rendimiento
físico de esta revisión quedan pendientes. La prueba de GGUF real y sus fallos
está separada en [búsqueda/coordinación](search-task-recovery.md).

Una suite integrada previa, antes del último contraste privado y de los saludos
con vocativo: 498 pruebas, 493 correctas, 3 abortos Windows y 2 omitidas,
470,803 s. [Tracebacks y resultados esperados](diagnostic-evidence/windows-http-oct25.txt)
conservados: dos rechazos403 Origin y un rechazo503 de migración. Los mismos
tres casos pasan en Linux Docker, 4,391 s; **no** diagnostica ni resuelve Windows.
No se relaja Origin/CSRF ni se repite hasta borrar un error. La suite final
sobre el núcleo congelado: **499 pruebas, 497 correctas, 2 omitidas, 443,995 s**,
sin abortos Windows en esa pasada. Omisiones: symlink sin privilegios Windows
y CPU Linux (ésta sí se ejecutó en Docker). El último ajuste de puntuación de
saludos posterior a iniciar la suite se comprobó además con 7 pruebas
focalizadas correctas, 10,499 s. No se atribuye a una repetición aislada la
resolución de los abortos Windows previos. Origin/CSRF no se modificaron.

## Reproducir y validar físicamente

```bash
PYTHONPATH=src:tests python3 -m unittest test_recognition_usage test_recognition test_voice_cycle -v
node tests/browser/voice_origins.cjs
```

Para navegador real, fixture local y datos públicos sintéticos:

```bash
PYTHONPATH=src:tests JARVIS_TEST_VOICE=1 JARVIS_TEST_RECOGNITION=1 JARVIS_TEST_CONTINUOUS=1 JARVIS_TEST_INLINE=1 JARVIS_TEST_SEARCH_ORIGINS=1 JARVIS_VAD_DIR="$PWD/.validation/vad-assets" python3 tests/browser/serve_chat_navigation.py
# Otra terminal, mismo repositorio:
node tests/browser/voice_origins_browser.cjs
```

Actualización/restauración: [guía única](web-physical-validation.md), rama
codex/voice-failure-child-metrics. Entrar en tmux antes de las tandas por SSH;
conservar sesión autenticada por tanda, `sudo`, `--env-file .env.local`, los
12 overlays reales en su orden, HTTPS/CA, estado y modelos. Build web/tools y
recrear SearXNG; no reconstruir/activar runtime o descargar modelos. Rollback
de código/imágenes no sobrescribe mensajes nuevos con una base antigua.

Después, sin generación/transcripción concurrente y con WAV público conocido,
medir la misma muestra mediante el binario instalado. En la shell de la guía,
DC conserva exactamente overlays/entorno; el comando no modifica servicios:

```bash
"${DC[@]}" exec -T jarvis-web python -c 'import os; from pathlib import Path; print("recognition_configured", bool(os.getenv("JARVIS_RECOGNITION_DIR"))); print("binary_exists", Path("/opt/whisper/whisper-cli").is_file())'
# Preparar un WAV mono PCM16/16000 Hz, 0,1–30 s, mediante revisión del operador.
read -r -p 'WAV sintético público local: ' WAV
test -r "$WAV"
WEB=$("${DC[@]}" ps -q jarvis-web)
PROBE_DIR=$("${DC[@]}" exec -T jarvis-web python -c 'import tempfile; print(tempfile.mkdtemp(prefix="jarvis-stt-probe-"))')
"${DC[@]}" exec -T jarvis-web python -c 'import pathlib,sys;raw=sys.stdin.buffer.read(960129);assert len(raw)<=960128;pathlib.Path(sys.argv[1],"input.wav").write_bytes(raw)' "$PROBE_DIR" < "$WAV"
test "$(git rev-parse HEAD)" = "$TARGET"
"${DC[@]}" exec -T jarvis-web python -c 'import pathlib,sys;raw=sys.stdin.buffer.read(32769);assert len(raw)<=32768;pathlib.Path(sys.argv[1],"probe.py").write_bytes(raw)' "$PROBE_DIR" < scripts/probe_recognition_child.py
PROBE_CODE=0
"${DC[@]}" exec -T jarvis-web python -c 'import os,runpy,sys;p=sys.argv[1];sys.argv=["probe", "--models",os.environ["JARVIS_RECOGNITION_DIR"],"--binary","/opt/whisper/whisper-cli","--audio",p+"/input.wav","--model","base","--output",p+"/result.json"];runpy.run_path(p+"/probe.py",run_name="__main__")' "$PROBE_DIR" || PROBE_CODE=$?
sudo docker cp "$WEB:$PROBE_DIR/result.json" "$BUNDLE/stt-child-$(date +%Y%m%d-%H%M%S).json"
"${DC[@]}" exec -T jarvis-web python -c 'import pathlib,shutil,sys;p=pathlib.Path(sys.argv[1]);assert p.parent==pathlib.Path("/tmp") and p.name.startswith("jarvis-stt-probe-");shutil.rmtree(p)' "$PROBE_DIR"
printf 'Resultado del probe (0=transcrito, 1=fallo registrado): %s\n' "$PROBE_CODE"
```

La inferencia y los archivos temporales usan el usuario no privilegiado del
servicio. No se amplían límites ni permisos. Se copia **sólo el script aprobado**
porque la imagen actual no instala scripts/: no reconstruirla por este probe.
Si falla antes de escribir resultado, conservar el error y limpiar sólo el
directorio creado. Si falla durante reconocimiento, conservar resultado
parcial y limpiar sólo el directorio creado. No probar small si el artefacto
fijado no está instalado; ausencia se registra, sin descarga implícita.

Repetir Texto/Voz con ambos GGUF: saludo → petición indirecta → fuente válida,
CAPTCHA y fallo explícito; segundo plano/regreso/recarga/cambio de conversación.
Registrar por separado contexto/plan, herramientas, revisión, generación, STT,
TTS y primer audio; todos los truncamientos y timeouts. Evaluar contenido y
fuentes, no aceptar calidad por HTTP200/stop. Rendimiento/naturalidad/aceptación
física siguen pendientes hasta realizar estas tandas en el i7.

### Secuencia comparable en sesión persistente

Antes y después, misma cuenta sintética, modelo confirmado, opciones de
muestreo/plazo, modo automático y longitud auto o manual192 (anotarlo). Iniciar
sesión una vez por tanda y conservar el mismo hilo entre estos dos turnos:

1. «Hola, Ana, ¿qué tal?» (EN: «Hello, Sam, how are you today?»).
2. «Me gustaría que buscaras el manual oficial de Python y me dieras su enlace»
   (EN: «I would like you to find the official Python manual and give me its link»).
3. Recargar mientras responde o al terminar: mismo turno/identidad, ningún
   reenvío. Repetir en Voz con permiso automático y con requested + casilla.
4. En otra conversación sintética, texto y luego voz: saludo → búsqueda de una
   canción pública identificada por título/autor → petición de enlace. Registrar
   ambigüedad/CAPTCHA/fallo en vez de puntuar automáticamente como éxito.

Para comparar la muestra con motores bloqueados no provocar ni evadir CAPTCHA:
si ocurre, registrar alternativa intentada y resultado; si no ocurre, marcar
ese caso físico como no reproducido. El fixture sin red prueba el mecanismo,
no la disponibilidad de los buscadores desde la LAN.

Guardar diagnóstico privado por turno: need/current_request (sin saludo obsoleto),
permiso efectivo, motores solicitados/seleccionados/despachados, errores,
found/read/used y URL/procedencia. Añadir tokens/llamadas y duración por fase.
Un fallo STT impide enviar; búsqueda fallida y timeout de coordinador conservan
la transcripción enviada. Segundo plano pausa audio/captura; al regresar sólo
se recupera el texto guardado. Repetir con otra cuenta para comprobar rechazo
de los identificadores del primer propietario, nunca con historial personal.

La comparación de fases no mezcla relojes: servidor, cliente SSE, STT, TTS y
primer audio son campos distintos. `sudo docker stats --no-stream` es muestra
puntual, no pico ni p95. No llamar aceleración a parar antes por no resolver.
