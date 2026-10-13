# Propuesta: busqueda web general

Propuesta historica. Implementacion posterior en [Internet B](internet-search.md),
con digest fijado y broker cancelable; Docker/i7 siguen pendientes. Fecha de revision:
13 de octubre de2026. No sustituye Wikipedia silenciosamente. Inferencia sigue
local/CPU; buscar en internet envia la consulta actual a servicios externos,
no es inferencia en nube. No enviar cookies de Jarvis, identidad ni historial.

## Eleccion propuesta

SearXNG autohospedado como metabusqueda, optativo y separado del modelo. No
construye un indice propio: agrega motores configurados. Su API acepta /search
y JSON si el operador habilita ese formato; si falta puede devolver403. No usar
instancias publicas arbitrarias ni depender de sus cuotas/configuracion.
[API oficial](https://docs.searxng.org/dev/search_api).

Wikipedia se conserva como motor enciclopedico explicito. DuckDuckGo HTML
actual evita un servicio adicional, pero su scraping sigue siendo fragil.
SearXNG tampoco elimina CAPTCHA, bloqueos o cambios de los motores; agrega
adaptadores y mantenimiento, no una garantia de resultados. Piloto con motores
generales DuckDuckGo y Bing, sin activar versiones API de pago, claves o motores
locales. Auditar nombres y funcionamiento en la revision elegida, y desactivar
un motor si exige pago o no cumple politica; sin bypass ni fallback oculto.
[DuckDuckGo](https://docs.searxng.org/dev/engines/online/duckduckgo.html),
[Bing](https://docs.searxng.org/dev/engines/online/bing.html).

## Requisitos reales y presupuesto

Requiere Docker/Podman operativo, imagen Linux amd64, configuracion persistente,
DNS, salida HTTPS y certificados CA para los motores. La plantilla oficial
actual anade Valkey y publica core por defecto: NO copiarla tal cual a Jarvis.
No incorpora un modelo/GPU. Antes de implementar fijar revision, tag y DIGEST
de SearXNG y Valkey, auditar usuario/entrypoint y dependencias nativas de la
imagen; no usar latest ni inventar digest. La receta oficial es referencia, no
configuracion reproducible aceptada de este proyecto.
[Instalacion oficial](https://docs.searxng.org/admin/installation-docker.html),
[Compose oficial revisado](https://github.com/searxng/searxng/blob/master/container/docker-compose.yml).

Valkey tiene usos compartidos de estado en SearXNG; el limiter lo necesita.
Proponer Valkey dedicado, sin puertos/egress y datos temporales, no reutilizar
SQLite de usuarios. Revisar limiter para cliente interno tools: no aceptar
cabeceras X-Forwarded-For del usuario ni fingir usuarios diferentes para eludir
limites. Un 403 del limiter debe quedar como fallo observable, no como lectura.
[Valkey](https://docs.searxng.org/admin/settings/settings_valkey.html),
[Limiter](https://docs.searxng.org/admin/searx.limiter.html).

Los documentos revisados NO establecen un minimo universal de RAM/CPU para este
equipo. Presupuesto de experimento, NO medida ni requisito oficial: core512 MiB,
Valkey64 MiB, hasta0,5 CPU core y0,1 CPU Valkey, un worker y una consulta Jarvis
activa. Reservar hasta2 GiB para imagenes/cache, fuera del SSD si procede.
Si no basta, no elevar limites automaticamente: medir y revisar antes de aceptar.
Sumar consumo al runtime6144 MiB, web256, tools128 e ingress64 y al SO; tener
16 GiB no demuestra ausencia de swap/OOM ni latencia aceptable.

En el i7-3770 comprobar arranque de TODOS los binarios nativos de la imagen
(incluidas bibliotecas HTTP/TLS y servidor), sin asumir AVX2/FMA/BMI2. Los flags
fisicos SSE4.1/SSE4.2/AVX/F16C no validan esa imagen. Sin acceso Docker funcional
del agente ni prueba i7, compatibilidad, memoria y rendimiento quedan pendientes.

## Red y contrato propuestos

Interfaz -> coordinador autenticado -> tools -> SearXNG para buscar.
Tools -> Fetcher existente para LEER los enlaces seleccionados. Modelo recibe
solo extractos delimitados como datos no confiables; nunca gobierna estados ni
elige ejecuciones ilimitadas. Fuentes/estado permanecen ligados a request_id y
conversacion/propietario. Admin no recibe acceso a fuentes/contenido ajenos.

Nuevo overlay optativo, sin tocar los overlays LAN/HTTPS existentes:
- tools y SearXNG comparten una red search-internal, internal:true.
- Solo SearXNG tiene ademas search-egress; Valkey solo una red cache interna.
- Web/runtime NO se unen a esas redes ni obtienen salida internet; ningun puerto
  nuevo en host, sin privileged, host networking ni socket Docker.
- Endpoint de busqueda fijado por operador a searxng:8080/search; cliente dedicado,
  sin redirects y con limites de cuerpo/deadline. NO permitir URLs de backend
  provenientes de usuario/modelo, ni excepcion global a SSRF para redes privadas.
- La lectura de resultados conserva DNS pinning, revalidacion de TODOS los
  destinos/redirects, TLS, bloqueo LAN/metadata y deadline absoluto del Fetcher.
- Dos motores expresamente permitidos; sin engines offline/SQL/command/local.
  No forwarding de cookies/cabeceras ni parametros arbitrarios de la consulta.
  Auditar tambien egress del propio SearXNG: sus motores no usan nuestro Fetcher.
  Firewall/ACL de salida y prueba de destinos LAN/metadata son criterio necesario,
  no inferir aislamiento solo por redes Compose. No dar privilegios a Jarvis
  para configurar el firewall; es trabajo del operador.

Configuracion de piloto propuesta: keep_only de esos dos motores, formatos JSON,
idioma es, sin autocompletado, imagenes/proxy/favicons ni metricas publicas;
secret_key propio fuera de Git, debug y access logs de consultas desactivados.
No almacenar consultas/respuestas en cache compartida entre usuarios.
La semantica de keep_only esta documentada:
[settings](https://docs.searxng.org/admin/settings/settings.html).

Timeout de motor propuesto3 s, maximo5 s, pool reducido y cero reintentos;
configurar parametros efectivos de la revision seleccionada. La documentacion
de outgoing incluye timeout/maximo, pool y verificacion TLS; esos timeouts NO
sustituyen un deadline total del cliente Jarvis.
[Outgoing](https://docs.searxng.org/admin/settings/settings_outgoing.html).

Mantener presupuesto global20 s: hasta6 s busqueda y restante para maximo dos
lecturas (maximo tres candidatos), sin ampliarlo segun lo que diga el modelo.
JSON de resultados <=64 KiB y tipos/campos/URLs validados. Registrar resultados
parciales/errores por motor; resultado vacio no significa que la pagina no exista.
Sin contenido realmente leido: fallo explicito, sin inventar citas ni precios.
Timeout/cancel cierra sockets locales y libera slot; SearXNG debe cesar sus
trabajos dentro de su plazo tambien (probarlo; cortar socket no prueba cancelacion).

## Buscar, leer y precios

Buscar devuelve enlaces y snippets; no implica haber visitado la pagina ni que
un snippet este actualizado. Leer devuelve contenido obtenido, URL final, metodo
y fecha/hora; no certifica la verdad, integridad o frescura de toda la pagina.
Estos son contratos distintos; una respuesta generada por un LLM no es evidencia.

El lector actual no ejecuta JavaScript, inicia sesion ni interactua con reservas.
SearXNG no lo transforma en un proveedor de inventario de vuelos. Por tanto,
buscar una aerolinea NO permite prometer tarifas verificadas: snippets,
articulos, precios desde, cache o texto generado no demuestran un precio final.

Obtener un precio dinamico requeriria una fuente capaz y autorizada, con ruta,
fechas, pasajeros, moneda, tasas/extras, disponibilidad, timestamp y condiciones
exactas, y una respuesta real de esa fuente. No hay ese conector en Jarvis y NO
se propone anadirlo aqui. Si no existe una fuente gratuita adecuada, informar
limitacion y ofrecer enlaces para comprobacion manual; no introducir pagos,
scraping con evasion, credenciales de navegador ni un supuesto precio verificado.
No acceder al historial del navegador; ni SearXNG ni el modelo lo necesitan.

## Aceptacion antes de implementar/desplegar

1. Aprobar topologia/presupuesto; fijar imagenes/revisiones/digests y auditar
   entrypoints nativos/CPU y secretos. Nunca reutilizar clave runtime o sesiones.
2. Fixtures de API JSON valida/403/CAPTCHA/vacia/parcial/timeout; URLs privadas,
   redirects, JSON excesivo y operadores de motor no autorizados rechazados.
3. Dos usuarios: API/SSE/cancel y fuentes propios; ninguna cookie/identidad,
   historial o prompt completo en motores, cache o logs. Modelo no llama tools.
4. Pruebas fisicas de firewall/egress desde tools y SearXNG; web/runtime sin
   internet y servicios sin puertos LAN. Abort y recuperacion sin workers huerfanos.
5. Fijar ANTES una bateria de veinte consultas web nuevas: ocho generales en
   espanol, cuatro oficiales/tecnicas, cuatro fallos/SSRF y cuatro precios
   dinamicos sin fuente (deben informar no verificado). No alterar los veinte
   casos/rubrica de inferencia ya existentes. Evaluar relevancia0..2, lectura
   util0..2, trazabilidad correcta si/no y ausencia de afirmacion sin evidencia.
6. i7: medir latencia de busqueda y de lectura separadas, total /api/chat/SSE,
   errores por motor, picos RSS/cgroup/swap/OOM y CPU; comparar chat con ambos
   perfiles sin search, con servicio idle y durante consultas. docker stats
   --no-stream es SOLO muestra puntual, no pico. TTFT runtime sigue separado.
7. Reinicio y rollback retirando overlay/motor sin perder cuentas/historial.
   Repetir tras actualizar adaptadores. Aceptar solo cuando haya evidencias,
   no por disponer de API JSON o contenedores en estado running.

Decision propuesta: piloto privado SearXNG tras validar este PR de chat. No hay
instalacion ni busqueda general real probada por el agente en esta entrega.
