# Navegación, recuperación y voz sobre #51

Base exacta `e82e5cca545f24db83d7165e0262ab78c35d4418`. Tres PR nuevos
encadenados, en borrador; #51 permanece intacto. Sin despliegue remoto.

## Evidencia y límites

El usuario aporta captura Android y MHT privados: controles Nueva tarea/Eliminar
deshabilitados, turno 137/138 pendiente en planning y mensaje de aborto sin
motivo. No se publican captura, MHT ni historial. Esto no identifica por sí
solo qué timer abortó, ni demuestra una negativa del modelo o fallo de red.

Causas comprobadas en la base: list() ignora selección con busy mientras el
listener móvil cierra el panel. Delete y New se bloquean con cualquier trabajo;
el servidor impide borrar incluso otro historial por el slot global. El borrado
cancela toda la voz/reconocimiento del propietario antes de saber si tendrá
éxito. El lector SSE comparte live/active/turns con la vista consultada. Voz
continua cancela active global al parar y espera submission al cambiar de vista.

El cliente GET tiene timeout 8 s sin razón explícita; send tiene watchdog
independiente y cancela tras un corte. El generador HTTP y la ejecución están
acoplados: cerrar el stream puede cancelar el trabajo. Se reproducirán timers,
cortes y lecturas durante carga antes de atribuirles el incidente privado.

VAD existente: Silero local fijado, frames secuenciales, final por VAD. Se anuncia
listening antes de obtener getUserMedia; el silencio pausa a los 20 s. Cada
respuesta espera generación completa antes de TTS. No se deduce qué fase
domina en el i7; mediciones controladas y de hardware real se separan.

## Diseño previo por alcance

A: separar vista consultada, edición y ejecución. Identidad de envío capturada
por conversación; un stream apartado no escribe en otra vista. Selección cierra
panel solo tras éxito; cancelación/borrado por identidad, esperando terminal.
Borrado inactivo no consume el slot de inferencia ni cancela otros servicios.

B: ejecución acotada independiente del suscriptor HTTP, persistencia existente
como autoridad, sin reenvío automático incierto. Errores de transporte con
motivo/tiempos estructurados sin contenido. Recuperación por conversación y
submission/request ID, estado rápido durante inferencia, cancelación utilizable.
No ampliar globalmente timeouts ni modificar Origin/CSRF.

C: conservar VAD/FSM, distinguir inicializando/captura preparada y mantener
escucha silenciosa hasta límite de sesión explícito. Medir fases primero.
Lectura progresiva solo de segmentos lingüísticos completos de mensajes
persistidos y autorizados; cola acotada, orden, deduplicación y cancelación.
Sin leer diagnósticos, aceptar texto arbitrario del cliente, alterar modelos
o recortar respuestas. CPU i7 sin AVX2/FMA; no tocar compilación/artefactos.

La aceptación real requiere Android, micrófono humano, ambos GGUF y Piper/Whisper
en el i7. Fixtures, VAD real y métricas locales no equivalen a fluidez física.
