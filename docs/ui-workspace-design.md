# Reorganización UI sobre #50

Base exacta `cc9504de711c4f6a2655806b0ce755a41b371136`.
Solo presentación; no cambia API, coordinador, prompts, presupuestos, motores,
permisos, persistencia funcional ni despliegue. Sin migración de framework/CDN.

## Investigación previa

Hechos comprobados en código antes de editar:

* Cabecera con seis destinos; texto/voz son documentos distintos.
* `sessionReady` identifica rol después de pintar. El catálogo de idioma se
  descarga y aplica con MutationObserver; el idioma inicial usa localStorage,
  que puede corresponder a otra cuenta. Idiomas se inserta después en Cuenta.
* Modelos reconstruye artículos y operaciones con replaceChildren cada 2 s.
  Ajustes añade un enlace después de la carga y no suspende su polling al salir.
* Chat reconstruye la lista lateral en cada load; reconcile rellena opciones
  incluso si el usuario las estaba editando. Scroll se liga al documento.
* Voz añade scripts VAD/ORT incondicionalmente a su documento. El ciclo ya
  expone stop y cleanup de captura; se conservarán sus contratos.

Hipótesis a contrastar con grabación/mediciones: estos pasos explican los
saltos, pérdida de foco y destellos comunicados. No se atribuye todo salto
posible a una única causa ni se confunde carga intencionada con estabilidad.

## Diseño

Shell común renderizado por rol e idioma autenticados, antes de presentar
contenido. Sesión única en cliente y errores/reintentos locales. Conversación
con historial plegable, editor estable y modos texto/voz sin cambiar de tarea
ni duplicar historia. Recursos VAD diferidos hasta voz; salir detiene captura
y reproducción, nunca reinicia micrófono automáticamente.

Ajustes: Preferencias, Cuenta, Información; solo administradores Modelos,
Usuarios y Sistema. Formularios presentes desde el inicio, ocupación reservada
y parámetros avanzados plegados. Información es la única vista de capacidades
para usuarios, sin formularios administrativos. Modelo/biblioteca reunidos.

Rutas antiguas compatibles mediante redirecciones por rol, enlaces canónicos
y navegación normal del navegador. Datos de modelos se actualizan por clave;
formularios/foco/desplegables no se reconstruyen. Polling único, suspendido al
ocultar/salir y reconciliado al volver. Operaciones siguen en el servidor.

Se comprobarán roles/ES/EN/escritorio/móvil, lentitud/fallo parcial, formularios,
streaming/scroll, modos/micrófono, operación persistente, recarga/atrás/cuenta.
Capturas y vídeo sintéticos no equivalen a Android humano, Docker o i7.
