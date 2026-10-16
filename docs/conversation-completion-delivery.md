# Conversación, cambio de pedido y respuestas parciales

Base exacta: `b3102c92b7918ef0ed7865a3c614d85e45c56232` (#43).
Rama: `codex/native-conversation-completion`. PR separado y en borrador;
sin merge ni cierres. No se publica el PDF ni el historial privado del operador.

## Incidente y causas separadas

Evidencia aportada por el operador del i7 sobre la base desplegada:
la primera respuesta termina en 107,11 s. La modificación posterior registra
50,74 s de clasificación, 68,55 s disponibles para generar y un timeout; su
tiempo completo de 126,23 s incluye finalización/cancelación, no es TTFT.
El siguiente pedido independiente se clasifica como `continue` en 58,95 s y
se detiene por el presupuesto acumulado de la tarea anterior (292,52 s).
No se ejecutan consultas externas. El corte observado es `timeout`, no se
atribuye a 128 tokens ni se presenta como `length`. El uso final desconocido
después del timeout sigue siendo desconocido.

## Cambio

La primera solicitud desconocida conserva la resolución adaptativa. Una vez
iniciada una conversación sin operaciones externas, sus turnos usan roles
nativos y una inferencia de contenido, sin reclasificar cada modificación.
Las búsquedas, URLs, reloj, meteorología y aclaraciones pendientes siguen sus
rutas existentes. La casilla de navegación es permiso, no obligación de enviar
una conversación privada a un buscador.

El carril conversacional conserva el plazo absoluto de cada petición (máximo
120 s) y los límites de tokens/contexto/preferencias. No hereda los 240 s de
una tarea de herramientas ni crea inferencias o reintentos automáticos para
escapar de un bloqueo. La selección procede de mensajes y evidencia propios,
no de un nombre de modelo ni de un catálogo de preguntas por tema.

Los pedidos explícitos independientes con marcador de discurso, como «Ahora
escribe ...», abren un nuevo ámbito de contexto. El ID del mensaje inicial se
conserva en evidencia privada para los turnos siguientes, sin borrar historial.
Referencias como «otra versión», «lo anterior» o «eso» conservan el contexto.
Las cuotas persistentes y preguntas repetidas de un flujo pendiente no cambian.

La ruta es una heurística de actos de habla, no comprensión semántica universal:
una primera solicitud desconocida puede pagar aún una clasificación; una
búsqueda implícita no reconocida durante una conversación puede necesitar un
pedido explícito de consulta. Los errores lingüísticos del GGUF no se reparan
recortando o sustituyendo respuestas. El prompt común recuerda priorizar el
pedido actual y entregar solo las modificaciones solicitadas; su cumplimiento
real necesita ensayo con cada GGUF. No hay ajustes específicos para un perfil.

## Cortes y recuperación

Un timeout con contenido real conserva su motivo `timeout`, el parcial original
y el estado «Plazo agotado; parcial conservado». No se llama «Error de
coordinación» ni «Resuelto». `length` sigue indicando el límite de tokens.
El botón «Continuar desde el corte» permite una petición explícita nueva para
la última respuesta propia parcial, tras timeout o length, incluso al recargar.
No se ofrece para un prefijo vacío, cancelación voluntaria ni texto de usuario.
El servidor valida propietario, sesión, origen, CSRF, estado e idempotencia.
Cada continuación tiene su propio plazo; no hay un bucle automático sin límite.

Si el runtime todavía se recupera, la continuación falla antes de insertar otro
turno: el parcial y su botón siguen disponibles. Una continuación no garantiza
que el GGUF no repita texto; conserva el original y añade un turno distinto.
No se suben indiscriminadamente timeouts ni max_tokens, no se inventa un cierre
de frase y no se ocultan truncamientos. Textos arbitrariamente largos pueden
necesitar continuación o no caber en el contexto de 2048 tokens.

## Verificación reproducible

```bash
PYTHONPATH=src:tests python3 -m unittest test_conversation_completion -v
PYTHONPATH=src python3 -m unittest discover -s tests -q
node tests/browser/completion_states.cjs
git diff --check
```

Las pruebas nuevas usan SQLite/cuentas temporales, proveedor controlado y reloj
simulado. Cubren cuatro turnos de 75 s sintéticos (más de 240 s en conjunto),
cambio explícito de contexto, generación única por seguimiento, cuotas antiguas,
timeout/length, recarga, recuperación pendiente, continuación propia, rechazo a
otro usuario/admin, CSRF/Origin e idempotencia. No son medidas de CPU ni GGUF.

Se conservan las regresiones de herramientas, SSRF, evidencia y presupuestos.
Las pruebas de ámbito adaptativo usan una aclaración realmente pendiente;
las de conversación verifican roles/instrucciones nativos en vez de exigir
un JSON de planificación que ya no se necesita para ese seguimiento.
El ensayo Node ejecuta los handlers reales de la página y comprueba sintaxis,
etiquetas y botón en cuatro estados; no equivale a QA visual escritorio/móvil.

No hay Docker ejecutable, Chromium instalado ni GGUF disponible en este entorno.
No se ejecutó Windows. El aborto HTTP Windows documentado en #43 permanece
abierto. Los resultados reales del i7 o del i9 anteriores no validan este SHA.
Los resultados de la suite local se registran en la descripción del PR.

Resultado de este código en Linux/Python 3.12: 352 pruebas ejecutadas en
112,436 s, 345 correctas y siete omitidas por CLI Compose ausente. Las nueve
regresiones nuevas pasan también aisladas. Sintaxis de scripts de página y
cuatro estados UI correctos en Node; `git diff --check` correcto. Los archivos
Compose no cambian; no se ha repetido su validación con un cliente inexistente.

## Actualización física y restauración

Usar el procedimiento de [respaldo y overlays reales de #43](clarification-progress-delivery.md#actualizar-y-restaurar-en-el-i7),
cambiando explícitamente la rama por `codex/native-conversation-completion`
y usando el SHA completo publicado de este PR. La base instalada esperada es
`b3102c92b7918ef0ed7865a3c614d85e45c56232`. Conservar los nueve archivos Compose
del contenedor real, `.env.local`, origen, modelos, voces, secretos y estado.
Construir `jarvis-web` y `llama-runtime` antes de detener; respaldar estado con
sus escritores parados y recrear con las imágenes nuevas. No bootstrap ni
`down -v`. No se modifica el esquema SQL: la propiedad `continuable` se deriva
al leer; el ámbito de conversación es evidencia JSON aditiva.

Comprobar SHA y hashes de `sessions.py`, `conversation_flow.py`, `conversations.py`,
`models/local.py` y `interfaces/chat_page.py` en host y contenedores, y `/ready`.
En el navegador hacer recarga completa. Probar, uno a uno:
receta vegetariana para dos sin frutos secos en tres pasos; solo cantidades
para cuatro; poema de dos versos sobre el mar; agradecimiento. Registrar llamadas
por fase, timeout realmente enviado, uso real si existe, contexto y motivo de fin.
Probar continuación tras un corte, recarga y otra cuenta; escuchar una respuesta
propia. No provocar timeouts modificando el timeout global de otros usuarios.

Repetir con ambos perfiles, separando primero las regresiones controladas del
ensayo GGUF. Medir planificación, contenido, TTFT y petición HTTP por separado.
No declarar aceptación por tener HTTP 200 o JSON válido. Si falla calidad o
rendimiento, conservar el diagnóstico privado y no publicar la transcripción.
Restaurar checkout e imágenes previos; para recuperar también el estado exacto,
detener escritores, apartar el estado nuevo y copiar el respaldo conservando
permisos. El respaldo físico de #43 aportado por el operador continúa en
`/srv/data/jarvis/backups/pr43-20261016T181836Z`; crear uno nuevo antes de esta
actualización, sin sobrescribirlo.
