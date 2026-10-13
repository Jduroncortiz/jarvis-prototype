# Internet B: SearXNG privado y lectura publica

Depende de #34 `codex/weather-internet-tools`, SHA
`3ebd9db2dcb5f9ce2e4b01325c6648e5f13210a1`, sobre #33.
Rama `codex/private-general-search`; PR separado en borrador, sin merge.

## Version y auditoria

SearXNG version `2026.10.13-22c64b8d3`, revision
`22c64b8d394b680c7ea96be25f36dad14126420a`, manifest linux/amd64
`sha256:70f100d04af1ac841d59ffc1b6354e9e264c161ae47d5251be4e598013386065`.
Indice upstream observado `sha256:9b61996edcc679fb6665290f95fda15389a14eda6060e41a25c63ab2758f2436`.
Se usa manifest inmutable, no latest ni instancia publica arbitraria.
Registro consultado realmente mediante buildx imagetools inspect sin daemon:
version/revision/arquitectura/UID977 y rutas verificados; recetas builder/dist,
entrypoint, esquema de settings y cliente de red leidos en ESA revision:
[fuente upstream fijada](https://github.com/searxng/searxng/tree/22c64b8d394b680c7ea96be25f36dad14126420a).
La receta instala ruedas nativas curl_cffi/Granian/lxml; amd64 NO demuestra
funcionamiento sin AVX2/FMA/BMI2. Importacion y consultas en i7 pendientes.

## Implementacion y limites

Overlay docker-compose.search.yml agregado a tools y LAN/HTTPS, sin cambiar
puertos del relay. Web/runtime solo local-only. Tools comparte search-internal
con SearXNG; este tiene search-egress, sin puertos publicados. UID977,
read-only, cap_drop ALL, no-new-privileges, 512 MiB/0.5 CPU/64 PIDs;
cache tmpfs64 MiB, tmp32 MiB. Tools192 MiB. Limites, NO mediciones.
Secreto nuevo separado de control/modelos/tools; fuera de navegador/Git/
argumentos. Wrapper lee archivo y elimina contenido de logging.

API JSON, solo DuckDuckGo/Bing gratuitos y categoria general. Sin CAPTCHA
solver, pagos, autocomplete, proxies de imagen, plugins, motores locales
ni instancias externas seleccionables. Redirecciones de motores desactivadas,
CA/TLS conservados, 0 reintentos, 3 s por motor/5 s max. Busqueda en proceso
propio acotado 5.4 s: al desconectarse tools o expirar, broker mata/recolecta
el hijo con todos sus threads antes de liberar slot. Un hijo simultaneo.
Sin Docker socket/privilegios. Health verifica importacion/configuracion,
NO acceso a motores. Inicializacion por consulta puede elevar la latencia:
registrarla antes de cambiar el presupuesto, no ocultarla como tiempo de red.

Desviacion intencional de propuesta: sin Valkey. Instancia privada con
broker/slot/cuota Jarvis; limiter publico desactivado no requiere Valkey.
Cache LRU particionada de tools, sin historial compartido.

Cliente fijo searxng:8080/search, DNS acotado/pinning interno, deadline total
<=6 s, JSON <=128 KiB, nunca sigue redirecciones. NO usa ni debilita Fetcher
publico. Syntax bang/categoria/redirect no se admite como query. CAPTCHA,
bloqueos, timeout/parcial se devuelven como categorias fijas sin consultas
en errores/logs. Hasta 5 enlaces deduplicados, 2 paginas <=512 KiB cada una.
Fuentes .gov/.gov.uk/.eu/.int priorizadas heuristicamente, sin certificar
autoridad por dominio. URL final/titulo/fecha disponible/consulta UTC.
Snippet nunca equivale a lectura. readability-lxml0.9 y dependencias con
version/hash en requirements.reader.txt; proceso <=2 s cancelable/recolectado,
sin navegador/JS/login/subrecursos/comandos. Dedup URL/contenido; relevancia
posterior en coordinador, texto externo siempre datos no fiables.
TTL propietario: busqueda2 min, pagina5 min. Sin cache de fallos/parciales.

## Validacion separada

Fixtures JSON/HTTP controlado: parcial/CAPTCHA, duplicados, extraccion/fecha,
SSRF, numero de paginas, cache particionada, deadline cabeceras/cuerpo,
cancelacion/desconexion broker, hijo recolectado y consulta siguiente.
Regresiones TLS/SSRF anteriores preservadas. Resultados suite/Compose en PR.
No equivale a motores reales o ejecucion de la imagen.

Windows: 170 tests OK en 60.134 s (11 adicionales sobre A); Compose fake
y CPU/tools/search/LAN/HTTPS y git diff --check OK. El fallo intermedio de
logs fue corregido: el extractor ya no modifica logging global del proceso
web/tests; su supresion de contenido queda en el hijo de extraccion.

Lectura EXTERNA REAL desde Windows, 2026-10-13T21:43:20Z:
https://open-meteo.com/en/terms, contenido principal6000 caracteres,
fecha de publicacion no disponible, lectura0.4843 s. Docs completa excedio
512 KiB y se rechazo sin inventar fuentes. No benchmark ni prueba i7.
Docker daemon no disponible: build/healthy/JSON SearXNG real/DNS/egress/
compatibilidad/recursos en i7 PENDIENTES.

Guia completa encadenada en entrega C. Preparar secreto privado >=32
caracteres alfanumericos y conservar overlays/secretos anteriores. Agregar
search DESPUES de tools; nunca publicar SearXNG ni dar acceso web/runtime
a search-internal/egress. Medir recursos por servicio con docker stats
--no-stream repetido, distinguir muestras de picos. Probar red y motores
en i7; firewall host adicional es defensa en profundidad, no privilegios
para Jarvis. No prometer tarifas/inventario o sitios JS/login.
