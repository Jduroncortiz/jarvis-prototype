# Plan de funciones independientes del modelo

Base solicitada: #25, ff222e1b2d08788fc399031efa89060a8978421e.
El usuario confirma acceso fisico por http://jarvis.home; no es ejecucion del
agente. Preservar todos los overlays LAN externos. No merge ni cierres.

1. A: contratos/capacidades, SQLite para configuracion fuera de imagen,
   clave compartida de administracion y Origin estricto, pagina de ajustes,
   activacion serial de perfiles registrados y rollback verificado.
2. B: repositorio de conversaciones SQLite separado del coordinador,
   roles y tokenizacion en adaptador, contexto con original intacto y resumen
   extractivo trazable (sin inventar), politica de longitud, SSE, cancelacion.
3. C: herramientas HTTP en proceso/contenedor distinto con egress propio,
   busqueda gratuita y lectura acotada con DNS/redirects verificados y fuentes.

La interfaz consume contratos genericos, nunca plantillas Qwen. El adaptador
resuelve plantilla/tokenizacion/streaming y anuncia capacidades. Sin tool calling
nativo obligatorio, sin comandos del modelo, ni fallback. Red interna de web y
runtime intacta. Un solo modelo cargado y una generacion a la vez. Limites y
fallos explicitos. Config global, conversacion y despliegue distinguidas.

Pruebas: persistencia/reinicio simulado, validacion/CSRF/autorizacion, integridad
antes de cada Popen, activacion/rollback ocupado y fallido, roles/aislamiento,
conteo real simulado via HTTP, saturacion/trazabilidad, SSE/cancel/timeout,
SSRF/DNS/redirects/tamano/fuentes. Compose config y diff --check por entrega.
Guia fisica para ambos perfiles, reinicio, LAN, tokens >128, cancelacion y
recuperacion, calidad/latencia/memoria reales. Ninguna simulacion acepta el i7.
