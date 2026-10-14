# Continuidad y voz: diseno previo

La correccion del nucleo permanece en #37; la persistencia, idempotencia e
interfaz en #38. Voz sera una rama dependiente de la integracion corregida.
Sin merge, cierres ni cambios en cuentas, modelos, secretos u overlays.

## Tarea, no ultimo resultado

Registro privado por conversacion, versionado y transaccional: necesidad,
entidades, restricciones temporales, argumentos resueltos, aclaracion pendiente
y vigencia. No es historial ni una instruccion privilegiada. Caduca a los
30 minutos y tras cuatro turnos sin renovacion. Una nueva necesidad sustituye
la anterior; una referencia ambigua pide aclaracion. No se reconstruye de una
prevision antigua ni se usa contenido de otras conversaciones.

El plan rapido independiente sigue disponible. Si hay contexto y no basta una
operacion completa e inequivoca, el proveedor propone una relacion de tarea y
argumentos JSON. No necesita tool calling. El coordinador valida la propuesta,
las capacidades, URLs y permisos antes de ejecutar. Esta inferencia consume el
mismo presupuesto que planificacion, revision y respuesta: coste adicional
real en el i7, no una promesa de calidad o latencia. La necesidad original no
cambia al revisar la hipotesis de intencion. Un fallo meteorologico recuperable
puede revisar argumentos; una pagina no sustituye datos de prevision.

## Envios y presentacion

Clave de envio aleatoria, acotada por propietario y conversacion, registrada
atomicamente con ambos mensajes. Un reintento recupera el turno existente,
incluidos parciales/cancelaciones, sin repetir herramientas ni inferencia. La
misma clave con otro contenido se rechaza; el mismo texto con otra clave es un
turno legitimo. El navegador conserva solo identificacion de envio pendiente,
no credenciales ni historial. Doble clic, perdida del ACK y recarga se prueban
con transporte controlado; no atribuimos los duplicados de una captura no
inspeccionada a una causa demostrada.

## Voz independiente

Un contrato TTS separado recibe exclusivamente respuestas guardadas y
autorizadas por propietario. Motor y voz se instalan explicitamente y se
verifican antes de sintetizar, nunca se descargan en una peticion. Concurrencia,
tiempo, salida y cancelacion limitados; no bloquea ni modifica el texto. Audio
completo reproducido por el navegador, sin microfono ni servicios de nube.
Evaluacion equivalente Piper/Kokoro y aceptacion humana/fisica separadas de
tests simulados. No se confirma AVX, naturalidad ni competencia con 4B por
leer flags o por ejecutar en otro equipo.
