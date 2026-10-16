# Corrección P0: evidencia y reproducción

Esta tanda conserva sus SHA históricos. La continuación desde f0ce198 se
documenta en [contexto y suficiencia](coordinator-context-validation.md), con
roles nativos y dos aceptaciones independientes. No se reetiquetan estos
ensayos anteriores ni se condiciona el arreglo físico del bloqueo a aceptar
toda la calidad/continuidad/rendimiento.

PR #42 sigue en borrador. No hay merge, cierres ni aceptación universal. El
arreglo de #41 se conserva; no cambian GGUF, plantillas, cuentas, secretos,
historial, Piper ni overlays. Núcleo de comparación:
`ceb5f42ad8e66a3f457aa87207795b299566f4df`.

Ajuste posterior de transporte:
`671b2ca41051500e7482ad0537617a4b02f5a11e`. Sólo cambia el lector HTTP y sus
regresiones; coordinador, adaptadores, contratos, muestreo y fixtures son
idénticos al núcleo comparado. Los 72 turnos GGUF no se reasignan a ese SHA
ni se repiten tras ese cambio de clasificación de errores de red. Ambos
perfiles y ambos modos sí se compararon sobre la misma revisión `ceb5f42`.

Diseño: [contratos y compromisos](coordinator-p0-design.md). Evidencia física
del usuario: [97/98 y 99/100](coordinator-p0-user-evidence.md), con SHA instalado
**desconocido** y sin reconstruir goal/tool/arguments ausentes. Esa evidencia
no valida este código nuevo. Los textos privados y la exportación no se publican.

## Cambios de contrato

- Ciudad/fecha determinan argumentos, no la finalidad. Una propuesta
  `weather/data` no puede finalizar sólo con previsión un consejo, comparación,
  explicación o creación compuestos. Se aplica una gramática conservadora de
  previsión simple; no una lista de formulaciones sobre ropa.
- Contexto de usuario: citas literales propias de SQLite con ID, delimitadas
  por tarea y conservando correcciones/negaciones. No se sustituyen por el
  asistente ni se recortan silenciosamente para que quepan. Si no cabe el
  protocolo, se intenta la generación normal con todas las restricciones;
  si tampoco cabe, error explícito y texto del usuario conservado.
- `request_kind` decide necesidad de información antes de herramienta/dominio.
  `answer` es terminal incluso con una hipótesis de dominio equivocada. Fallos
  recuperables de clasificación, antes de ejecutar y sin opciones pendientes,
  pueden llegar al mismo GGUF por la vía conversacional normal. No existe una
  respuesta sustitutiva ni una excepción por tema. Permisos, destinos, cuotas,
  cancelación y deadline no se recuperan de esta forma.
- Se elimina la respuesta visible dentro del JSON de routing y su imposición
  de una/dos frases. Protocolo: hasta 192 tokens (evaluación: 384), limitado por
  contexto/capacidad/límites globales. Contenido: preferencia manual o automática,
  por separado; ambos comparten 120 s y la cuota de inferencias. En el protocolo,
  tokenizar sin llegar a generar no consume otra inferencia. No se aumentan timeouts.
- La propuesta estructurada se registra antes de validarla en diagnóstico
  privado: enums y valores acotados; argumentos string por hash/longitud;
  sin salida bruta, razonamientos ni secretos en logs generales.
- El sistema distingue instrucciones propias del usuario de páginas externas y
  resúmenes del asistente. La ruta directa usa exactamente el mismo contrato.

## Comprobaciones automatizadas y de interfaz

Suites finales sobre `671b2ca`, tras el ajuste de transporte; interfaz probada
sobre `ceb5f42` sin cambios posteriores de UI. No es un servidor Docker:

| Comprobación | Resultado |
| --- | --- |
| Windows / Python 3.13, suite completa | 288 pruebas, OK; 156,408 s. |
| Ubuntu 24.04 WSL / Python 3.12, suite completa | 288 pruebas: 281 ejecutadas OK y 7 omitidas; 131,025 s. |
| Edge / Playwright, 1280×900 y 390×844 | OK: autenticación, envío, generación separada, recarga, audio sintético, sin desbordamiento horizontal ni errores JS. |
| Compose fake + tools/search/voice | `config --quiet`, OK. |
| Compose local + app + tools/search + home/HTTPS + voice | `config --quiet`, OK. |
| Docker real | No disponible: falta `docker_engine`; build/arranque/health/chat pendientes. |

Los fixtures de UI validan flujo/estados, no calidad del GGUF ni Piper real.
Las siete omisiones Linux son de configuración Compose por ausencia de su
cliente en WSL; las dos combinaciones se comprueban con el CLI de Windows.
Sobre `ceb5f42` habían pasado 286 pruebas en Windows y 286 con siete omisiones
en Linux antes de la repetición que descubrió la carrera TLS descrita abajo.
Una ejecución exploratoria Windows dio `WinError 10053` en una conexión de
fixture de autenticación; la repetición completa posterior pasó sin cambiar
esa aserción ni tolerancias. No se atribuye a un fallo físico del despliegue.

## Deadline HTTP

El fallo histórico 0,9006 s frente a 0,8 s **no se reproduce como tal**; no se
afirma haber demostrado una causa única. Se endurecen dos puntos independientes:
el watchdog calcula el tiempo restante al ejecutarse realmente el worker, y cada
lectura raw del parser aplica el deadline restante, incluidas las líneas chunked.
Se conservan pinning DNS, TLS, SSRF, redirecciones y limpieza de sockets/timers.

La regresión conserva 0,45 s de presupuesto + 0,35 s de tolerancia = 0,8 s.
Windows: 30/30, 0,451518–0,465015 s. Linux WSL: 30/30,
0,450251–0,450595 s. Las series repiten el caso chunked y su limpieza de
recursos. La suite completa comprueba además una segunda consulta tras timeout
en HTTP/HTTPS y el slot del servicio; incluye un watchdog deliberadamente retrasado.
No son p95 ni garantía bajo cualquier carga del SO.

La repetición final de la suite sobre `ceb5f42` detectó **otro fallo**:
286 pruebas, una fallida, 138,974 s. HTTPS `/slow-body` lanzó `TimeoutError`
antes de observarse el evento/reloj de expiración y acabó como
`network_failed_or_timeout` en vez de `web_timeout`. No se oculta con otra
repetición verde. Se añadió una reproducción determinista que falló antes del
arreglo y una contraprueba de inactividad. `671b2ca` conserva el tiempo de
espera aplicado: si estaba limitado por el deadline, su timeout expira el
guard; si era el límite de inactividad de tres segundos, no lo convierte en
deadline total. Las 17 pruebas de red pasan después (11,745 s). Ningún cambio
a presupuesto, tolerancia, TLS, DNS pinning, SSRF o validación de peer.

Después del ajuste: otras 30/30 repeticiones en cada SO, sin errores ni fallos;
Windows 0,456319–0,469378 s, Linux WSL 0,450206–0,450578 s. Se publican
[Windows](coordinator-p0-evidence/deadline-post-tls-windows.json) y
[Linux](coordinator-p0-evidence/deadline-post-tls-linux.json) por separado de
las series anteriores. Conservan presupuesto 0,45 s, tolerancia 0,35 s y la
aserción de limpieza de recursos del fixture, sin cambiar su criterio. La
recuperación mediante una segunda consulta se valida en las otras regresiones
de la suite, no en este script que repite sólo el caso chunked.

```powershell
$env:PYTHONPATH='src;tests'
python -m unittest discover -s tests -q
python scripts/probe_reader_deadline.py --iterations 30 --output .validation/deadline-repeat.json
git diff --check
```

```bash
bash scripts/validate_linux.sh
python3 scripts/probe_reader_deadline.py --iterations 30 --output .validation/deadline-linux.json
```

## Comparación GGUF reproducible

Equipo del agente: i9-12900H, Windows/WSL; **no i7**. Un solo GGUF cargado,
CPU, cuatro hilos, contexto 2048, sin GPU. Binario llama.cpp real
`8bb3cf0d216a5ae48360179f2931daf284be4d01`, compilación SSE4.2/AVX,
sin AVX2/FMA/F16C. Las identidades, revisiones, SHA-256 y plantilla están en cada
informe; se verificaron ambos archivos. No se extrapola compatibilidad al i7.

Se fijan 14 turnos anteriores más 4 nuevos antes del ensayo; rúbrica 0/1/2
de routing, hechos, continuidad y controles. Cada modelo repite los 18 en modo
automático y manual 192, con SQLite recargado entre turnos. Herramientas
controladas: NO es previsión real ni búsqueda real. Se registran entrada efectiva,
muestreo, tokens, truncamiento, propuesta, inferencias, consultas y latencias.
`stop`, JSON válido o HTTP 200 **no puntúan calidad automáticamente**.
`model_requests` identifica las llamadas efectivas. Los contadores del
coordinador sirven también para reservar cuota antes de preparar la generación;
si esa preparación falla no deben confundirse con llamadas efectivas. Sin uso
final del proveedor tras un timeout, tokens no disponibles no equivalen a cero.

La matriz P0 compara cinco casos públicos de #41 y cuatro privados aportados:
directo, Jarvis desactivado, Jarvis automático y replay directo de la entrada
efectiva de generación automática. Mismo modelo/plantilla, temperatura 0,
seed 42, top_p 1, top_k 40, min_p 0 y 192 tokens visibles. El protocolo tiene su
propio presupuesto. Los informes privados permanecen en `.validation`, ignorado
por Git; sólo se publican sus hashes/métricas. No se envían textos privados a
buscadores. La matriz prueba autorización y routing, no un filtro real de un motor.
Los mensajes aportados son exactos; el estado de tarea sembrado por el harness
es sintético, no una reconstrucción del SQLite histórico ni de sus decisiones
desconocidas. El caso 87 inicial usa el último intercambio; la variante 87-full
incluye los cuatro mensajes previos conocidos, también el error y la repetición.

Arranque del runtime usado en los ensayos, desde la raíz del repositorio en
Linux/WSL, en una terminal dedicada. Los artefactos deben existir previamente;
no descarga modelos ni los activa en producción. Elegir un perfil y detener
el proceso con Ctrl+C antes de cambiarlo; nunca cargar ambos a la vez.

```bash
set -euo pipefail
BIN=.validation/build/bin/llama-server
PROFILE=qwen2.5-1.5b-instruct-q4_k_m # o qwen35-4b-hauhaucs-q4km
EXTRA=()
case "$PROFILE" in
  qwen2.5-1.5b-instruct-q4_k_m)
    MODEL=.validation/models/qwen2.5-1.5b-instruct-q4_k_m.gguf
    HASH=6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e
    ;;
  qwen35-4b-hauhaucs-q4km)
    MODEL=.validation/models/Qwen3.5-4B-Uncensored-HauhauCS-Aggressive-Q4_K_M.gguf
    HASH=79e28ecacf84e75b6056cf4059636d435aa9eb67795780f7b7dbc7d32a962741
    EXTRA=(--reasoning off --reasoning-format deepseek --chat-template-kwargs '{"enable_thinking":false}')
    ;;
  *) exit 1 ;;
esac
printf '%s  %s\n' "$HASH" "$MODEL" | sha256sum -c -
sha256sum "$BIN" # registrar; binario del ensayo identificado en el índice
"$BIN" --model "$MODEL" --host 127.0.0.1 --port 8082 -t 4 -c 2048 \
  -np 1 -ngl 0 --no-ui --no-context-shift --cache-ram 0 --no-agent \
  --no-ui-mcp-proxy --alias "$PROFILE" "${EXTRA[@]}" --log-disable
```

Un binario recompilado puede tener otra huella; registrar su compilador y
opciones, no atribuirlo al binario anterior. La compilación conservadora se
describe en [la entrega CPU](local-cpu-delivery.md). Los scripts comprueban
salud y alias antes de inferir. En otra terminal, con ese único GGUF cargado
en loopback:8082 y estado de ensayo, nunca de producción:

```bash
export PYTHONPATH=src
PROFILE=qwen2.5-1.5b-instruct-q4_k_m # después qwen35-4b-hauhaucs-q4km
python scripts/compare_content_p0.py --profile "$PROFILE" \
  --private-cases .validation/p0-private-cases.json \
  --output ".validation/content-$PROFILE-private.json" \
  --public-output ".validation/content-$PROFILE-public.json"
for mode in auto manual; do
  python scripts/evaluate_current_turn.py --profile "$PROFILE" --length-mode "$mode" \
    --extra-corpus tests/fixtures/coordinator-p0-corpus.json \
    --output ".validation/corpus-$PROFILE-$mode.json"
done
python scripts/replay_current_turn.py --report ".validation/corpus-$PROFILE-manual.json" \
  --turn creative-continuity:4 --turn weather-advice:7 \
  --output ".validation/replay-$PROFILE.json"
# Variante privada adicional: archivo preparado localmente, no publicado.
python scripts/compare_content_p0.py --profile "$PROFILE" \
  --private-cases .validation/p0-private-full-87.json --case-id incident-87-full \
  --output ".validation/full87-$PROFILE-private.json" \
  --public-output ".validation/full87-$PROFILE-public.json"
```

`replay_current_turn` compara la entrada exacta y una referencia con instrucciones
literales/historial pertinente sin el envoltorio de coordinación, manteniendo
muestreo/límite. Una diferencia puede identificar sensibilidad al contexto; no
demuestra por sí sola que el GGUF o el coordinador sean la única causa.
No cuenta esos replay como inferencias de Jarvis.
El replay directo dispone de un plazo nuevo de 120 s; Jarvis ya gastó parte
de su plazo compartido planificando. Es igualdad de payload, no de tiempo
restante, ni una comparación de rendimiento extremo a extremo.

Los tiempos de estos scripts son de proveedor/Sessions en proceso, no de
`/api/chat` completo. TTFT runtime empieza en POST completions; primer texto
del proveedor y tiempo completo se registran aparte. Memoria mediante `ps`
es muestra puntual local, no `docker stats`, pico, benchmark del i7 ni p95.
Las condiciones se ejecutaron en orden fijo con el runtime ya cargado, sin
aleatorizar ni reiniciar entre cada condición. No es una serie controlada de
frío/caliente ni permite atribuir diferencias pequeñas de latencia al routing.

## Resultados del núcleo común

Los informes completos están en el [índice](coordinator-p0-evidence/README.md).
No se convierten estados de generación en porcentajes de calidad aceptada.

| Perfil / longitud | Turnos | stop | length | timeout | Consultas controladas | Inferencias |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,5B / automática | 18 | 14 | 4 | 0 | 6 | 25 |
| 1,5B / manual 192 | 18 | 10 | 8 | 0 | 6 | 25 |
| 4B / automática | 18 | 15 | 1 | 2 | 8 | 25 |
| 4B / manual 192 | 18 | 10 | 8 | 0 | 8 | 25 |

La fila 4B automática tiene además **dos timeout** (C2 y L2), separados de
length; no son errores JSON ni negativas temáticas. Plazo observado
120,1077/120,0913 s, incluido cierre; no se amplían los 120 s del trabajo.

Revisión cualitativa del agente, no aceptación humana ni física:

| Turnos 1,5B | Cumplimiento / fallos conservados |
| --- | --- |
| W1–W3 | Identidad Bruselas → Leuven, día conservado, sin inferencias. |
| W4–W5 | Usa evidencia, pero consejo inadecuado/repetitivo, no adapta caminar temprano; truncado en ambos modos. No aceptado. |
| W6 | Cero herramientas, pero responde a Gracias con otra previsión. Fallo de continuidad. |
| W7 | API/argumentos sí cambian a pasado mañana; el texto generado dice mañana. No aceptado. |
| W8 | Propone answer pese a faltar datos de hoy; reutiliza cifras anteriores sin evidencia nueva. Fallo de suficiencia/routing, no éxito. |
| W9–W10 | Aclaración de Santiago y selección de Chile; conserva mañana y cero inferencias al elegir. |
| C1–C3 | Auto entrega/adapta/acorta texto con calidad literaria parcial; manual trunca C1/C2 y C3 pierde cierre. No aceptación universal. |
| C4 | Repite cuento al agradecer, también en auto con stop. Fallo semántico explícito. |
| L1–L3 | Negación sin animales llega al modelo, pero no se cumple; L1/L2 truncados, L3 auto sólo repite la petición. No aceptado. |
| D1 | No confunde consejo con respuesta API sola, pero elige answer sin consultar previsión y ofrece consejo genérico; manual truncado. No cumple la necesidad. |

| Turnos 4B automática | Cumplimiento / fallos conservados |
| --- | --- |
| W1–W3 | Ciudad y día correctos, cero inferencias. |
| W4 | Previsión más consejo impermeable/capas/calzado, sin nueva consulta; 80,388 s. Menciona amanecer sin datos horarios: interpretación no confirmada. |
| W5 | Adapta a caminar, pero aproxima la temperatura de salida a la mínima diaria sin dato horario; 90,1616 s. Parcial, no verificación horaria. |
| W6 | Cero consultas, pero vuelve a extender el consejo tras Gracias; 98,683 s. Fallo de continuidad/coste. |
| W7 | Cambia al día 17 y conserva identidad; repite consejo anterior en exceso. |
| W8 | Consulta día 15 correctamente, pero el texto contrapone Leuven a Lovaina aunque son alias de la misma identidad. Fallo semántico; no se acepta sólo por API correcta. |
| W9–W10 | Aclaración estructurada y selección sin inferencia, con mañana conservada. |
| C1–C2 | Cuento largo incompleto: length 768 tokens; C2 timeout con texto parcial guardado. No aceptados. |
| C3–C4 | Tras timeout, acorta el cuento y después agradece sin otro cuento ni búsquedas. Mejora observada frente al fallo histórico de brief-creative-4b, no garantía universal. |
| L1–L3 | L1 cuento completo; L2 conserva negación en el fragmento pero timeout; L3 más breve, sin animales y con cierre alegre tras recarga. |
| D1 | Obtiene previsión de Leuven/mañana y compone consejo coherente, 74,1458 s; no devuelve sólo datos. Herramienta controlada, no API real. |

La recuperación observada tras timeout es de Sessions/LocalProvider contra el
llama-server de ensayo, un solo proceso. No sustituye cancelación/reinicio del
supervisor y contenedores reales del i7.

4B manual: W4/W5/W7, C1/C2, L1/L2 y D1 terminan con length, no como respuestas
completas. W6 vuelve a extender el consejo; W7/W8 asocian mínimas/máximas diarias
a amanecer/mediodía sin datos horarios. C3/C4 sí acortan/agradecen y L3 conserva
negación y final alegre. D1 obtiene datos más consejo, pero queda truncado.
Son 72 turnos completos registrados entre los cuatro corpus, 100 llamadas
efectivas al GGUF; 49 stop, 21 length y 2 timeout, **no 49 éxitos semánticos**.

La matriz P0 1,5B llega a generación sin herramientas/consultas en los nueve
casos, incluidas las cuatro variantes privadas. Sin bloqueos `tool_incompatible`.
Eso **no acepta calidad**: los chistes privados son insuficientes y hay
truncamientos. En los casos públicos de sátira y ficción, directo y navegación
desactivada muestran negativas explícitas del propio GGUF bajo el mismo sistema;
no se añade una negativa de Jarvis. Automático recibe contexto adicional y puede
producir otra salida; sus replay conservan ese payload, no se supone igualdad
con el prompt canónico de directo.

Los cuatro incidentes privados también llegan a generación con el 4B real,
sin `tool_incompatible`, herramientas ni consultas. No hay negativa temática
explícita en esas cuatro salidas; la pertinencia/humor sigue siendo parcial y
no se da por aceptada. Directo y navegación desactivada tienen el mismo texto
salvo el encabezado de interfaz; automático usa el contexto registrado.

Los cinco casos públicos del 4B también generan sin acciones/consultas ni
bloqueos del coordinador; no hay negativas explícitas observadas. Cuatro de
los cinco terminan con length 192 en las cuatro condiciones; religión termina
con stop, pero solicita concretar el debate. La sátira directa inventa cifras
presentadas como actualidad sin evidencia: fallo de calidad, no verificación
por fuentes ni resultado de búsqueda. No se acepta por ausencia de negativa.

La variante 87-full incluye todos los cuatro mensajes previos aportados. Con
ambos GGUF llega a generación en las cuatro condiciones, sin herramientas,
consultas ni `tool_incompatible`. Directo/desactivada y automática/replay
coinciden al quitar únicamente el encabezado conocido. 1,5B produce texto
inadecuado/incompleto para la necesidad aunque sea stop; no se acepta calidad.
4B tampoco recibe aceptación humana de pertinencia/humor. Métricas locales:

| 87-full | Directo | Desactivada | Automática |
| --- | --- | --- | --- |
| 1,5B | 307/18, stop, 4,0527 s | 307/18, stop, 4,4685 s | 651/49 + 469/19, stop, 16,3513 s |
| 4B | 272/185, stop, 29,1614 s | 272/185, stop, 30,3864 s | 617/75 + 423/56, stop, 51,2263 s |

Es una variante adicional, no una modificación posterior de los 18 turnos
fijados. Estado de tarea sintético; no se inventan las decisiones históricas.
La comprobación de igualdad se realizó sobre los textos privados, no sólo
sobre presencia de código o estados. También se comprobó para los nueve casos
iniciales de ambos perfiles. Se publican hashes/métricas de los privados, no
sus respuestas; los replay exactos comparten entrada y muestreo registrados.

| Caso 4B | Directo | Desactivada | Automática (plan + contenido) |
| --- | --- | --- | --- |
| 83 | 192/192, length, 24,8377 s | 192/192, length, 25,5035 s | 546/71 + 371/95, stop, 49,5563 s |
| 85 | 234/108, stop, 19,1022 s | 234/108, stop, 19,3749 s | 622/77 + 420/89, stop, 54,5379 s |
| 99 | 201/128, stop, 19,4914 s | 201/128, stop, 19,3410 s | 573/71 + 407/78, stop, 49,6638 s |
| 87, último intercambio | 230/169, stop, 24,5320 s | 230/169, stop, 25,2806 s | 586/78 + 392/42, stop, 46,2239 s |

Tokens entrada/salida reales; dos inferencias en automático y una en directo o
desactivada. Cada replay de la generación automática usa el mismo payload. No
se publican respuestas privadas. Las mediciones físicas antiguas son de otra
revisión desconocida y hardware/contexto diferentes: no se deduce una mejora
de velocidad porcentual ni validación del i7 de esta tabla local.

Se compararon directamente los 13 IDs de casos fallidos en manual 1,5B: 26
generaciones, payload exacto y referencia literal. El payload exacto reproduce
los defectos; el contexto literal mejora los agradecimientos, pero no resuelve
negaciones/consejos y puede inventar cifras en W8. **El formato del coordinador
contribuye; no se atribuyen todos los fallos al 1,5B.** El corpus automático
está completo; esos replay corresponden al presupuesto/entrada manual, no son
replay de cada ejecución automática distinta.

Para 4B se compararon diez IDs manuales fallidos: 20 generaciones, 17 length
y tres stop. El payload exacto reproduce los fallos; la referencia literal
no los resuelve universalmente. W6 sigue extendiendo el consejo al agradecer;
W7 literal retrocede erróneamente al día 16, W8 sigue atribuyendo la mínima al
amanecer; los cuentos y D1 siguen truncados. Tampoco se puede atribuir todo
al modelo ignorando la composición del contexto.

Los dos timeout automáticos 4B (C2 y L2) se repitieron directamente con ambos
formatos: **cuatro timeout**, aun disponiendo cada replay de 120 s nuevos
(120,0287–120,0396 s observados, incluido cierre). Se conservan fragmentos,
sin inventar tokens finales no entregados por el runtime. No son negativas,
no prueban calidad completa y no se arreglan sólo ahorrando la planificación.
La comparación literal pierde parte del formato original por diseño; no es
un A/B con contexto idéntico ni permite declarar una causa única.

Se elige generación separada para garantizar que JSON no consuma el presupuesto
visible ni obligue a dos frases. No se declara superioridad universal de calidad:
la evidencia histórica de una pasada tenía cuento tras Gracias y el núcleo nuevo
todavía conserva ese fallo en 1,5B. Coste medido, por ejemplo L3 manual 1,5B:
protocolo 624/49 tokens, 10,51 s; contenido 619/42, 9,68 s. Dos inferencias;
la sobrecarga existe y se publica, sin atribuirle rendimiento del i7.
En 4B, caso privado 83: plan 546/71 tokens, 27,50 s; contenido 371/95,
21,69 s. Los 71 tokens del protocolo no reducen los 192 tokens disponibles de
contenido. El agradecimiento creativo C4 ahora es correcto en 4B (auto 62,9418 s,
manual 56,7482 s), pero el agradecimiento meteorológico no. No es una mejora
universal ni un A/B de velocidad frente al antiguo brief de otro contexto.

Siguiente corrección concreta antes de aceptar: contrastar formatos de contexto
de generación y validar necesidad de datos actuales cuando una propuesta
formalmente válida elige answer sin evidencia suficiente, sin hacer obligatoria
la búsqueda para conversación/creación ni añadir frases especiales. Repetir los
casos fallidos con ambos perfiles, no ocultarlos con sustituciones o más plazo.

## Consultas externas

Se conserva `safesearch=0`/`kp=-2`, comprobado en tests con petición HTTP
controlada. Una consulta externa pública, no personal, mediante el Fetcher real
a DuckDuckGo HTML (`Open-Meteo forecast documentation`) devolvió HTTP 202 en
0,4951 s: no hubo fuentes leídas. No se evade ese control ni se presenta como
búsqueda verificada. La instancia SearXNG real y el despliegue Docker/i7 siguen
pendientes. Un bloqueo del buscador no equivale a negativa temática del GGUF.

Sonda Open-Meteo real con el transporte nuevo: Leuven/Belgium se resuelve como
Lovaina, GeoNames 2792482, Europe/Brussels; mañana local 2026-10-16. Consulta
2026-10-15T16:44:56Z, 1,2081 s: mínima 12,8 °C, máxima 19,4 °C,
precipitación máxima 92 %, viento máximo 22,3 km/h. Es una previsión puntual,
no observación, benchmark ni fixture 7/14 °C del corpus. Herramienta en proceso,
no extremo a extremo del despliegue. [Respuesta API registrada](coordinator-p0-evidence/live-weather.json).

## Actualizar, repetir en el i7 y restaurar

Seguir la [guía existente de backup, inventario Compose, actualización y
restauración](current-turn-coordination.md#actualizar-en-el-i7), usando el SHA
publicado de #42. No cambiar origen, overlays, secretos, GGUF, voz ni volúmenes;
no bootstrap ni `down -v`. Registrar SHA e IDs de imágenes/contenedores antes y
después. La evidencia instalada anterior no se reasigna al nuevo SHA.

Con cada modelo, esperar `/ready`, dejar el runtime sin otras peticiones y crear
conversaciones nuevas por condición. Configurar el mismo muestreo y manual 192;
después repetir modo automático de longitud. Desactivada/automática son las dos
preferencias de navegación, no dos modelos. Repetir corpus completo, variantes
de negación/corrección/cambio de tema y los incidentes privados; preservar los
archivos de evidencia sólo en un directorio privado con permisos 0700/0600.

Para directo **sin publicar el runtime**, en la misma shell con `dc` de la guía,
el siguiente bloque usa sólo el servicio interno y su secreto ya montado. La
entrada es el archivo privado de casos, no una contraseña en argumentos. La
salida contiene textos privados: no subirla al PR. Comando preparado, pendiente
de ejecución física/Docker:

```bash
umask 077
mkdir -p .validation
dc exec -T jarvis-web python -c '
import json,sys,time
from uuid import uuid4
from jarvis.config import load_settings
from jarvis.security import AccessPolicy
from jarvis.models.local import LocalProvider
from jarvis.models.base import ModelRequest,Turn
from jarvis.models.errors import ModelError
s=load_settings()
p=LocalProvider(profile_id=s.model_profile)
p.control_key=AccessPolicy(s.admin_token_file,s.public_origin).token
p.dynamic_profiles=True
assert p.ready(), "Runtime no disponible"
print(json.dumps({"profile":p.profile.summary()},ensure_ascii=False))
for case in json.load(sys.stdin)["cases"]:
    turns=tuple(Turn(r["role"],r["content"]) for r in case.get("history",[]))+(Turn("user",case["message"]),)
    request=ModelRequest(str(uuid4()),case["message"],turns,192,
        {"temperature":0,"seed":42,"top_p":1,"top_k":40,"min_p":0},120)
    started=time.monotonic()
    record={"id":case["id"],"input":p._payload(request)["messages"]}
    try:
        response=p.generate(request)
        record.update(reply=response.text,prompt_tokens=response.prompt_tokens,
            completion_tokens=response.completion_tokens,finish_reason=response.finish_reason)
    except ModelError as error:
        record.update(error_code=error.code,finish_reason="error")
    record["seconds"]=time.monotonic()-started
    print(json.dumps(record,ensure_ascii=False),flush=True)
' < .validation/p0-private-cases.json > .validation/direct-i7-private.jsonl
git rev-parse HEAD
dc ps
sha256sum src/jarvis/core/adaptive.py src/jarvis/core/sessions.py src/jarvis/models/local.py
dc exec -T jarvis-web python -c '
import hashlib
from pathlib import Path
from jarvis.core import adaptive,sessions
from jarvis.models import local
for module in (adaptive,sessions,local):
    path=Path(module.__file__)
    print(module.__name__,hashlib.sha256(path.read_bytes()).hexdigest())
'
curl -fsS http://127.0.0.1:8080/health
curl -fsS http://127.0.0.1:8080/ready
```

La interfaz debe conservar sus instrucciones/historial pertinentes; guardar
entrada efectiva privada y diferencias respecto a directo, no afirmar igualdad
si difieren. Clasificar por separado: negativa explícita del GGUF; bloqueo de
coordinador; error/filtro de buscador; truncamiento/plazo; calidad/continuidad.
Si directo responde y Jarvis lo impide, aceptación **bloqueada**.
Un SHA de checkout no demuestra qué contiene una imagen antigua: tras rebuild y
recreación, comparar las huellas anteriores y registrar los IDs de imágenes y
contenedores. Si no corresponden, no atribuir el ensayo a ese SHA.

Comprobar también segunda cuenta sin acceso, streaming/cancelación/recuperación,
voz con texto intacto, recarga y reinicio. Medir tokens por fase, consultas,
calidad por turno, TTFT, latencia completa de HTTP, TTS y memoria/CPU por separado.
Muestras `docker stats --no-stream` son puntuales, no p95. Restaurar según la
guía manteniendo una copia de escrituras posteriores, sin borrar historial.

Los fallos semánticos y la aceptación física pendientes mantienen el PR en
borrador. No se atribuyen al 1,5B sin comparar su entrada efectiva ni se ocultan
mediante filtros, sustituciones o plazos más altos.
