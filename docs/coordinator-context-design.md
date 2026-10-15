# Contexto y suficiencia: continuación de #42

Base `f0ce1982e1b30a063018271c849bd32ae8172c0a`, misma rama y PR en borrador.
Diseño previo: sin cambios a autenticación, modelos, voz, estado u overlays.

- Generación: mensajes propios de la tarea en orden con roles originales, no
  instrucciones de usuario recodificadas en `coordinator_context`. `replace`
  comienza en el mensaje actual, nunca con el último asistente del tema anterior.
  Los IDs sólo se resuelven contra la conversación ya autorizada. La evidencia
  de herramientas permanece separada, como datos no fiables, no como permisos.
- Los asistentes respaldados por una previsión de otra fecha/lugar o caducada
  se excluyen del contexto, sin borrar el historial. Si faltan tokens se omiten
  asistentes antiguos, no restricciones literales de usuario. Si éstas y los
  datos imprescindibles no caben, error explícito bajo el mismo plazo.
- La obligación de datos se determina antes de elegir herramienta: previsión
  simple o edición de argumentos de una tarea meteorológica vigente. Un marco
  gramatical de corrección sólo cuenta si el resto es una edición de argumentos
  completa, no una nueva finalidad. No es una lista de preguntas/temas.
  `answer/compose` no puede eludir esa obligación, incluso si el modelo cambia
  su hipótesis. Se valida identidad, día local y TTL. Consulta autorizada o
  limitación explícita; nunca sustituir por cifras de la fecha anterior.
- Una ciudad/fecha en una creación no implica necesidad de consultar. Un fallo
  del routing sigue permitiendo generación conversacional cuando no existe una
  obligación independiente ni un control que la prohíba. Permisos, cancelación,
  cuotas, SSRF y presupuesto común no se recuperan cambiando de herramienta.
- Comparar formato anterior/nativo con entradas sintéticas fijadas, ambos GGUF,
  igual plantilla/muestreo/límite. Repetir corpus fallido, incluidos length y
  timeout. No seleccionar sólo planes perfectos ni aceptar stop como calidad.

Dos estados independientes: bloqueo conversacional (reproducción local y
repetición física de incidentes en i7 pendiente) y calidad/continuidad/
suficiencia/rendimiento (por caso, sin aceptación universal). La validación
física del primero no exige declarar resueltos todos los fallos del segundo.
