# Referencias del objetivo, no mera presencia de pronombres

Seguimiento de #63 sobre87ded26bf861e026a6c411c1655ace63325d7210, misma rama
codex/coordinator-evaluation-reliability. #61/#62 intactos, PR en borrador.
Sin merge, cierres ni despliegue remoto. Se conserva la corrección del prefijo.

## Reproducción exacta

Son las solicitudes sintéticas de la revisión independiente aportadas por el
usuario, no transcripciones privadas ni pruebas GGUF:

- ES: «Dame un enlace al manual oficial de Python que explique sus generadores.»
- EN: «Give me a link to the official Python documentation that explains asyncio.»

Cada una con answer (goal=general, arguments={}, delivery=compose, response=null)
y con search (goal=general, url=null; consulta ES «manual oficial Python
generadores», EN «Python asyncio documentation»). API HTTP autenticada, cookies y
CSRF reales; proveedor/herramientas controlados, página pertinente en
https://docs.python.org/3/ y cita literal válida del evaluador.

Se exportaron src/config/deploy/tests de ambos SHA con git archive a directorios
aislados de validación, sin cambiar checkout ni servicios. Se ejecutan las mismas
cuatro regresiones en cada fuente:

| Revisión | ES answer/search | EN answer/search | Consultas por caso |
| --- | --- | --- | --- |
| 44164a7 | resolved/resolved | resolved/resolved | 1 |
| 87ded26 | needs_clarification/needs_clarification | needs_clarification/needs_clarification | 0 |
| Corrección | resolved/resolved | resolved/resolved | 1 |

En87ded26 los cuatro pendientes son resource.reference. HTTP200/stop también
aparece con aclaración: no basta para aceptar la resolución. Los cuatro casos
corregidos llegan a evaluación; no se fuerzan respuestas ni se omite evidencia.

[Evidencia exacta antes/después](../evaluation/resource-reference-binding.json):
las12 observaciones de API, decisiones controladas, consultas, estado/campo
pendiente y hashes de los logs originales. Los resultados no se atribuyen a
GGUF ni a un buscador externo. Los originales locales se conservan intactos.

## Resultados automatizados

- Comparación exacta:44164a7 cuatro correctas,7,610s;87ded26 cuatro fallos
  reproducidos,7,003s; corrección cuatro correctas,7,097s.
- Foco final:8 pruebas nuevas correctas,8,509s; incluye los cuatro casos,
  variantes sin excepciones por entidad, aclaraciones realmente necesarias y
  recarga con cápsula anterior SQLite que no contamina el objetivo Python.
- Suite integrada: **531 pruebas,528 correctas y3 omitidas,439,629s**. Omisiones:
  symlink Windows sin privilegios y dos pruebas específicas de Linux. No se
  modifica reconocimiento ni se reinterpretan como omisiones los tres fallos
  reportados por el usuario. Aquellos siguen pendientes en su entorno.
- Compose HTTP/HTTPS con11 overlays versionados y almacén sintético, correcto
  en la suite; no certifica dotenv/overlay12 privados. Sintaxis Bash y
  diff --check correctos. Origin/CSRF, cuotas/cancelación, SSRF/TLS y plazo
  absoluto conservados. No hubo abortos HTTP Windows en esta pasada, pero no
  se declara resuelto el problema histórico por ello.

El núcleo probado se publica enaa735b9; el commit posterior sólo añade este
informe y la evidencia. No se repiten mediciones GGUF, Piper/Whisper, navegador
real o i7 en esta corrección acotada. No se declara aceptación física ni calidad
universal por los proveedores controlados o por esta suite correcta.

## Criterio corregido

La gramática de la petición separa acto de entrega, determinante del recurso,
objetivo y cláusulas independientes. El control pregunta si **el objetivo** es
anafórico (ese manual, su URL, one of their manuals), no si aparece sus/that/it
en cualquier posición. Una subordinada tras link no se trata como demostrativo
del objetivo. Un complemento nominal como «manual sobre SQLite» o un tema local
identificable evita heredar un referente ajeno. Se comparten los mismos spans
con RequestFrame; no hay excepción por Python, tema ni frase del incidente.

La comparación de referencias no modifica el texto consultado. Se conservan la
autoridad literal, NFC, restricciones antepuestas/pospuestas y límite de240
después de añadir el contexto permitido. La cápsula anterior sólo se usa si el
objetivo la necesita y sigue validada por tarea, propietario, mensajes y
caducidad; no se añade el historial para resolver un relativo local.

Se mantienen aclaraciones sin consulta para «ese manual», «su URL», objetivos
partitivos sin dueño y modificadores de idioma/fecha que no identifican el tema.
Las comprobaciones adicionales usan Python, SQLite y Rust, nominales compuestos,
recarga y otra cuenta. El análisis sintáctico acotado no demuestra unicidad ni
verdad; planificación/evaluación semánticas, citas y procedencia siguen siendo
necesarias. No se garantiza resolver todas las anáforas del lenguaje natural.

No cambian permisos, cuotas, plazo absoluto, modelos/prompts/muestreo, historial,
preferencias, voz, CA ni overlays. No hay inferencia adicional de reparación.

## Reproducir

```bash
PYTHONPATH=src:tests JARVIS_RESOURCE_REFERENCE_OBSERVATION=1 python3 -m unittest test_resource_reference_binding -v
PYTHONPATH=src:tests python3 -m unittest test_required_constraints test_resource_request test_indirect_resource_request test_content_neutrality test_source_obligations -v
PYTHONPATH=src:tests python3 -m unittest discover -s tests -v
git diff --check
```

Comparación aislada (dependencias de pruebas ya instaladas, datos sintéticos):

```bash
set -euo pipefail
ROOT=$PWD
umask 077
mkdir -p "$ROOT/.validation"
CHECK=$(mktemp -d "$ROOT/.validation/reference-compare.XXXXXX")
TESTS=(
  test_resource_reference_binding.ResourceReferenceApiTest.test_es_answer_local_subject_is_not_missing
  test_resource_reference_binding.ResourceReferenceApiTest.test_es_search_local_subject_is_not_missing
  test_resource_reference_binding.ResourceReferenceApiTest.test_en_answer_local_subject_is_not_missing
  test_resource_reference_binding.ResourceReferenceApiTest.test_en_search_local_subject_is_not_missing
)
for SHA in 44164a77d304a9ec42d58d506352f8cd964650ea 87ded26bf861e026a6c411c1655ace63325d7210; do
  mkdir "$CHECK/$SHA"
  git archive "$SHA" src config deploy tests | tar -x -C "$CHECK/$SHA"
  cp tests/test_resource_reference_binding.py "$CHECK/$SHA/tests/"
  CODE=0
  (cd "$CHECK/$SHA" && PYTHONPATH=src:tests JARVIS_RESOURCE_REFERENCE_OBSERVATION=1 python3 -m unittest "${TESTS[@]}" -v) > "$CHECK/$SHA.log" 2>&1 || CODE=$?
  printf '%s exit=%s\n' "$SHA" "$CODE"
done
# Esperado:44164a7 exit0;87ded26 exit1 con4 fallos, no error de transporte.
```

## Límites y actualización

Estas comprobaciones son de contrato y API controlada: no se presentan como
GGUF, motores externos ni validación física del i7. Los informes GGUF anteriores
conservan sus SHA y no certifican esta revisión. Los tres fallos de reconocimiento
aportados sobre44164a7 siguen registrados aparte y pendientes de reproducir;
no se cambia reconocimiento ni se relajan sus aserciones para aprobar esto.
Tampoco se atribuye una causa a los abortos HTTP Windows históricos.

Actualización/restauración: [guía de restricciones](resource-query-constraints.md)
y [guía física única](web-physical-validation.md), conservando tmux, sudo,
--env-file .env.local,12 overlays reales en orden, HTTPS/CA y respaldo de estado/
registro e imágenes. Desde una instalación contrastada en87ded26, sólo requiere
construir/recrear web; usar sus mismos guardas de configuración y recuperar con
start tools/SearXNG detenidos por el respaldo. No reconstruir runtime/modelos ni
restaurar SQLite vieja sobre mensajes nuevos. No se ha ejecutado en el i7.

En la shell de esa guía y después de respaldo, checkout y comparación de
configuración/entorno, sustituir sólo sus comandos build/up por:

```bash
test "$BASE" = 87ded26bf861e026a6c411c1655ace63325d7210
test "$(git rev-parse HEAD)" = "$TARGET"
git diff --exit-code "$BASE" "$TARGET" -- 'docker-compose*.yml' deploy config src/jarvis/models src/jarvis/recognition
"${DC[@]}" config --quiet
"${DC[@]}" build jarvis-web
"${DC[@]}" start jarvis-tools searxng
"${DC[@]}" up -d --no-build --no-deps --force-recreate jarvis-web
curl --fail --cacert "$CA" https://jarvis.home/ready
```
