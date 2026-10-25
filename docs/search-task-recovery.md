# Selección de motores y coste de coordinación

Base: #60, `ae8d31456c6b7ce033151bb62ff290cbb8aadbc7`. Corrección separada;
sin despliegue remoto, merge ni cierres. Evidencia privada fuera del repositorio.

## Investigación y diseño

Hecho comprobado en la imagen fijada de SearXNG (digest del overlay search,
revisión `22c64b8d394b680c7ea96be25f36dad14126420a`): `parse_generic`
añade los motores de categories a una lista engines explícita. Enviar
categories=general y engines=bing no selecciona Bing exclusivamente.
El catch del job también fabricaba errores de ambos motores ante cualquier
excepción. Ninguno de estos errores prueba que el motor solicitado se ejecutara.

La selección debe ser exacta; diagnóstico distingue solicitados, seleccionados,
ejecutados y errores observados. No se reasigna un error de DuckDuckGo a Bing.
La recuperación técnica usa solamente alternativas ya autorizadas y la misma
consulta, plazo y cuotas. Sin páginas ni alternativa termina explícitamente;
no consume una revisión semántica para describir un CAPTCHA o una lista vacía.
Contenido leído pero irrelevante/contradictorio conserva evaluación semántica.
Si no existe obligación externa, una búsqueda vacía puede provenir de una
clasificación equivocada: se conserva la revisión semántica que permite answer,
sin temas especiales ni búsqueda obligatoria para conversación/creación.

Un saludo completo, sin otra solicitud, puede ir a generación sin planificación.
No instala un atajo permanente: cada turno posterior se evalúa de nuevo. Una
acción validada persiste el objetivo del turno incluso si la herramienta falla;
la petición original y el contexto anterior permanecen separados.

Compromiso CPU: eliminar inferencias demostrablemente innecesarias, no elevar
timeouts ni sustituir al proveedor. El número de llamadas controladas no es una
medida de rendimiento del i7. Los MHT muestran STT correcto y response_incomplete,
no recognition_failed; no certifican el SHA ejecutado. Los tiempos físicos
aportados son contexto 72–73 s, búsqueda ~3,2 s y revisión 43–44 s hasta 120 s.
Su causa completa y la calidad de ambos GGUF requieren repetición física.

## Reproducción local y resultados

`PYTHONPATH=src:tests python3 -m unittest test_search_task_recovery -v`
(Windows: separar src/tests con `;`). Prueba HTTP autenticada con cookies/CSRF,
SQLite, recarga y rechazo de otra cuenta; ES/EN, saludo seguido de petición
indirecta, CAPTCHA, alternativa con fuente leída o fallo explícito. Proveedor y
herramientas controlados: no aceptación semántica ni latencia del GGUF.

Antes: cuatro subcasos HTTP del saludo entran en planificación; búsqueda vacía
intenta revise, y una tarea continuada conserva el objetivo anterior durante
el fallo. Después: saludo 0 inferencias de coordinación; petición siguiente
plan (no context heredado del saludo); fallo técnico 0 revise, hasta dos
consultas distintas. Con página leída hay evaluación, sin ella no hay generación
que aparente disponer de fuentes. El modelo puede fallar al planificar: esto no
promete que todas las solicitudes indirectas se resuelvan.

```bash
python3 scripts/probe_search_pinned.py
python3 scripts/probe_search_pinned.py --live
```

Primer comando: contenedor desechable sin red, Flask/parser/dispatch **reales**
de la imagen fijada, I/O de motores controlado. Antes falla: pedir Bing selecciona
y despacha Bing + DuckDuckGo; después pasan Bing, DuckDuckGo y ambos. No es sólo
un test de un formulario simulado. El segundo permite salida desde ese
contenedor para una consulta sintética pública NASA; no lee páginas. Ejecución
local real: Bing 10 resultados/0 errores, 1,8675 s; DuckDuckGo 0 resultados/CAPTCHA,
1,9206 s (incluyen docker run, importación y cierre, **no** tiempo del turno).
No son disponibilidad universal, benchmark, evasión de CAPTCHA ni prueba del i7.
El probe elimina sólo su contenedor con nombre único, incluso ante timeout.

Tanda focalizada final A: 69 pruebas, 68 correctas y un error de transporte
Windows, 57,301 s. Falló
`test_adaptive_sessions.AdaptiveApiTest.test_admin_limits_csrf_origin_validation_busy_and_persistence`
esperando HTTP 403 para Origin ajeno. No se declara la suite verde ni resuelto
el fallo intermitente histórico. Traceback relevante conservado:

```text
test_adaptive_sessions.py:61: self.call('/api/admin/resolution', ..., {'Origin':'http://evil.example'})
test_multiuser.py:54: response = conn.getresponse()
http/client.py:1430 getresponse -> :331 begin -> :292 _read_status
socket.py:719 readinto -> self._sock.recv_into(b)
ConnectionAbortedError: [WinError 10053] An established connection was aborted by the software in your host machine
Expected: HTTP 403; observed: client transport aborted before headers.
```

Compose validado por `test_library_compose` en ambas variantes (HTTP/HTTPS), con
identidad de almacén sintética, no dotenv privado. `git diff --check` correcto.
Una primera suite integrada conservó 498 pruebas: 7 fallos y 2 omitidas,
472,149 s. Detectó una parada técnica demasiado amplia que impedía reclasificar
una herramienta errónea a conversación/meteorología, y una expectativa de JSON
que no incluía la nueva procedencia. Se corrigió el alcance: sólo se omite la
revisión semántica vacía cuando existe obligación externa, una alternativa
individual acotada o el fallo de los motores seleccionados está demostrado.
Se restauran sin cambios las expectativas
anteriores de ciclos y reclasificación; SafeSearch sigue comprobándose a cero.
32 pruebas focalizadas posteriores correctas, 28,274 s. Tanda final ampliada:
61 correctas, 64,076 s (incluye neutralidad, reclasificación a meteorología,
continuidad y recuperación web). Suite integrada final en el PR dependiente.
No se ha eliminado la protección de ciclos ni el test de controles.

Contraste adicional de los MHT, sin publicar transcripciones: las peticiones
archivadas no activan source_requirement. También se cubre por ello el camino
genérico ES/EN de recuperación **sin** esa bandera: un motor individual vacío
→ otro motor autorizado → parada explícita si sigue sin contenido, cero revise.
No depende del tema, de una canción concreta ni de añadir otra inferencia. Una
búsqueda conjunta posiblemente mal clasificada conserva la revisión semántica
anterior; las regresiones de answer y meteorología siguen siendo obligatorias.
Tanda final ampliada de núcleo: 76 correctas, 79,359 s. Incluye saludos con
cláusula social/vocativo genérico. Tras conservar también la puntuación de
apertura española en esta vía: 7 pruebas focalizadas correctas, 10,499 s.
Incluye solicitudes indirectas sin bandera de fuentes
por API autenticada. Los saludos de ambos MHT entran en esa vía rápida; no se
convierte el vocativo en alias ni se altera la transcripción. Replay privado
controlado del resolver: dos acciones/consultas, una inferencia de contexto
simulada, cero revise, objetivo actual conservado y fallo explícito. No se
publica esa traza ni se atribuye al i7. Sessions además evita heredar una tarea
que sólo contenía un saludo; conserva tareas sustantivas aunque su original
hubiera sido un saludo.

`engines_requested` describe la selección de Jarvis; `engines_selected`, la del
parser de SearXNG; `engines_dispatched`, los procesadores despachados por upstream.
No demuestran que una petición HTTP al proveedor externo haya tenido éxito.
Errores observados conservan el motor original. Un fallo del job no fabrica
errores de motores; un desacuerdo de selección invalida los resultados. La caché
conserva procedencia, pero no cuenta como una nueva ejecución.

## Validación física y reversión

Usar la [guía única](web-physical-validation.md): tmux antes de SSH prolongado,
baseline con sesión persistente, mismas opciones y ambos perfiles. Ahora se
admite esta rama y su dependiente de diagnóstico. Confirmar el SHA **real** de
host/contenedor, no deducirlo del MHT. Mantener la lista real de 12 overlays en
su orden, `sudo`, `--env-file .env.local`, CA/HTTPS y las variables del perfil.
Respaldar estado/registro, overlays, dotenv e imágenes como indica la guía.
Build sólo web/tools; recrear SearXNG para releer scripts bind-mounted. No
reconstruir runtime ni descargar/activar otro GGUF. Restauración: código e
imágenes anteriores, sin sobrescribir conversaciones nuevas con SQLite vieja.

En una cuenta sintética repetir ES/EN: saludo → petición indirecta de recurso
público → fuente válida o fallo. Guardar objetivo actual, permiso efectivo,
motores solicitados/seleccionados/despachados, errores y páginas leídas; tokens,
llamadas y tiempo de context/plan/search/evaluate/revise/generación por separado.
Mantener todos los errores, truncamientos y timeouts. Comparar con los tiempos
aportados arriba sólo cuando exista una nueva medición física comparable. La
aceptación de coordinación, calidad, voz y rendimiento sigue pendiente allí.

## Dos GGUF reales locales: fallos conservados

Mini-probe sintético, **no** corpus físico: i9-12900H, Docker/WSL2, CPU limitada
a 4, binario real commit 8bb3cf0d2, GGUF verificados por tamaño/SHA del perfil,
contexto/plantilla/muestreo existentes, manual192, estado SQLite desechable y
herramientas controladas, sin salida de red ni usuario real. Coexistió con
pruebas: no benchmark limpio ni comparación de velocidad con el i7.

16 turnos (8/perfil), saludo → petición indirecta ES/EN, escenarios de fallo y
fuente disponible. Se registran entradas efectivas sintéticas, tokens, acciones,
terminales y todas las latencias en los informes locales, sin transcripciones
privadas. 8 saludos correctos, todos con una generación y **0 plan/context**;
1,5B 3,9955–4,4617 s totales, 4B 9,1235–10,3346 s. Esto confirma la vía rápida,
no acepta rendimiento ni muestra que toda formulación de saludo sea reconocida.

Las 8 peticiones de recurso **terminan con error**, no se ocultan como éxito:

| Perfil y caso | Inferencias/tokens entrada-salida | Consultas | Resultado |
| --- | --- | --- | --- |
| 1,5B ES (ambos escenarios) | plan 810/62 | 0 | source_requirement_unmet |
| 1,5B EN (ambos escenarios) | plan 790/60 | 0 | source_requirement_unmet |
| 4B ES, motores fallidos | plan 765/61 | 2 | engines_unavailable |
| 4B EN, motores fallidos | plan 759/66 | 2 | engines_unavailable |
| 4B ES, página disponible | plan 765/61 + evaluate 1079/51 | 2 | schema_invalid, fase evaluation |
| 4B EN, página disponible | plan 759/66 + evaluate 1077/50 | 2 | schema_invalid, fase evaluation |

1,5B propone answer/compose sin obtener evidencia: se conserva la obligación,
no se inventa URL ni se presenta una fuente leída. Plan 13,8608–14,9408 s; total
14,2409–15,1736 s. El 4B sí busca; fallo técnico: plan 36,0274/36,6158 s,
total36,4863/37,0975 s y **0 revise/context**. Página disponible: evaluación
44,6163/43,1683 s, totales80,0869/77,5389 s. No hubo truncamientos ni timeouts en
esta tanda; JSON/stop no equivalen a decisión válida. Estos fallos son pendientes
de planificación/evaluación, no de STT, SafeSearch o falta de red real.

Comparación de fases: la evidencia física anterior incluye context72–73 s y
revise43–44 s; los controles demuestran que un saludo y el fallo técnico ya no
requieren esas llamadas, pero los tiempos entre máquinas **no** demuestran
aceleración. El coste y la fiabilidad de plan/evaluate permanecen sin aceptar.

Repetir con el único runtime de pruebas ya separado del despliegue, binario y
modelos fijados disponibles, sin descargar nada:

```bash
PYTHONPATH=src python3 scripts/evaluate_search_recovery.py --binary /ruta/llama-server --models /ruta/modelos --profile qwen2.5-1.5b-instruct-q4_k_m --output /ruta/privada/probe-15b-nuevo.json
PYTHONPATH=src python3 scripts/evaluate_search_recovery.py --binary /ruta/llama-server --models /ruta/modelos --profile qwen35-4b-hauhaucs-q4km --output /ruta/privada/probe-4b-nuevo.json
```

El probe usa loopback8082, sólo en una máquina/contenedor aislado sin runtime en
ese puerto; nunca contra el despliegue ni montando su SQLite. Mantiene informes
parciales y rechaza sobrescritura. Salida1 significa turnos de recurso fallidos,
no fallo del proceso de medición. Los primeros informes se obtuvieron antes de
añadir ese exit1 final: completed sólo indicaba fin de la tanda, no aceptación.
La prueba HTTP autenticada controlada y el corpus físico siguen siendo validaciones
distintas. No se publica un «todo correcto» apoyado en los mocks.
