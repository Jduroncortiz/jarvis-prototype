# Cometido del turno, procedencia y recuperación

Corrección en #58 sobre 88cdb98547243a52b17d73485496c48ff7ff2a29, propagada a #59.
UI en otro PR sobre la integración. Todos en borrador; sin merge, cierres o SSH
remoto del agente. Cuentas, historial, modelos, voz y overlays se conservan.

## Evidencia privada y límites

Se leyeron tres MHT autorizados, sin copiarlos a Git ni ejecutar sus scripts.
Dos capturas en modo Voz contienen turnos en el DOM con visual-height de unos
632 px; la tercera, en Texto, recupera ocho mensajes y unos 680 px. El DOM no
certifica visibilidad real ni el SHA instalado. No prueba eliminación de mensajes.
La lectura MIME con fallback UTF-8 no muestra caracteres de reemplazo; la ausencia
de charset MIME no se atribuye a corrupción del texto original de Jarvis.

Identificación y enlace aparecen como no_query/conversation_followup, queries=0.
Un fallo del cliente a 38545 ms y total_seconds del servidor 103,4651 son relojes
y fases diferentes: no demuestran qué componente cortó ni que muriera el worker.
No hay audio o confianza STT suficientes para atribuir la ambigüedad al micrófono,
Whisper, usuario o modelo. MHT y JSON originales permanecen privados e intactos.

## Contrato acotado

- RequestFrame separa instrucciones de datos delimitados: dos puntos tras una
  operación de transformación/lectura, comillas, código y bloque citado. No cambia
  el texto guardado/entregado al modelo. URLs e instrucciones dentro de esos datos
  no son destinos autorizados ni consultas. La instrucción exterior posterior a
  una cita sigue vigente. No pretende interpretar universalmente prosa sin límites.
- Creación, lectura en voz alta, texto proporcionado e historial propio no son
  fuentes externas. «Read me a bedtime story» y transformación de texto dado no
  requieren internet. Una obligación de documentación primaria exterior persiste
  aunque el proveedor proponga answer. No hay filtros temáticos ni excepciones
  por canción, lugar o formulación; se usan operaciones, límites de datos y permisos.
- El atajo sigue para escritura explícita, cambios de estilo, agradecimiento y
  continuación autenticada de un parcial. Un turno desconocido ya no hereda
  conversation_followup para siempre. Vuelve al planificador portable con hasta
  cuatro turnos propios, TTL 30 minutos y el presupuesto de contexto existente.
  La respuesta anterior se etiqueta assistant_unverified (600 caracteres máximo),
  nunca sustituye las instrucciones del usuario ni se trata como hecho.
- Navegación permitida/solicitud explícita se guardan aparte de consultas/pasos
  realmente ejecutados. Texto y voz usan el mismo endpoint/booleano. Una petición
  de recurso externo exige procedencia: answer sin evidencia no inventa un vídeo.
  El contrato pide aclarar una referencia materialmente ambigua o verificarla;
  no impone confirmación en todos los turnos ni garantiza acierto de un GGUF.
- Las URLs del texto del modelo se anotan sin reescribirlo: model_url,
  generated_search, found_url, read_url, assessed_source. Ningún nivel equivale a
  verificación independiente. Encontrar no es leer, seleccionar no prueba verdad
  y HTTP 200 no prueba pertinencia. Una búsqueda generada no es un vídeo localizado.
  La anotación no hace solicitudes ni autoriza destinos del modelo.
- La procedencia de voz opcional guarda, sólo al enviar, transcripción original y
  texto enviado/corregido en evidencia privada. Es client_reported, no audio ni
  confianza certificada STT. El identificador no permite acceder a otros resultados.
  Se valida tamaño/UUID, participa en idempotencia y no entra como autoridad en
  la planificación. Correcciones posteriores son turnos nuevos, no sobreescrituras.

## Validación y comparación

Ejemplos ES/EN sintéticos públicos; API HTTP con autenticación/CSRF, SQLite,
aislamiento por propietario, selección de herramientas y enlaces controlados.
No usar una puntuación o fixture como prueba de identificación real. Se probará
la integración completa sin cambiar los tests de Origin/CSRF ni aceptar WinError
10053 como un rechazo HTTP correcto. Los resultados se publican en los PR.

Regresión focalizada del núcleo: 46 pruebas correctas en 32,698 s con
`PYTHONPATH=src:tests python3 -m unittest test_turn_request_contract test_current_turn test_source_obligations test_conversation_completion -q`.
En Windows, PYTHONPATH usa `src;tests`. Incluye siete casos nuevos de contrato/API,
las restricciones propias tras recarga y la continuación de parciales. Un ensayo
anterior detectó la pérdida del atajo de edición de restricciones/detalle: se
corrigió sin recuperar el atajo indiscriminado conversation_followup. La suite
integrada y los abortos Windows se registran separadamente, no se deducen de este
resultado. No se han ejecutado ambos GGUF ni Piper reales para esta corrección.

El primer ensayo integrado recorrió 475 pruebas en 395,663 s: 472 correctas,
un fallo, un error y una omitida. El fallo de caducidad mostraba dos inferencias
en vez de una: no se debe reconstruir contexto cuando existe una tarea caducada.
Corregido el sembrado y repetidas 47 focalizadas, incluida esa regresión heredada:
correctas en 34,959 s. Se conserva el resultado fallido, no se cambia su expectativa.
El error fue WinError 10053 al esperar **HTTP 503** en
`test_multiuser.MigrationTest.test_unmigrated_http_is_unavailable_without_mutating_history`
(`test_multiuser.py:353 → HTTPConnection.getresponse → _read_status → socket.recv_into`).
Es un aborto HTTP Windows adicional a los 403/Origin documentados anteriormente;
no prueba un fallo de migración, ni cuenta como rechazo HTTP correcto. No se relajan
autenticación, Origin o CSRF. La siguiente suite completa se informa por separado.

La UI debe verificar rectángulos, hit testing y altura del historial, además del
DOM, durante selección, Texto/Voz, viewport, segundo plano, recarga y atrás/adelante.
Conservar instantánea válida, ignorar respuestas antiguas por identidad y recuperar
el turno sin reenviarlo. No reproducir audio de otra conversación ni reactivar
micrófono automáticamente al volver. El alcance visual se publica separado.

La guía física única conserva sudo, --env-file .env.local y el orden de los 12
overlays. Baseline y posterior usan una sesión del runner por tanda y el mismo
readiness-wait, con ambos perfiles/auto/manual 192. Mantener errores, esperas,
consultas, tokens y latencias por fase; no atribuir simulaciones a GGUF/i7.
