# Procedencia de fuentes y recuperación tras timeout

PR de producción separado sobre #57 corregido (`e15c60e52971210f0f85d122dc7eb76ae635b887`).
Sin merge, cierres ni despliegue remoto. Mantiene cuentas, historial, modelos,
voz, preferencias, controles de red, permisos y los 12 overlays.

## Hechos reproducidos y corrección

Tres regresiones fallan antes del cambio: lectura fallida → answer/compose;
búsqueda explícita fallida → answer; y seguimiento de una tarea antigua con
petición de lectura. El resultado era conversación sin fuentes. Son decisiones
simuladas formalmente válidas, no pruebas de calidad del GGUF.

La obligación de consulta procede de una operación de lectura/consulta, URL u
objeto de procedencia en la solicitud del usuario, no de haber elegido search ni
del goal propuesto por el modelo. Un «busca» genérico no basta; una clasificación
errónea de texto creativo no crea una obligación de fuentes. Se persiste por tarea/propietario, conserva TTL
y se recupera también de la petición original de tareas antiguas. Una revisión
no la borra. Un bundle anterior sólo sirve si está vigente, corresponde a la URL
solicitada cuando es explícita y pasa de nuevo la evaluación. HTTP, snippet o
texto leído no equivalen a evidencia suficiente. Sin evidencia se detiene como
source_requirement_unmet y comunica la lectura no cumplida. No genera una
explicación como si hubiera leído la página. El usuario puede iniciar una nueva
tarea para una explicación general no verificada con esa fuente. Una nueva
tarea creativa no hereda esta obligación ni exige búsqueda. No hay filtros nuevos.

Se reproduce además una ventana técnica: Sessions puede producir done antes de
terminar su finally; TurnTransport seguía emitiendo heartbeats durante la limpieza.
Ahora retiene el terminal hasta agotar el generador de sesión, publica un solo
terminal y finaliza. Un fallo de cleanup no se presenta como éxito. La salida
textual/voz no se reescribe. Esto acredita el cierre de recursos del coordinador,
no que un hijo reiniciado haya terminado de cargar o validado el GGUF.

## Pruebas y límites

- 6 regresiones de procedencia correctas, 2,120 s: decisiones erróneas,
  lectura válida, SQLite/recarga por API y aislamiento (incluido administrador).
- 6 pruebas de transporte/runtime correctas, 18,731 s: un timeout HTTP se
  conserva; cleanup, active/slot liberados y siguiente turno sin reenvío.
  Generador detenido en finally durante más de un intervalo de heartbeat: no
  publica done antes de liberar y no quedan workers tras terminar.
- Pipeline LocalProvider → proxy runtime HTTP → hijo controlado: timeout,
  cancel/restart acotado, lock y active_id liberados, /ready y siguiente generación.
  Modelo/hijo controlados: no es recarga de un GGUF real.
- 27 pruebas de core/fuentes/recuperación correctas, 3,259 s (antes de añadir la
  regresión API). Suite integrada final se registra en el PR dependiente.
- La primera suite completa detectó dos regresiones conversacionales: se estaba
  interpretando cualquier acción inicial search como obligación explícita.
  Se corrigió el criterio (operación/objeto de procedencia del mensaje, no tema
  ni herramienta propuesta), sin cambiar ni eliminar esos tests heredados.
  Resultado conservado: 466 pruebas, 2 fallos, 1 omitida, 492,216 s. El sustantivo
  «documentos» dentro de una petición creativa tampoco constituye una operación
  de lectura. La suite final debe repetirse con el criterio corregido.

El informe físico de #54 muestra model_busy/unavailable posteriores; no demuestra
una fuga. No se altera el runtime ni se añaden reinicios, reenvíos o mayores
timeouts para ocultar esos rechazos. Deben observarse por separado petición
terminada, limpieza local y disponibilidad verificada del runtime, con logs sin
prompts/secretos. El coste del plan conversacional del poema sigue pendiente;
la recuperación técnica de #57 evita revisiones sólo cuando existe alternativa
autorizada. No se cuantifica una mejora del i7 a partir de mocks.

## Comparación física, actualización y restauración

Usar exclusivamente la [guía ejecutable única](web-physical-validation.md),
seleccionando la rama/SHA aprobados de este PR o de su dependiente geográfico.
Extrae el runner/corpus a directorio privado antes de tocar #54. Cuenta sintética,
una sesión persistente por tanda, auto/manual 192 y ambos perfiles. Cada tanda
nueva tiene salida propia: no modifica el JSON original ni reenvía fallos.
Readiness se espera sólo entre conversaciones, con duración/sondas separadas.

Conservar mismos 12 overlays en orden y --env-file .env.local, sudo, CA/HTTPS,
cuentas y modelos. Respaldo y rollback incluidos. Build sólo web/tools y recrear
SearXNG por la integración #55–#57; no reconstruir runtime ni activar otro perfil.
No se ha ejecutado Docker/i7 ni corpus GGUF real para esta corrección.
