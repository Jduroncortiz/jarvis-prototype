# Restricciones de consultas de recursos

Seguimiento de #63, misma rama, sobre 44164a77d304a9ec42d58d506352f8cd964650ea.
#61/#62 intactos. Sin merge, cierres ni despliegue remoto.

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
