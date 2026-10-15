# Corrección P0 de #42

Continuación en la misma rama desde `8ee58af`. No cambia #41, pesos, plantilla,
cuentas, permisos, voz, secretos ni overlays. Diseño previo a la implementación.

- La finalidad no se infiere de ciudad/fecha. Sólo una petición meteorológica
  simple y completamente reconocida, una edición de sus argumentos o una opción
  validada de esa tarea pueden finalizar con datos. Las demás peticiones componen
  una respuesta, aunque el plan proponga `weather/data`. Sin lista de temas/ropa.
- Las citas de instrucciones proceden de mensajes propios de SQLite, con ID.
  El comienzo de tarea delimita su ámbito; `replace` inicia otro. No se usa la
  respuesta del asistente como sustituto de restricciones/negaciones del usuario.
  No se recortan silenciosamente citas necesarias para que quepan: conteo real
  de tokens, contexto protegido y error explícito si no cabe.
- Se retira la respuesta visible del JSON de planificación. Presupuesto de
  protocolo independiente del límite manual de contenido; ambos comparten
  contexto, cuotas e idéntico deadline. La respuesta usa preferencias efectivas
  y streaming normal, sin imponer universalmente dos frases. La evidencia previa
  de una pasada mezcló truncamiento y restricciones perdidas con calidad del GGUF.
  Se medirá el coste de dos pasadas; no se aumenta el plazo para aceptarlo.
- Un fallo recuperable de routing antes de ejecutar y sin petición explícita
  de herramienta puede derivar a generación normal del mismo GGUF. No se publica
  la decisión inválida ni una respuesta sustitutiva. Permisos, destinos prohibidos,
  cuotas, cancelación, plazo y opciones estructuradas pendientes no usan esa vía.
- Comparación: mismos GGUF/alias/plantilla/muestreo, entrada sintética registrada,
  generación directa y Jarvis con navegación desactivada/automática. Una negativa
  del GGUF no es un bloqueo del coordinador; CAPTCHA no es negativa del modelo;
  `length` y timeout no son éxito. Casos privados permanecen fuera del repo.
- Deadline HTTP: investigar tanto programación del watchdog como cada lectura
  del parser (incluidas líneas chunked), conservando TLS/pinning/SSRF y la cota
  existente de 0,8 s en la regresión. No ampliar tolerancia para ocultar fallos.

Aceptación: pruebas controladas del contrato y aislamiento, corpus completo de
ambos GGUF en la misma revisión (longitud auto/manual 192), incidentes de #41
comparados con generación directa, todos los fallos registrados. i7/Docker real
siguen pendientes hasta ejecutarlos. El PR permanece en borrador.
