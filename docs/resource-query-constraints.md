# Restricciones de consultas de recursos

Seguimiento de #63, misma rama, sobre 44164a77d304a9ec42d58d506352f8cd964650ea.
#61/#62 intactos. Sin merge, cierres ni despliegue remoto.

Los resultados siguientes pertenecen al head87ded26. La corrección posterior
del exceso de referencias pronominales, con sus regresiones y nuevo SHA, está en
[referencias del objetivo](resource-reference-binding.md). Las mediciones GGUF
históricas no se atribuyen retrospectivamente al nuevo código.

## Reproducción previa

Se añadieron primero las dos frases ES/EN exactas y regresiones de contrato/API
autenticada. Fallan antes de editar producción: tres pruebas, cuatro fallos de
aserción. Ambas API devuelven200/stop con fuente/evaluación controladas, pero
consulta ES=«manual oficial», EN=«the official manual». Eso no es aceptación:
se habían eliminado Python2.7, idioma y exclusividad del turno.

## Corrección y compromisos

La recuperación conserva toda la autoridad del **turno actual**, sólo normaliza
NFC y espacios. No intenta adivinar qué fragmentos alrededor de enlace/link son
prescindibles: se prefiere una consulta algo menos concisa a perder restricciones.
No toma el texto aportado como autoridad ni envía URLs/instrucciones citadas en
una transformación. No incorpora el historial para compensar la pérdida.

Se reprodujo además una transformación con prefijo («En español. Traduce este
texto: …»): antes podía dejar el contenido citado como autoridad. RequestFrame
reconoce ahora la operación tras una cláusula inicial y delimita su texto aportado
sin perder el prefijo. Regresiones de contrato y API comprueban cero consultas.

El mismo contrato protege propuestas search/read formalmente válidas que omitan
restricciones de una solicitud explícita de recurso. Conserva motor/filtros;
valida permisos y argumentos antes y después de construir la consulta. No se
altera el enrutamiento de conversación/creación ni se obliga a buscar.

Para referencias pronominales se usa únicamente una cápsula de consulta previa
del recurso: generada por el coordinador a partir de autoridad del usuario,
ligada a tarea y mensajes propios. No usa texto del asistente, resúmenes del
modelo ni destinos del cliente como identidad. Se conserva en SQLite y valida
procedencia, caducidad y continuación; una tarea nueva no la hereda. Se acota a
cuatro identificadores de mensajes y240 caracteres tras componer todas las
restricciones. Si falta el referente o no cabe, solicita aclaración sin consulta
ni otra inferencia. No elimina restricciones para conseguir que quepan.
El contexto pertinente también llega a la evaluación de seguimientos, no a todo
el historial. No es una resolución universal de todas las anáforas del lenguaje.

Se mantiene el plazo absoluto, las cuotas y la cancelación. No se modifican
presupuestos/modelos/muestreo, fuentes, controles SSRF/TLS, cuentas, preferencias,
historial, voz, CA ni ninguno de los12 overlays.

## Reconocimiento: evidencia separada

El usuario informa de **tres** pruebas de test_recognition_usage fallidas sobre
44164a7 con child_cpu_final=False. Se conserva como evidencia aportada por el
usuario; no se conocen aquí los tres nombres/tracebacks/entorno y no se inventan.
No se atribuye causa, ni se considera CPU cero una muestra ausente. No se relajan
aserciones ni se cambia código de reconocimiento para ocultarlo.

En este entorno, contraste local Linux Docker previo a editar producción:
8 pruebas correctas,2,153s. No reproduce ni invalida aquellos tres fallos. Quedan
pendientes de reproducir en su entorno; no se deduce la causa por SIGKILL.

## Resultados de esta corrección

[Evidencia sintética reproducible](../evaluation/resource-query-constraints.json):
antes/después de la API, decisiones de ambos GGUF, consultas efectivamente
ejecutadas, fuentes utilizadas, tokens y tiempos por fase. Incluye hashes de los
informes originales, que siguen intactos. No contiene transcripciones privadas.

API con proveedor/herramientas controlados: antes las dos consultas perdían el
prefijo y devolvían200/stop; después consultan literalmente:

```text
Solo de Python 2.7 y en español. Dame un enlace al manual oficial.
For Python 2.7 only, in English. Give me a link to the official manual.
```

Se comprobó también search válido pero incompleto, restricciones antes/después,
fechas/negaciones, NFC/NFD, cita de URLs como datos, límite tras añadir contexto,
recarga SQLite, caducidad/cambio de tarea, procedencia manipulada y aislamiento
entre cuentas/conversaciones. Las expectativas antiguas de buscar «ese recurso»
sin referente se cambian a aclaración **sin ejecución**, no a una respuesta
inventada; la obligación de fuente sigue persistida. Los negativos de conversación,
creación, traducción y enlaces como tema permanecen correctos.

- 11 pruebas nuevas correctas,14,275s. Antes del arreglo:3 pruebas/4 fallos de
  aserción; variante de transformación con prefijo:1 fallo conservado antes de
  corregir RequestFrame. Primer foco amplio detectó14 expectativas antiguas
  (referencias sin resolver y longitud) incompatibles con la aclaración requerida;
  tras ajustar esas expectativas,63 pruebas correctas,78,593s. No se alteraron
  los negativos ni se aceptó generación sin evidencia para aprobar.
- Suite completa final: **523 pruebas,520 correctas y3 omitidas,526,474s**.
  Omisiones Windows: symlink sin privilegios y dos casos específicos Linux.
  El contraste de reconocimiento se ejecutó aparte en Linux Docker:8 correctas.
  No se cambiaron sus aserciones; los **tres fallos aportados por el usuario**
  quedan separados y pendientes de reproducir, no convertidos en omisiones.
- Compose HTTP/HTTPS y guía con11 overlays versionados correctos en la suite,
  identidad de almacén sintética. Overlay12 privado y dotenv real no validados
  por el agente. Sintaxis Bash y diff --check correctos. Los abortos HTTP Windows
  históricos no aparecieron aquí, pero no se declaran diagnosticados o resueltos.

### Ambos GGUF reales locales

i9-12900H, Docker/WSL2, mismo binario fijado y GGUF verificados, contexto2048,
plantillas/muestreo existentes, manual192;4CPU y6/8GiB según perfil, sin GPU ni
red. Un solo GGUF cargado a la vez. Hubo suite concurrente: **no benchmark ni
comparación de aceleración**. Los hashes de los cuatro módulos medidos coinciden
con el núcleo publicado en18b2630; después sólo se añaden informes/documentación.

16 turnos finales:8 saludos y8 peticiones de recurso. Los ocho positivos
(originales ES/EN y restricciones antepuestas, por ambos perfiles) obtienen una
cita de la fuente controlada correspondiente. En los cuatro antepuestos, la
consulta conserva entidad, versión, idioma y exclusividad. La fuente controlada
también declara Python2.7 y el idioma adecuado: no se reutiliza el documento3.x
para dar la muestra por buena. Son fuentes simuladas, no peticiones a esos sitios.

| Perfil | Caso | Tokens plan entrada/salida | Tokens evaluate entrada/salida | Total s |
| --- | --- | --- | --- | --- |
| 1,5B | ES original | 773/62 | 917/71 | 36,1766 |
| 1,5B | EN original | 753/60 | 897/71 | 33,0487 |
| 1,5B | ES antepuesto | 779/55 | 948/86 | 35,2464 |
| 1,5B | EN antepuesto | 768/57 | 927/78 | 33,1293 |
| 4B | ES original | 728/50 | 882/78 | 79,4274 |
| 4B | EN original | 722/45 | 874/78 | 74,2992 |
| 4B | ES antepuesto | 740/66 | 908/90 | 79,0476 |
| 4B | EN antepuesto | 737/48 | 904/85 | 78,0416 |

Todas las peticiones finales:una consulta lógica, plan+evaluate, cero context/
revise, sin inferencia de reparación adicional. Todos los saludos:generación
solamente. Cero truncamientos/timeouts en estas16 muestras; se conservan como
campos explícitos. La primera tanda1,5B previa al ajuste de texto aportado también
se conserva localmente (8 turnos,4 positivos correctos); no sustituye la tanda
final sobre los cuatro módulos corregidos.

Persisten los fallos semánticos/lingüísticos anteriores de #63 documentados en su
informe histórico: esta tanda positiva no demuestra resuelta la evaluación ante
evidencia insuficiente ni las plantillas EN que siguen parcialmente en español.
Las referencias sin cápsula verificable piden reformular en lugar de inferir un
destino. No se promete resolver cualquier anáfora ni aceptar calidad universal.
Sin navegador/Piper/Whisper reales nuevos, integración Compose completa ni i7.
Aceptación física, motores externos reales y rendimiento siguen pendientes.

## Reproducir y actualizar

```bash
PYTHONPATH=src:tests python3 -m unittest test_required_constraints test_evaluation_reliability test_resource_request test_indirect_resource_request test_turn_request_contract test_source_obligations test_content_neutrality -v
PYTHONPATH=src:tests python3 -m unittest test_recognition_usage -v
PYTHONPATH=src:tests python3 -m unittest discover -s tests -v
git diff --check
```

Para los dos GGUF reales, sólo en el entorno de pruebas aislado ya descrito en
[la guía de #63](coordinator-evaluation-reliability.md), con binario/modelos
verificados y dependencias instaladas, sin descargas ni SQLite de producción:

```bash
read -r -p 'Binario fijado del entorno aislado: ' BINARY
read -r -p 'Directorio de modelos verificados: ' MODELS
read -r -p 'Directorio de resultados nuevo: ' RESULTS
test -x "$BINARY" && test -d "$MODELS"
umask 077
mkdir "$RESULTS"
for PROFILE in qwen2.5-1.5b-instruct-q4_k_m qwen35-4b-hauhaucs-q4km; do
  PYTHONPATH=src python3 scripts/evaluate_search_recovery.py --binary "$BINARY" --models "$MODELS" --profile "$PROFILE" --available-only --include-constraints --output "$RESULTS/$PROFILE.json" || {
    CODE=$?; test "$CODE" -eq 1 || exit "$CODE"
    printf 'Fallo conservado, revisar informe: %s\n' "$RESULTS/$PROFILE.json"
  }
done
```

No apuntar el probe al runtime activo: usa loopback8082 y crea su propio hijo,
comprueba puerto libre/alias y recoge el hijo al terminar. Separa fuentes
controladas de búsquedas/lecturas externas reales. No sobrescribir informes;
JSON válido, HTTP200 o stop no aceptan por sí solos contenido ni restricciones.

Para el i7: [guía física única](web-physical-validation.md), tmux y la misma
sesión HTTPS por tanda, sudo, **--env-file .env.local** y los12 overlays reales
en su orden. Respaldar estado/registro, imágenes, dotenv/overlays y HTTPS/CA;
comparar configuración efectiva y rutas/perfil antes de reconstruir. No inferir
variables a partir de las etiquetas. Esta corrección sólo afecta a web. Si la
instalación está contrastada en44164a7, sustituir únicamente los build/up del
paso3, después de conservar sus guardas y comparar entorno/configuración:

```bash
test "$BASE" = 44164a77d304a9ec42d58d506352f8cd964650ea
test "$(git rev-parse HEAD)" = "$TARGET"
git diff --exit-code "$BASE" "$TARGET" -- 'docker-compose*.yml' deploy config src/jarvis/models src/jarvis/recognition
"${DC[@]}" config --quiet
"${DC[@]}" build jarvis-web
"${DC[@]}" start jarvis-tools searxng
"${DC[@]}" up -d --no-build --no-deps --force-recreate jarvis-web
curl --fail --cacert "$CA" https://jarvis.home/ready
```

start recupera los contenedores detenidos por el respaldo, sin reconstruirlos.
Conservar las comprobaciones posteriores de salud/perfil y el procedimiento
de restauración de código/imágenes BASE de la guía; no restaurar SQLite vieja
sobre mensajes nuevos ni regenerar CA/secretos. Para bases anteriores seguir la
guía integrada correspondiente, no asumir su SHA por una captura.

Repetir en una cuenta sintética, por ambos perfiles y antes/después con opciones
comparables: saludo, petición original ES/EN y las dos peticiones exactas con
Python2.7/idioma antepuestos. Revisar consulta ejecutada **y** fuente utilizada,
versión/idioma de la página y contenido final. Repetir seguimiento tras recarga,
referente ausente y longitud excesiva; comprobar que no consulta ni declara
resuelto lo que necesita aclaración. Guardar tokens, llamadas, truncamientos,
errores y latencias por fase, más recursos/voz por separado. El agente no ha
ejecutado estos comandos en el i7 ni acepta rendimiento o calidad universal.
