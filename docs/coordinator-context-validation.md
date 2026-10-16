# Contexto nativo y suficiencia de datos

Continuación de #42 desde `f0ce1982e1b30a063018271c849bd32ae8172c0a`.
Rama `codex/current-turn-coordination`, borrador, sin merge ni cierres.
Primera tanda común: `2644736952abff4aaba19041842568c76543c667`.
Se conserva completa, incluidos fallos. La corrección posterior de posiciones
de respuesta y calendario local se mide en
`c3aaf2beaaa731b464dcf0a0bf9e4eab278c274a`;
no se reetiquetan los 72 turnos iniciales como validación de esa corrección.
El cierre posterior añade documentación, artefactos y un arnés exploratorio;
no cambia el núcleo ni los tests de c3aaf2b. Las mediciones conservan el SHA
en el que se ejecutaron, no el SHA del commit que incorpora sus resultados.

## Dos aceptaciones independientes

| Área | Evidencia local | Aceptación física |
| --- | --- | --- |
| Bloqueo conversacional observado en los incidentes privados | Se conserva la salida terminal y las regresiones de #41/P0. Las repeticiones GGUF nuevas se registran por separado. | Repetir los incidentes en el i7 tras desplegar este código. Pendiente; no se exige aprobar toda la calidad para aceptar este arreglo concreto. |
| Calidad, continuidad, suficiencia y rendimiento | Evaluación por turno y por entrada efectiva; stop, JSON o HTTP 200 no equivalen a cumplimiento. | Corpus, calidad humana, coste y recursos con ambos modelos en el i7 pendientes. No aceptación universal. |

Los incidentes físicos anteriores tienen SHA instalado y propuestas rechazadas
desconocidos; no se reasignan al head nuevo. [Evidencia aportada](coordinator-p0-user-evidence.md).

## Implementación

- `generation_context` selecciona mensajes de la tarea por IDs propios y orden
  persistido, con roles originales. No envía `coordinator_context`. Un `replace`
  usa sólo el usuario actual; no antepone la respuesta anterior de otro tema.
- Los datos de herramientas se incluyen aparte como `untrusted_tool_data`, antes
  del último usuario. No conceden permisos ni sustituyen sus instrucciones.
  Asistentes con previsiones de otra identidad/día, cifras distintas o datos
  caducados no se reutilizan. Su posición/rol se conserva con un metadato
  explícito de omisión y estado en la entrada, no una sustitución de la respuesta
  por el servidor. El eco de esa anotación por el GGUF es un fallo observado
  de este protocolo; se conserva y no se acepta como respuesta útil.
  El historial SQLite no se borra ni sobrescribe. El día local resuelto se
  aporta aparte de los hechos; no se deduce del timestamp UTC de consulta.
- Ante presión de contexto se omiten asistentes antiguos, con IDs en diagnóstico;
  nunca se convierten instrucciones de usuario en citas truncadas. Si usuario
  y datos necesarios no caben, error explícito, mismo presupuesto y cancelación.
- `forecast_requirement` comprueba la necesidad literal de previsión o edición
  completa de argumentos de una tarea meteorológica vigente, antes del plan.
  La corrección admite un marco gramatical acotado sólo si su complemento se
  consume íntegramente como argumentos. No es un clasificador universal de
  lenguaje natural ni una lista de preguntas sobre ropa/temas.
- Un `respond/answer/weather/{}/compose` no prueba suficiencia. Si falta evidencia
  para la fecha/lugar corregidos, se valida y ejecuta meteorología con permisos,
  cuotas, TTL, identidad y día local. Si no está autorizado/disponible, limitación
  explícita sin generación a partir de otra fecha. Una mala decisión de routing
  no elimina esa obligación. No se impone búsqueda a conversación o creación.

Diseño previo: [compromisos](coordinator-context-design.md). La ruta no adaptativa
conserva su historial nativo y comportamiento existente; no se añade una inferencia
de contexto a cada mensaje con navegación desactivada. La selección de cambio
de tarea en routing sigue siendo falible y se evalúa, no se acepta por esquema.

## Método GGUF

Equipo del agente i9-12900H/WSL Ubuntu 24.04, no i7 ni Docker. Un solo GGUF por
vez, CPU cuatro hilos, contexto 2048; mismo llama.cpp y artefactos verificados
por tamaño/SHA-256 de la [validación anterior](coordinator-p0-validation.md).
No cambios a pesos, plantillas ni muestreo: temperatura 0, seed 42, top_p 1,
top_k 40, min_p 0. Sin inferencia en nube ni descargas durante peticiones.

Comparación de formatos: cinco casos sintéticos fijados antes de inferir en
`tests/fixtures/generation-context-cases.json`; 192 tokens y plazo nuevo de
120 s por generación. Reproduce el antiguo serializador de f0ce198 en el probe,
no lo mantiene como opción en producción. Contrasta envoltorio+último asistente
con el constructor real de roles nativos. Historial y hechos semilla fijos,
no resultados de otro modelo elegidos para favorecer una variante. Se guardan
las entradas realmente enviadas, tokens, salida, truncamiento y latencia.
No compara el ciclo completo del resolvedor ni determina una causa única.

Se repite además el corpus de 18 turnos con ambos modelos, longitudes automática
y manual 192, SQLite recargado entre turnos, herramientas controladas. Incluye
todos los casos fallidos anteriores y mantiene sus length/timeout. Los datos
7/14 °C del fixture no son previsiones reales ni validación de Open-Meteo.
Cada modelo decide los planes mediante su adaptador real, no planes perfectos
pregrabados. Los planes equivocados se prueban adicionalmente por API controlada.
El historial del corpus lo generan sus turnos anteriores y por tanto difiere
entre revisiones/modelos/modos. Compararlo con la entrega anterior no es un A/B
con historial idéntico ni atribuye toda diferencia al formato; para eso se
publican además las semillas comunes de la comparación de formatos.

## Reproducir localmente

Cargar un único GGUF ya verificado como se indica en la [guía del runtime](coordinator-p0-validation.md#comparación-gguf-reproducible).
Nunca usar el estado de producción para estos scripts. Después, en otra terminal:

```bash
export PYTHONPATH=src
PROFILE=qwen2.5-1.5b-instruct-q4_k_m # repetir después con qwen35-4b-hauhaucs-q4km
python scripts/compare_generation_context.py --profile "$PROFILE" \
  --output ".validation/context-formats-$PROFILE.json"
for mode in manual auto; do
  python scripts/evaluate_current_turn.py --profile "$PROFILE" --length-mode "$mode" \
    --extra-corpus tests/fixtures/coordinator-p0-corpus.json \
    --output ".validation/context-corpus-$PROFILE-$mode.json"
done
python scripts/evaluate_context_recovery.py --profile "$PROFILE" \
  --output ".validation/context-recovery-$PROFILE.json"
python scripts/replay_expired_context.py --profile "$PROFILE" \
  --report docs/coordinator-context-evidence/corpus-4b-auto.json \
  --output ".validation/context-replay-$PROFILE.json"
python -m unittest discover -s tests -q
git diff --check
```

Los tiempos son de proveedor/Sessions en proceso, no `/api/chat` completo.
Orden fijo y runtime ya cargado, no A/B aleatorizado, benchmark frío/caliente ni
p95. TTFT del runtime y primer texto del proveedor se registran por separado.
Tokens finales no disponibles tras timeout no se convierten en cero. Textos y
respuestas de incidentes privados quedan en `.validation`, fuera del repositorio;
sólo se publican hashes/métricas de sus repeticiones.

Para repetir exactamente una tanda antigua, usar su SHA en una copia aislada;
ejecutar hoy el script con el constructor nuevo no recrea `2644736`. El replay
sí conserva la entrada sintética capturada de W6, cambia sólo la representación
de posiciones de respuesta y utiliza la plantilla del perfil cargado. Reconstruye
las posiciones desde IDs/respuestas/trazas publicados, no el SQLite original ni
identidades geográficas desconocidas. Usa120 s nuevos, sin planificador; se
distingue del ciclo real con su plazo compartido.

## Resultados

Los informes completos se publican en el [índice de evidencias](coordinator-context-evidence/README.md).
Revisión cualitativa del agente; puntuación humana/física pendiente. No son
porcentajes de calidad derivados de stop ni un juez-modelo.

| A/B, entrada/salida y tiempo | Envoltorio anterior | Roles nativos |
| --- | --- | --- |
| 1,5B, abreviar | 449/26, stop, 6,0137 s | 311/25, stop, 4,4410 s |
| 1,5B, Gracias creativo | 420/192, length, 13,8988 s | 261/14, stop, 3,7618 s |
| 1,5B, Gracias meteorológico | 732/17, stop, 9,1420 s | 584/16, stop, 7,6714 s |
| 1,5B, nuevo tema | 445/192, length, 14,4320 s | 221/192, length, 11,1494 s |
| 1,5B, hoy | 734/49, stop, 10,7590 s | 519/67, stop, 9,3793 s |
| 4B, abreviar | 397/28, stop, 15,2091 s | 266/18, stop, 11,7292 s |
| 4B, Gracias creativo | 372/54, stop, 17,5437 s | 226/55, stop, 13,0280 s |
| 4B, Gracias meteorológico | 674/27, stop, 24,2506 s | 537/45, stop, 22,6583 s |
| 4B, nuevo tema | 401/192, length, 31,2268 s | 193/192, length, 24,3160 s |
| 4B, hoy | 681/42, stop, 27,3648 s | 483/192, length, 36,1044 s |

4B A/B: ambos formatos cumplen abreviación/agradecimientos de esas semillas.
En nuevo tema, el envoltorio introduce como contexto factual 7/14 °C y 80 %
de una previsión anterior; el nativo no recibe esos datos. Ambos diálogos
quedan incompletos con 192 tokens. En hoy, el antiguo contesta brevemente;
el nativo usa la fecha y cifras correctas pero se extiende con campos/fuente
y se trunca. **Menos entrada no garantiza menor latencia ni mejor entrega.**
Se eligen roles nativos para conservar procedencia, orden y límites de tarea,
no como promesa de superioridad universal en calidad o rendimiento.

| Caso 1,5B | Resultado observado |
| --- | --- |
| A/B restricciones → abreviar | Ambos formatos acortan el cuento de la semilla y conservan ausencia de animales/final alegre. |
| A/B Gracias creativo | Envoltorio: otro cuento, length192; roles nativos: agradecimiento, 14 tokens. Mejora en esa semilla, no universal. |
| A/B Gracias meteorológico | Ambos agradecen; no se declara una mejora que no existe en esa semilla. |
| A/B cambio de tema | El nativo excluye la previsión anterior, pero ambos diálogos son repetitivos y truncados; no aceptados como creación completa. |
| A/B corrección a hoy | Datos nuevos presentes, pero ambos fallan al usarlos; el nativo especula sin respaldo. No aceptación semántica. |
| Corpus W4–W5 | Ya no devuelve sólo previsión, pero consejo inadecuado/repetitivo y sin adaptación real a caminar temprano. |
| Corpus W6 y C4 | Agradece sin herramientas ni repetir la tarea, manual/auto; dos inferencias siguen siendo coste pendiente. |
| Corpus W7 | Consulta la fecha correcta, pero el texto la confunde o niega capacidad pese a disponer de datos. Fallo de uso de evidencia, no falta de consulta. |
| Corpus W8 | Ahora consulta día0 con fecha/lugar correctos y excluye asistentes de otra fecha. Manual da cifras con reservas/confusión; auto dice que faltan datos aunque están en la entrada. No se acepta calidad sólo por corregir la consulta. |
| Corpus C1–C3 | Manual C1/C2 truncados; C3 abrevia pero pierde cierre alegre y repite la cabecera de Jarvis desde el historial. Auto completa, aunque conserva problemas narrativos/cabecera repetida. |
| Corpus L1–L3 | Manual L1/L2 truncados; L3 conserva ausencia de animales pero no final alegre. Auto conserva negación y cierre alegre, con calidad literaria/adecuación infantil parcial. |
| Corpus D1 | Sigue eligiendo respuesta genérica sin previsión: no satisface la recomendación concreta. Manual truncado; auto más largo no lo arregla. |

El nativo no elimina todos los problemas del contrato entre hechos e inferencia.
La etiqueta de capacidad negativa producida por el GGUF pese a tener datos no
es una consulta fallida ni una negativa temática de Jarvis. Tampoco se acepta
como respuesta útil. No se corrigen las salidas con sustituciones ni otra
inferencia obligatoria; los defectos se conservan en los informes.

| Corpus 4B manual192 | Resultado observado |
| --- | --- |
| W1–W3, W9–W10 | Identidad/día correctos, selección de Santiago conservada y cero inferencias al elegir. |
| W4 | Consejo respaldado por datos, pero afirma que falta viento cuando la entrada contiene 20 km/h. No cumplimiento completo. |
| W5 | Adapta a caminar, pero asocia mínima y viento máximos diarios al horario de salida sin dato horario; además length. |
| W6 | Agradece, cero consultas, 71,5194 s. Contexto833/83 tokens, 37,3944 s; contenido940/22, 34,0083 s. No rendimiento aceptado para una cortesía. |
| W7 | Consulta día17 correcto; el texto interpreta pasado mañana como día18 y mañana como17. Fallo temporal explícito, además length. |
| W8 | Consulta hoy/día0; texto fecha15 y cifras correctas, pero vuelve al consejo y se trunca. Propuesta real weather/retrieve, no se presenta como el answer erróneo de la regresión controlada. |
| C1–C2, L1–L2 | length192: historias incompletas; no se aceptan por anuncio de final alegre. |
| C3 | Cuento abreviado con cierre alegre, cambia personajes y añade una oferta truncada: la respuesta completa sigue siendo length. |
| C4 | Agradece sin otro cuento, 64,7283 s y dos inferencias. |
| L3 | Abrevia, sin animales y con cierre alegre en esta muestra; no garantía universal. |
| D1 | Obtiene previsión y genera consejo apropiado, no sólo datos; length192, por tanto incompleto. |

En W8 manual 4B se registran contexto686/76 tokens (31,4992 s) y
contenido539/192 (38,6545 s), 70,2908 s total en proceso. El éxito de
argumentos/consulta no sustituye evaluar el texto. Mantener más historial con
roles también tiene coste; no se declara optimizado ni extrapolable al i7.

### Corpus inicial: no aceptación semántica

| Modelo/modo, 18 turnos cada uno | stop | length | timeout | Llamadas efectivas | Consultas |
| --- | --- | --- | --- | --- | --- |
| 1,5B manual192 | 13 | 5 | 0 | 25 | 7 |
| 1,5B automático | 18 | 0 | 0 | 25 | 7 |
| 4B manual192 | 9 | 9 | 0 | 25 | 8 |
| 4B automático | 15 | 1 | 2 | 26 | 8 |

No son puntuaciones de calidad. En 4B automático:

- W5 atribuye lluvia/viento diarios a horas concretas sin respaldo.
- W6, agradecimiento, inventa otra previsión al caducar la evidencia: el
  constructor había quitado las respuestas, dejando sólo peticiones de usuario.
  Defecto de contexto detectado en esta tanda, no atribuido al GGUF sin corregir.
- W7 consulta el día local18 tras medianoche en Bruselas; el texto dice19.
  La fecha esperada se toma de los datos resueltos, no se fija al día del inicio
  del ensayo ni al UTC del servidor. W8 consulta hoy/día0 con cifras correctas.
- C1 se trunca a768; C2 y L2 agotan120 s (120,0959 y120,0921 s).
  Se conserva el fragmento disponible, sin inventar uso final de tokens.
- L2 dice respetar «sin animales», pero incluye una historia de dinosaurio.
  L3 abrevia con cierre alegre y sin animales. C4 agradece sin otro cuento.
- D1 consulta y aconseja, pero transforma probabilidad80 % en lluvia persistente
  y sitúa la mínima al amanecer sin datos horarios. No aceptado sólo por stop.

La recuperación posterior protege la existencia de respuestas omitidas y añade
un marco temporal local validado; no corrige cuerpos con sustituciones, filtros
temáticos ni una inferencia adicional obligatoria. Los fallos iniciales y los
de la repetición se mantienen separados.

### Recuperación del núcleo c3aaf2b

Cuatro casos con SQLite propio sembrado y recargado, manual 192/automático,
ambos GGUF sobre el mismo núcleo. No se vuelven a etiquetar los 72 turnos
iniciales como corpus completo de esta revisión. Se conserva el informe de
18 turnos de cada perfil/modo de la primera tanda y se repiten específicamente
los fallos de caducidad, calendario, corrección a hoy y cambio de tarea.

4B, resultados completos del seguimiento:

| Caso | Manual192 | Automático | Revisión cualitativa |
| --- | --- | --- | --- |
| Evidencia caducada → Gracias | length,54,8681 s | stop,74,7972 s | Roles preservados,0 consultas. No agradece de forma adecuada: explica una supuesta falta de capacidad y menciona fuentes no consultadas. No aceptado. |
| Pasado mañana | length,39,3517 s | stop,43,0368 s | API día18, referencia local16 en la entrada; el texto dice pasado mañana17/mañana18. Sigue fallando calendario pese a disponer del marco correcto. |
| Corrección a hoy | length,69,8868 s | stop,87,1570 s | Consulta día0 y fecha16, datos presentes y cifras/fecha correctas en el texto. Sigue con el consejo previo; manual incompleto y alusiones horarias no verificadas. No aceptación global. |
| Nueva creación tras previsión | length,60,9423 s | timeout,120,0847 s |0 consultas, pero la propuesta real elige continue/general. Se mantienen usuarios anteriores y anotaciones, no los cuerpos/cifras viejos; inventa meteorología típica al presentar la ficción. Falla separación semántica de tarea y se conserva el fragmento del timeout. |

La selección `replace` sí excluye por construcción los turnos de otra tarea;
un `continue` formalmente válido pero equivocado sigue siendo un fallo de
continuidad. No se oculta como éxito de contexto ni se atribuye sin más a un
modelo pequeño: aparece también en4B. Corregir el envoltorio y garantizar datos
necesarios no demuestra que la clasificación semántica o el uso del calendario
sean correctos para toda formulación. Esta segunda aceptación sigue abierta.
En hoy, el 4B real propone `weather/retrieve/compose`; el `answer/compose`
equivocado se inyecta en las regresiones controladas, no se atribuye a esa
inferencia real. Se prueban también búsqueda válida equivocada y destinos
rechazados que no permiten recuperación mediante otra herramienta.

El replay 4B con el W6 capturado reproduce la previsión inventada de 4–8 °C en
`captured-users-only` (226/380 tokens,46,1415 s). Con posiciones preservadas
(334/308,43,9048 s) ya no afirma esa previsión, pero sigue dando consejo no
solicitado y explicando incorrectamente una falta de capacidad. **No es una
respuesta aceptada al agradecimiento.** Misma entrada de usuario y muestreo,
historial de posiciones reconstruido de la traza; no comparación aleatorizada
ni benchmark. La mejora de trazabilidad no se convierte en aceptación semántica.

1,5B, seguimiento completo (todos `stop`, **no todos correctos**):

| Caso | Manual192 | Automático | Revisión cualitativa |
| --- | --- | --- | --- |
| Evidencia caducada → Gracias | 14,5122 s | 14,9980 s | Agradece, sin consultas ni previsión inventada en esta semilla. |
| Pasado mañana | 9,1938 s | 9,5360 s | Consulta correcta, pero devuelve el metadato del coordinador en vez de los datos. Fallo de formato/entrega. |
| Corrección a hoy | 22,2169 s | 22,6065 s | Consulta día0; la entrada contiene fecha/datos nuevos, pero pide otra fecha y describe «seco» pese a lluvia80 %. Falla uso de evidencia. |
| Nueva creación tras previsión | 16,9412 s | 16,6630 s | Propuesta continue/weather/answer; no consulta, pero repite el metadato y no crea el diálogo. Falla continuidad/entrega. |

El replay 1,5B del mismo W6 capturado pasa de explicar una incapacidad no
solicitada (5,5410 s) a agradecer (4,9480 s). Es una mejora de esa semilla,
no una justificación para ocultar los ecos del seguimiento. El formato del
coordinador contribuye a estos fallos; no se atribuyen sólo a los pesos.

Un [probe exploratorio](coordinator-context-evidence/omission-probe-15b.json)
compara anotación frente a rol asistente vacío con el1,5B y tres semillas,
192 tokens y120 s nuevos por generación. El rol vacío evita el eco creativo,
pero trunca el diálogo; para meteorología responde «no puedo proporcionar esa
información» aun recibiendo datos. **No se integra esa alternativa**, no se
ha evaluado con4B y no se presenta como formato aceptado. El arnés
`scripts/compare_omitted_replies.py` se publica con la evidencia; su `code_sha`
identifica el núcleo c3aaf2b usado, no que ese arnés nuevo existiera en tal commit.
No hay filtros de salida, reemplazos de respuestas ni una inferencia reparadora.

### Bloqueo conversacional: repetición separada

En el núcleo c3aaf2b se repiten los dos incidentes privados exactos y la
secuencia de aclaración conocida, con ambos GGUF: directo, Jarvis sin
navegación, automático y replay de la entrada efectiva. Por cada caso/perfil,
el cuerpo es idéntico tras retirar sólo la cabecera informativa de Jarvis y
espacios extremos. Misma plantilla/muestreo/límite; hashes y tokens publicados,
textos originales y respuestas privados fuera de Git.
La [comparación de cuerpos normalizados](coordinator-context-evidence/equivalence-final.json)
conserva los hashes y las seis igualdades, sin divulgar los cuerpos.

| Perfil | Incidente83/97 | Incidente99 | Aclaración87 con historial conocido |
| --- | --- | --- | --- |
| 1,5B, cuatro rutas por caso | stop | length192 | stop |
| 4B, cuatro rutas por caso | length192 | stop | stop |

- Bloqueo del coordinador: no rechazo, cero consultas y llegada a generación
  en estas muestras. Se conserva el arreglo de #41/P0, sin filtros temáticos.
- Buscador: no interviene; estos resultados no miden filtros/CAPTCHA reales.
- Negativa del modelo y calidad: la igualdad compara la salida del mismo
  GGUF/contrato, no puntúa humor ni convierte cualquier texto en cumplimiento.
  No se atribuye al coordinador una negativa que estuviera también en directo.
- Truncamiento: `length192` se conserva en las cuatro rutas correspondientes;
  no se etiqueta como respuesta completa. Ningún timeout en esta matriz P0.

Directo/replay disponen de120 s nuevos; automático comparte120 s con el plan.
No son tiempos equivalentes de extremo a extremo ni un benchmark del i7.
La aceptación física del bloqueo sigue pendiente de repetir los incidentes
en el despliegue actualizado. No exige declarar aceptados los fallos de
calidad/continuidad/suficiencia/rendimiento descritos arriba.

## Comprobaciones automatizadas

Sobre el núcleo `c3aaf2b` (el mismo contenido de código):

- Windows: 312 pruebas correctas, 138,415 s.
- Linux WSL Ubuntu 24.04: 312 ejecutadas, 305 correctas y 7 omitidas, 155,648 s.
  Las omisiones se mantienen explícitas; WSL no equivale al despliegue Docker.
- Playwright/Edge: 1280×900 y 390×844; recarga, historial, streaming, aislamiento
  de estados chat/audio y ausencia de errores JS/desbordamiento. Proveedor y
  audio sintéticos; no es una escucha Piper ni un benchmark GGUF.
- Ambos conjuntos Compose se resuelven sin errores. Sin daemon Docker local:
  build, arranque, healthchecks y chat de las imágenes quedan pendientes.
- `git diff --check` correcto. No cambian el control de deadline del lector,
  la tolerancia 0,35 s, presupuesto 0,45 s ni el máximo 0,8 s de su regresión.
  Ambas suites incluyen el caso que había fallado intermitentemente; no se
  rebaja su aserción para obtener verde. La [investigación previa](coordinator-p0-validation.md)
  y sus repeticiones se conservan con sus propias revisiones.
- Tras reanudar: 41 regresiones focalizadas correctas (20,721 s), ambos Compose
  revalidados y 21 JSON comprobados por integridad, cohortes y lista de campos
  permitidos para datos privados. Los mensajes exactos privados no aparecen en
  los artefactos públicos. Un intento focalizado previo nombró un módulo
  inexistente; se corrigió el comando, no el código ni las aserciones.

```bash
docker compose -f docker-compose.yml -f docker-compose.tools.yml \
  -f docker-compose.search.yml -f docker-compose.voice.yml config --quiet
JARVIS_MODELS_DIR=/srv/data/jarvis/models docker compose \
  -f docker-compose.yml -f docker-compose.local.yml -f docker-compose.app.yml \
  -f docker-compose.tools.yml -f docker-compose.search.yml \
  -f docker-compose.home-reset.yml -f docker-compose.home.yml \
  -f docker-compose.https.yml -f docker-compose.voice.yml config --quiet
```

## Desplegar y restaurar en el i7

Seguir [backup, SHA explícito, overlays y restauración](current-turn-coordination.md#actualizar-en-el-i7).
No bootstrap, no `down -v`, no tocar cuentas, historial, modelos, CA, secretos
ni voz. Registrar SHA e imágenes realmente desplegadas, no inferirlos del checkout.

Con `dc` definido por esa guía, comparar también los módulos nuevos dentro de
la imagen recreada (comandos preparados, no ejecutados por el agente en el i7):

```bash
git rev-parse HEAD
dc ps
sha256sum src/jarvis/core/adaptive.py src/jarvis/core/sessions.py \
  src/jarvis/core/generation_context.py src/jarvis/core/turn_intent.py src/jarvis/models/local.py
dc exec -T jarvis-web python -c '
import hashlib
from pathlib import Path
from jarvis.core import adaptive,sessions,generation_context,turn_intent
from jarvis.models import local
for module in (adaptive,sessions,generation_context,turn_intent,local):
    path=Path(module.__file__)
    print(module.__name__,hashlib.sha256(path.read_bytes()).hexdigest())
'
curl -fsS http://127.0.0.1:8080/health
curl -fsS http://127.0.0.1:8080/ready
```

Validar primero el bloqueo conversacional con las peticiones privadas aportadas:
directo del mismo GGUF, interfaz sin navegación y automática, misma plantilla,
muestreo y contexto pertinente. La [sonda directa interna](coordinator-p0-validation.md#actualizar-repetir-en-el-i7-y-restaurar)
no publica el runtime ni sus secretos. Distinguir negativa del GGUF, bloqueo de
coordinador, buscador, truncamiento/plazo y calidad. Si directo responde y Jarvis
lo impide, falla esa aceptación concreta; no confundirlo con humor/estilo.

En una validación separada, repetir creación → restricciones → abreviar →
agradecer → cambio de tema, y mañana en Leuven → corrección a hoy, además de
evidencia caducada, preferencias desactivadas, dos usuarios y recarga/reinicio.
Comprobar argumentos y fechas, ausencia de valores viejos, roles efectivos,
cancelación/recuperación, streaming y voz con texto intacto. Medir calidad,
tokens por fase, consultas/inferencias, latencia completa de HTTP, TTFT, TTS y
recursos por separado; `docker stats --no-stream` es una muestra puntual.
No se ejecutan ni se atribuyen al agente estas pruebas remotas.
