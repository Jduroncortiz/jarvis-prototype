# Fiabilidad de planificación y evaluación

Base exacta: #62, `d1cdb03b100a3cb593a13028589325565a7a18d5`.
PR separado; #61/#62 permanecen separados y en borrador. Sin despliegue remoto,
merge ni cierres. No se modifican modelos, secretos, datos ni overlays.

## Investigación previa y diseño

Hechos del código base: `decision_schema('evaluate')` devuelve None. Evaluación
recibe además contratos de planificación y contexto que no necesita. Una
decisión answer con obligación externa no satisfecha termina sin recuperación.
Los informes sintéticos anteriores muestran cuatro fallos con fuente disponible:
1,5B propone answer; 4B termina schema_invalid en evaluación. Los informes no
conservaban la decisión evaluadora rechazada; no se deduce su contenido.

Hipótesis por contrastar: limitar sintaxis e instrucciones por fase reduce
confusiones; una recuperación determinista de una obligación explícita evita
otra inferencia de revisión. JSON válido no demuestra pertinencia. Se conservará
la evaluación semántica y las comprobaciones de citas, permisos y vigencia.
No se recuperará una consulta ya intentada ni una prohibición o cuota agotada.

Coste CPU: mismo GGUF/plantilla/contexto/muestreo y 192 tokens manuales en la
comparación. Sin llamadas adicionales sistemáticas ni ampliación de plazos.
Fuentes controladas no demuestran conectividad de motores ni aceptación del i7.

La telemetría de reconocimiento se investiga por separado: muestra no disponible
no equivale a CPU cero; SIGKILL por sí solo no identifica la causa.

## Evidencia real local y comparación

Tandas nuevas sobre el núcleo base y el corregido, no reutilización de los mocks
ni de las mediciones previas. i9-12900H local, Docker/WSL2, 4 CPU por contenedor,
6 GiB (1,5B) / 8 GiB (4B), sin red ni GPU. Se verifica tamaño/SHA del GGUF y
alias; mismo binario conservador, plantilla, contexto2048 y muestreo
temperature0/seed42/top_p1/top_k40/min_p0, salida manual192. Sólo un GGUF a la
vez; hubo pruebas HTTP ligeras concurrentes en algunas fases. No es benchmark,
p95 ni medición del i7. Los hashes de los tres módulos medidos se contrastaron
después: siguen idénticos al código de esta corrección.

[Informe sintético público](../evaluation/coordinator-reliability.json): 20
peticiones de recurso (8 base, 12 corregidas), decisiones estructuradas completas,
motivos precisos, acciones, citas, tokens/llamadas/tiempos y hashes de los informes
originales. Éstos siguen intactos localmente, con entradas efectivas completas;
el probe permite reproducirlas. Los MHT/JSON privados del usuario no se incluyen.

### Qué fue rechazado

1,5B base: JSON válido, decisión semánticamente equivocada para la obligación
externa. ES propone respond/answer, goal=encyclopedia; EN goal=general. Ambos
arguments={}, delivery=compose, response=null. Cero consultas y
source_requirement_unmet. No es rechazo temático ni error de parseo.

4B base: planificación sí consulta. En evaluación devuelve estos objetos válidos
como JSON, pero de **otro contrato**:

```json
{"goal":"encyclopedia","tool":"answer","arguments":{"question":"Me gustaría que me dieras un enlace al manual oficial de Python."}}
```

```json
{"goal":"read","tool":"search","arguments":{"question":"I would like you to give me a link to the official Python manual."}}
```

El validador anterior informaba schema_invalid. La regresión conserva el primero
literalmente y el nuevo diagnóstico identifica evaluation_fields_invalid: faltan
los cinco campos de evaluación. No era JSON ilegible ni evidencia insuficiente.
json_invalid conserva posición/línea/columna por separado. Los códigos
evaluation_verdict_invalid/reason_invalid/quotes_invalid/inference_invalid/
next_invalid/inconsistent distinguen otras validaciones del contrato.

### Fuente disponible: cuatro fallos pasan a entrega con procedencia

Fuente controlada idéntica: https://docs.python.org/3/, título Python
documentation, texto público sintético que describe tutorial y referencias de
Python. La salida conserva ese extracto literal con cita [[1]], y el turno guarda
esa URL/título como fuente utilizada. Se revisó el contenido, no sólo stop/200.
No demuestra que el lector haya consultado el sitio real ni su disponibilidad.

| Perfil/idioma | Base: tokens entrada/salida; total | Corrección: tokens entrada/salida; total |
| --- | --- | --- |
| 1,5B ES | plan810/62; 16,8930s, fallo | plan773/62 + evaluate905/71; 34,2384s |
| 1,5B EN | plan790/60; 14,3923s, fallo | plan753/60 + evaluate887/71; 31,5373s |
| 4B ES | plan765/61 + evaluate1079/51; 92,7953s, fallo | plan728/50 + evaluate873/78; 72,2969s |
| 4B EN | plan759/66 + evaluate1077/50; 92,7084s, fallo | plan722/45 + evaluate863/78; 70,4822s |

Tiempos del proveedor corregido, plan/evaluate respectivamente: 1,5B ES
15,2072/18,6323s, EN14,6192/16,5423s; 4B ES32,1547/39,7069s,
EN31,0113/39,0655s. Todas las peticiones corregidas hacen una consulta lógica
(puede seleccionar ambos motores), cero context/revise y como máximo dos
inferencias. 1,5B sigue proponiendo answer; se recupera sin otra inferencia.
La evaluación 4B baja de1079/1077 a873/863 tokens de entrada, sin modificar
max_tokens ni el plazo. Antes el1,5B terminaba antes porque **fallaba**: no es una
comparación de aceleración. Los datos de cada fase, incluidas las fallidas, están
en el informe; métricas de navegador/audio no se han medido en esta tanda.

### Bloqueos e insuficiencia: límites y fallos conservados

- Cuatro casos corregidos de motores bloqueados: una planificación, una consulta
  lógica, cero evaluación/revisión; engines_unavailable. Sin enlaces inventados.
- 1,5B ES, página legible pero irrelevante: propone enough/supported y una cita
  inventada «Manual oficial de Python». Se rechaza por unsupported_quote,
  33,0887s. **Fallo semántico real del evaluador**, contenido no publicado.
- 1,5B EN, página irrelevante: stop/conflict, 25,6713s. Rechazo honesto, pero
  «conflicto» no describe con precisión una simple ausencia de evidencia.
- 4B ES/EN, página irrelevante: stop/missing, pero introduce su URL en inference;
  unattributed_inference_citation, 73,9670/68,6399s. Rechazado, no inventa un
  recurso verificado. Sigue siendo un incumplimiento del contrato del modelo.
- EN conserva algunas plantillas deterministas en español; ES cita el extracto
  inglés sin traducirlo. Entrega del recurso/cita comprobada, calidad lingüística
  no aceptada universalmente. No se oculta como cumplimiento completo.

24 turnos corregidos (12/perfil), más16 de base. Los12 saludos corregidos usan
sólo generación, cero planificación/contexto/herramientas. Total1,5B
3,9105–4,8710s, 4B8,7452–10,0109s. No hubo truncamientos ni timeouts en ninguna
de estas40 muestras; eso no elimina los fallos observados ni prueba calidad.
El indicador controlled_acceptance valida entrega/procedencia o rechazo sin
invención, **no** que todas las decisiones sean correctas. La validación física
del i7 y las consultas a motores externos reales siguen pendientes.

## Contratos y recuperación

Evaluación usa el mismo formato `response_format.type=json_object` con `schema`
que entiende el commit fijado de llama.cpp (8bb3cf0d216a5ae48360179f2931daf284be4d01).
Objeto cerrado: verdict, reason, quotes, inference, next. Hasta tres citas con
índice y texto acotados; next es null o una acción del catálogo con argumentos
restringidos. No tool calling nativo. La gramática no concede permisos ni hace
verdadero un texto. Después siguen: forma y coherencia, cita literal y fuente
existente, contenido leído, vigencia y validación completa de la siguiente
acción/URL. No se utilizan snippets como página leída ni URLs del modelo como
fuentes. Una interpretación se etiqueta, nunca se presenta como hecho probado.

Cada fase recibe sólo sus instrucciones. Evaluación no incluye protocolos de
contexto/plan ni progreso de aclaraciones. Conserva la petición actual,
restricciones de vigencia, páginas no fiables y siguientes acciones posibles.
Plan/revisión no reciben reglas de relación entre tareas; contexto sí las recibe.

Si answer contradice una obligación **explícita del turno actual**, no hay
consulta anterior y la capacidad está disponible, el coordinador propone la
lectura de la URL autorizada o una búsqueda del objeto solicitado. No envía todo
el historial; no recorta restricciones de una consulta larga. La propuesta pasa
otra vez por validación, permisos, cuotas, ciclos y el mismo plazo. No usa una
inferencia de reparación ni añade presupuesto. Una lectura fallida no se
reinicia automáticamente por proponer answer. Una tarea heredada sin referencia
resuelta tampoco habilita esta vía. Conversación, creación y transformación de
texto proporcionado conservan sus rutas sin consulta obligatoria.

El diagnóstico privado registra la evaluación estructurada antes de validarla,
con citas/afirmaciones reducidas a hash y longitud; nunca salida bruta,
razonamientos, prompts o secretos en logs generales. El probe público opt-in
guarda decisiones completas sólo para sus entradas sintéticas fijas.

## Reconocimiento: contraste independiente

Las cuatro pruebas originales de `test_recognition_usage` pasan en Linux Docker
local (2,221 s). **No reproduce** los dos fallos aportados por el usuario y no los
invalida: falta su entorno/traceback para atribuir la causa. Las comprobaciones
estrictas de muestra final en un /proc operativo no se han eliminado.

Se reproduce por separado una recogida anticipada: el reloj seguía avanzando
después de returncode conocido. Ahora queda fijado al observarlo y se informa
child_already_reaped, sin inventar una muestra final. La cancelación Linux usa
la señal al hijo propio antes de waitid/WNOWAIT, evitando que Popen.kill haga
poll/reap antes del muestreo. Esto corrige una carrera posible; no demuestra que
fuera la causa de aquellos fallos. No cambia el límite CPU ni los dos hilos.

`child_cpu_sample_status`: final/partial/unavailable; `child_cpu_sample_reason`
indica sampled, proc_sample_unavailable, child_already_reaped o
wait_observation_unavailable. CPU ausente=null; una muestra válida cero=0.0.
No se deduce OOM ni límite CPU sólo de SIGKILL. Ocho pruebas Linux, 2,261 s:
incluyen señal controlada, muestra ausente/cero, cancelación sin reap implícito,
recogida anticipada y API autenticada. No son Whisper real ni aceptación del i7.

## Reproducción y actualización física pendiente

Pruebas controladas, desde el checkout de esta rama:

```bash
PYTHONPATH=src:tests python3 -m unittest test_evaluation_reliability test_adaptive_core test_source_obligations test_resource_request test_indirect_resource_request test_content_neutrality test_search_task_recovery test_recognition_usage -v
git diff --check
```

Probe de GGUF, sólo en un entorno de pruebas aislado con los binarios/modelos y
dependencias ya instalados. Nunca montarlo sobre SQLite personal ni apuntarlo
al runtime activo. Comprueba puerto loopback8082 libre, artefacto y alias. Crea
estado desechable, sin descargas ni consultas externas; guarda entradas efectivas,
decisiones, métricas y fallos. Usar nombres nuevos, no sobrescribir los informes.

```bash
read -r -p 'Binario llama-server fijado, en el entorno de pruebas aislado: ' BINARY
read -r -p 'Directorio de modelos ya verificados: ' MODELS
read -r -p 'Directorio privado de resultados nuevo: ' RESULTS
test -x "$BINARY" && test -d "$MODELS"
umask 077
mkdir "$RESULTS"
for PROFILE in qwen2.5-1.5b-instruct-q4_k_m qwen35-4b-hauhaucs-q4km; do
  PYTHONPATH=src python3 scripts/evaluate_search_recovery.py --binary "$BINARY" --models "$MODELS" --profile "$PROFILE" --include-insufficient --output "$RESULTS/$PROFILE.json" || {
    CODE=$?; test "$CODE" -eq 1 || exit "$CODE"
    printf 'Fallo de aceptación conservado: %s\n' "$RESULTS/$PROFILE.json"
  }
done
```

Salida1 ahora significa fallo de las comprobaciones de esta tanda: fuente
disponible exige recurso con procedencia; bloqueada/irrelevante exige fallo
honesto sin cita. `resource_errors` conserva también los rechazos esperados.
`controlled_acceptance` es una comprobación limitada, no puntuación universal de
calidad. Revisar las respuestas y todas las fases, truncamientos/timeouts; no
confundir los motores controlados con SearXNG/proveedores externos reales.

Instalación real: seguir la [guía única](web-physical-validation.md), en tmux,
baseline antes de actualizar, sesión HTTPS persistente por tanda y ambos perfiles
con las mismas opciones (auto y manual192). La guía conserva los **12 overlays
reales y su orden**, `.env.local`, sudo, CA/HTTPS, cuentas, preferencias,
historial, modelos, voces y reconocimiento. No inferir entorno desde etiquetas.
Respaldar estado/registro/dotenv/overlays/CA e imágenes y anotar BASE/TARGET.

Desde una instalación ya contrastada en el head de #62, esta corrección sólo
requiere construir/recrear jarvis-web. En el paso3 de la guía, conservar checkout,
comparación de configuración/entorno y comprobaciones de salud; sustituir
**sólo** sus comandos build/up por este bloque. DC, BASE, TARGET y BACKUP ya
deben estar comprobados después del respaldo. El paso2 ha detenido tools y
SearXNG: start los recupera sin reconstruir/recrear ni cambiar su imagen.

```bash
test "$BASE" = d1cdb03b100a3cb593a13028589325565a7a18d5
test "$(git rev-parse HEAD)" = "$TARGET"
git diff --exit-code "$BASE" "$TARGET" -- 'docker-compose*.yml' deploy config src/jarvis/tools
"${DC[@]}" config --quiet
"${DC[@]}" build jarvis-web
"${DC[@]}" start jarvis-tools searxng
"${DC[@]}" up -d --no-build --no-deps --force-recreate jarvis-web
curl --fail --cacert "$CA" https://jarvis.home/ready
```

Si BASE es anterior, no usar ese bloque: la guía integrada incluye build de
web/tools y recrear SearXNG por los cambios de #61. No reconstruir ni activar
runtime/modelos por esta corrección. Restaurar mediante las imágenes/código
BASE y los mismos overlays/entorno como explica la guía; no sobrescribir
conversaciones nuevas con una SQLite vieja. El agente no ejecutó estos comandos
en el i7. Calidad, tiempos, voz y coste de convivencia allí siguen pendientes.
