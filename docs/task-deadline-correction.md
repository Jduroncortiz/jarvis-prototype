# Plazo de petición y tarea

Corrección de #43, misma rama `codex/clarification-progress`, desde
`47ad6110cb9df83f08b5dbe7971e1cc5958bc7d6`. En borrador, sin merge ni cierres.
No cambia cuentas, historial, preferencias, modelos, voz, secretos u overlays.

## Reproducción y contrato

Proveedor controlado, pregunta inocua y reloj monotónico simulado: progreso
anterior 237 s, petición actual 120 s y decisión válida `replace/answer`.
Antes del arreglo, el ID cambia pero el deadline efectivo queda en 1003 en vez
de 1120 (reloj inicial 1000). No es una negativa del GGUF ni un problema lingüístico.
También falla una decisión que tarda 5 s: vence el recorte anterior antes de
poder reconocer que es otra tarea. La reproducción precedió a editar producción.

Ahora `Budget.request_deadline` conserva el techo absoluto de la petición;
`Budget.deadline` se deriva del progreso actualmente vinculado. `Sessions.stream`
lo vuelve a calcular desde aquel techo, no desde el mínimo de estados anteriores.
Cambiar de tarea nunca crea otros 120 s. Si la clasificación tarda 119 s, a la
generación sólo le queda 1 s. Si llega después del plazo, no se acepta `replace`.

Una única clasificación de contexto, mientras aún no se conoce la relación,
usa el plazo de la petición actual. No hay una inferencia adicional para comparar
tareas. Se reserva/persiste el coste provisional y se mantienen cuotas de
inferencias, cancelación y protección contra repeticiones. Con `replace` válido,
la nueva tarea asume el tiempo de clasificación del turno actual y sus llamadas;
no los 237 s anteriores. Con `continue`, se aplica inmediatamente el consumo
anterior: si la clasificación lo agotó, no comienza generación ni herramientas.
El tiempo real de esa clasificación queda contabilizado aunque supere el saldo
viejo; no se oculta ni se devuelve. Ante un apagado durante la inferencia se
reserva conservadoramente el plazo de esa operación, no sólo los tres segundos.

Una tarea ya agotada al entrar o un reintento repetido demostrado siguen
deteniéndose antes de inferir. «Nueva tarea» explícita permite comenzar otra,
sin borrar historial. No cambian los límites por defecto ni el plazo máximo 120 s.
Esto corrige un deadline heredado; no demuestra que el modelo reconozca siempre
un cambio de tema. Ese fallo semántico sigue siendo una aceptación distinta.

El diagnóstico privado añade `generation_budget.timeout_seconds` y
`request_remaining_seconds`: son el presupuesto enviado en `ModelRequest` y
el saldo de la petición original. No son latencias ni logs de prompts/respuestas.

## Regresiones

`tests/test_task_deadlines.py` cubre resolver y flujo completo de sesiones con
SQLite/cuentas temporales, sin red externa ni modelos reales:

- 237 s previos y `replace`: techo 1120, ID nuevo y coste anterior descartado.
- Clasificador/tokenizador lentos: respetan el techo actual; generación recibe
  115 s tras cinco segundos de trabajo, no tres ni otros 120.
- `continue`: misma identidad, consumos/cuotas anteriores; sólo dos segundos de
  generación tras un segundo de clasificación. Si consume cinco, parada explícita.
- Fin del plazo original: clasificación tardía rechazada y generación interrumpida
  aun después de `replace`. Cancelación conserva la nueva identidad y consumos.
- Recarga SQLite conserva tiempo/llamadas; nueva tarea explícita no hereda saldo.
- Reserva conservadora y diagnóstico del timeout efectivo de generación.

```powershell
$env:PYTHONPATH='src;tests'
$env:PYTHONUTF8='1'
python -m unittest test_task_deadlines test_clarification_progress test_adaptive_core -v
python -m unittest discover -s tests -v
python scripts/probe_http_rejection.py --attempts 12 --output .validation/http-rejection.json
git diff --check
```

```bash
bash scripts/validate_linux.sh
```

Los segundos del reloj simulado prueban presupuestos, no rendimiento CPU.

## Resultados locales

Núcleo y arnés: `6252808ec94e5d394da2be7f3940e5c3c815492d`; la publicación
posterior añade sólo documentación y evidencia. No cambian artefactos ni código
de modelos entre estas comprobaciones.

- 45 regresiones focalizadas correctas, 17,060 s. Incluyen las 14 nuevas pruebas
  de deadline y las regresiones previas del control de bucles.
- Windows/Python 3.13: 343 pruebas unitarias correctas, 180,909 s.
- Ubuntu 24.04 WSL/Python 3.12: 343 ejecutadas, 336 correctas y siete omitidas,
  162,828 s. Las omisiones requieren CLI Docker Compose ausente en WSL.
- Ambos conjuntos Compose: `config --quiet` correcto; diff completo correcto.
  No hay daemon Docker: build, arranque, salud y chat de imágenes pendientes.
- Diagnóstico HTTP independiente sobre ese SHA: 72 intentos, 48 respuestas403,
  24 abortos10053, cero lecturas de cuerpo, worker finalizado. **No hay
  aceptación global en verde:** el probe conserva código de salida1.
- No se ha ejecutado esta corrección con GGUF real ni en el i7. Las mediciones
  anteriores del4B no se reutilizan como validación del nuevo código.

[Resumen estructurado](task-deadline-evidence/checks.json) e
[informe HTTP con tracebacks](task-deadline-evidence/http-rejection-windows.json).

## Aborto HTTP Windows, separado

Se conserva el [traceback histórico](task-deadline-evidence/windows-origin-traceback.txt)
del ensayo 329 de #43. La prueba esperaba 403 al rechazar Origin, pero el cliente
recibió `ConnectionAbortedError: WinError 10053` en `getresponse()`.
No es un rechazo temático ni una inferencia; no demuestra el estado de un GGUF.

El arnés `scripts/probe_http_rejection.py` usa el handler real y cuentas
efímeras. Instrumenta únicamente el status elegido y las llamadas a `_read_json`;
no cambia Origin/CSRF ni guarda cabeceras, cookies o cuerpos. Compara el cliente
normal, un cuerpo retrasado 30 ms y una sola escritura TCP. En la primera
reproducción local y su repetición tras el commit: 72 intentos, 48 respuestas 403
y 24 abortos (todos en la variante retrasada), cero lecturas de cuerpo; el handler
eligió 403 en 72/72. Esto **no** prueba que el cliente recibiera aquellas
24 respuestas. El probe sale con código 1. El código HTTP/autenticación no tiene
cambios respecto a 47ad611; la instrumentación no es una corrección de transporte.

Hecho: el aborto se reproduce al variar la temporización del cuerpo. Hipótesis
acotada: carrera entre rechazo temprano, cierre de conexión y llegada de datos
no leídos; no se afirma diagnóstico del kernel sin captura de paquetes.
La resolución del transporte queda pendiente y separada de este arreglo.
No se drenan cuerpos no autorizados, no se relajan Origin/CSRF, no se modifican
los clientes de las pruebas para ocultarlo ni se declara aceptación por repeticiones.

## Actualización y prueba física

Usar [backup, overlays reales, actualización por SHA y restauración](clarification-progress-delivery.md#actualizar-y-restaurar-en-el-i7).
La rama sigue siendo `codex/clarification-progress`; introducir el SHA completo
publicado de esta corrección, no reutilizar 47ad611. No bootstrap ni `down -v`.
No hay cambios SQL ni de artefactos GGUF/Piper. Mantener el mismo origen y CA.
Los comandos son para el operador; el agente no accedió al i7.

Tras desplegar, comprobar hashes también de `adaptive.py`, `clarifications.py` y
`sessions.py`, `/health`, `/ready` y arranque con los overlays existentes.
Las dos validaciones Compose de la guía siguen siendo las mismas.

Primero ejecutar las regresiones controladas sobre Ubuntu con el checkout
actualizado. Eso verifica código en ese sistema, **no** inferencia ni rendimiento
del 4B. Después, en una conversación sintética propia, con ambos perfiles:

1. Continuar una tarea y comprobar que conserva ID y consumo tras recargar.
2. Pedir una nueva tarea explícita; comprobar ID nuevo, historial conservado y
   presupuesto de generación limitado por el turno actual.
3. Cerca del límite acumulado, pedir «Ahora escribe un poema breve sobre el mar».
   Si el modelo propone `replace` válido, comprobar nuevo ID y entrada privada
   `generation_budget`: saldo original menos clasificación, no el saldo viejo.
   Si propone `continue`, registrarlo como fallo semántico; no confundirlo con
   una herencia de deadline ni forzar esa respuesta por palabras clave.
4. Cancelar, recargar y volver a enviar; verificar identidad, consumo e historial
   de la tarea elegida, aislamiento por propietario y slot liberado.
5. Separar un timeout de la petición original de `task_budget` y de `length`.
   Medir latencia real de planificación, generación y HTTP aparte de su presupuesto.

Las mediciones GGUF anteriores permanecen históricas y no se atribuyen a este
código. El control del bucle, continuidad/clasificación, transporte Windows y
calidad/rendimiento 4B tienen estados de aceptación independientes. Docker e i7
de esta corrección siguen pendientes hasta ejecutar sus pruebas reales.
