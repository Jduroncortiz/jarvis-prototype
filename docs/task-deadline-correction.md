# Plazo de petición y tarea

Corrección de #43, misma rama `codex/clarification-progress`, desde
`47ad6110cb9df83f08b5dbe7971e1cc5958bc7d6`. En borrador, sin merge ni cierres.
No cambia cuentas, historial, preferencias, modelos, voz, secretos u overlays.

## Reproducción y contrato

Proveedor controlado, pregunta inocua y reloj monotónico simulado: progreso
anterior237 s, petición actual120 s y decisión válida `replace/answer`.
Antes del arreglo, el ID cambia pero el deadline efectivo queda en1003 en vez
de1120 (reloj inicial1000). No es una negativa del GGUF ni un problema lingüístico.
También falla una decisión que tarda5 s: vence el recorte anterior antes de
poder reconocer que es otra tarea. La reproducción precedió a editar producción.

Ahora `Budget.request_deadline` conserva el techo absoluto de la petición;
`Budget.deadline` se deriva del progreso actualmente vinculado. `Sessions.stream`
lo vuelve a calcular desde aquel techo, no desde el mínimo de estados anteriores.
Cambiar de tarea nunca crea otros120 s. Si la clasificación tarda119 s, a la
generación sólo le queda1 s. Si llega después del plazo, no se acepta `replace`.

Una única clasificación de contexto, mientras aún no se conoce la relación,
usa el plazo de la petición actual. No hay una inferencia adicional para comparar
tareas. Se reserva/persiste el coste provisional y se mantienen cuotas de
inferencias, cancelación y protección contra repeticiones. Con `replace` válido,
la nueva tarea asume el tiempo de clasificación del turno actual y sus llamadas;
no los237 s anteriores. Con `continue`, se aplica inmediatamente el consumo
anterior: si la clasificación lo agotó, no comienza generación ni herramientas.
El tiempo real de esa clasificación queda contabilizado aunque supere el saldo
viejo; no se oculta ni se devuelve. Ante un apagado durante la inferencia se
reserva conservadoramente el plazo de esa operación, no sólo los tres segundos.

Una tarea ya agotada al entrar o un reintento repetido demostrado siguen
deteniéndose antes de inferir. «Nueva tarea» explícita permite comenzar otra,
sin borrar historial. No cambian los límites por defecto ni el plazo máximo120 s.
Esto corrige un deadline heredado; no demuestra que el modelo reconozca siempre
un cambio de tema. Ese fallo semántico sigue siendo una aceptación distinta.

El diagnóstico privado añade `generation_budget.timeout_seconds` y
`request_remaining_seconds`: son el presupuesto enviado en `ModelRequest` y
el saldo de la petición original. No son latencias ni logs de prompts/respuestas.

## Regresiones

`tests/test_task_deadlines.py` cubre resolver y flujo completo de sesiones con
SQLite/cuentas temporales, sin red externa ni modelos reales:

-237 s previos y `replace`: techo1120, ID nuevo y coste anterior descartado.
- Clasificador/tokenizador lentos: respetan el techo actual; generación recibe
 115 s tras cinco segundos de trabajo, no tres ni otros120.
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
Resultados finales y SHA se incorporarán al terminar las comprobaciones.

## Aborto HTTP Windows, separado

Se conserva el [traceback histórico](task-deadline-evidence/windows-origin-traceback.txt)
del ensayo329 de #43. La prueba esperaba403 al rechazar Origin, pero el cliente
recibió `ConnectionAbortedError: WinError 10053` en `getresponse()`.
No es un rechazo temático ni una inferencia; no demuestra el estado de un GGUF.

El arnés `scripts/probe_http_rejection.py` usa el handler real y cuentas
efímeras. Instrumenta únicamente el status elegido y las llamadas a `_read_json`;
no cambia Origin/CSRF ni guarda cabeceras, cookies o cuerpos. Compara el cliente
normal, un cuerpo retrasado30 ms y una sola escritura TCP. En la primera
reproducción local:72 intentos,48 respuestas403 y24 abortos (todos en la variante
retrasada), cero lecturas de cuerpo; el handler eligió403 en72/72. Esto **no**
prueba que el cliente recibiera aquellas24 respuestas. El probe sale con código1.

Hecho: el aborto se reproduce al variar la temporización del cuerpo. Hipótesis
acotada: carrera entre rechazo temprano, cierre de conexión y llegada de datos
no leídos; no se afirma diagnóstico del kernel sin captura de paquetes.
La resolución del transporte queda pendiente y separada de este arreglo.
No se drenan cuerpos no autorizados, no se relajan Origin/CSRF, no se modifican
los clientes de las pruebas para ocultarlo ni se declara aceptación por repeticiones.

## Actualización y prueba física

Usar [backup, overlays reales, actualización por SHA y restauración](clarification-progress-delivery.md#actualizar-y-restaurar-en-el-i7).
La rama sigue siendo `codex/clarification-progress`; introducir el SHA completo
publicado de esta corrección, no reutilizar47ad611. No bootstrap ni `down -v`.
No hay cambios SQL ni de artefactos GGUF/Piper. Mantener el mismo origen y CA.
Los comandos son para el operador; el agente no accedió al i7.

Tras desplegar, comprobar hashes también de `adaptive.py`, `clarifications.py` y
`sessions.py`, `/health`, `/ready` y arranque con los overlays existentes.
Las dos validaciones Compose de la guía siguen siendo las mismas.

Primero ejecutar las regresiones controladas sobre Ubuntu con el checkout
actualizado. Eso verifica código en ese sistema, **no** inferencia ni rendimiento
del4B. Después, en una conversación sintética propia, con ambos perfiles:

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
calidad/rendimiento4B tienen estados de aceptación independientes. Docker e i7
de esta corrección siguen pendientes hasta ejecutar sus pruebas reales.
