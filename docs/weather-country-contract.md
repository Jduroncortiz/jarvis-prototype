# País, nombre y continuidad meteorológica

PR independiente sobre #58 (`88cdb98547243a52b17d73485496c48ff7ff2a29`),
dependiente del evaluador corregido de #57 (`e15c60e52971210f0f85d122dc7eb76ae635b887`).
Sin merge, cierres o despliegue remoto. No cambia GGUF, muestreo, prompts,
presupuestos, preferencias, modelos activos ni políticas de contenido.

## Contrato y reproducción

La [documentación oficial del geocodificador](https://open-meteo.com/en/docs/geocoding-api)
define `name` y `countryCode` ISO-3166 alpha2 separado, además de calificadores
opcionales en name. Las consultas externas reales del agente el 23 de octubre
de 2026 dieron:

| Petición sintética | Resultado observado |
|---|---|
| name=Leuven, BE; language=es | results vacío |
| name=Leuven; countryCode=BE; language=es | Lovaina, Wilsele, Leuvenstraat |
| misma petición, language=en | Leuven, Wilsele, Leuvenstraat |
| name=Lovaina; countryCode=BE; language=es | Lovaina |

Lovaina/Leuven comparten ID 2792482 y los mismos atributos de identidad; los otros
resultados no son alias de esa identidad. La documentación actual y la conducta
observada del endpoint no permiten suponer que todo servidor acepte el calificador
con coma. No se infiere que todos los calificadores estén siempre rotos.

Ahora se envía sólo el nombre, con countryCode para un calificador de país de dos
letras. Se conservan y comprueban localmente TODOS los calificadores mediante
país/código/región y etiquetas contrastadas en español/inglés. No se elimina el
país para escoger el primer resultado. Se rechazan identidades incompatibles y
países distintos, incluso si el upstream ignorase su filtro. Un calificador de
dos letras se interpreta como código de país, no abreviatura de provincia. Para
región, usar su nombre; si no hay correspondencia inequívoca se pide aclaración.
No se traduce con una tabla de ciudades ni se infiere identidad por población.

La consulta alternativa sólo aporta nombres de la MISMA identidad validada. Si
la lengua primaria no devuelve nada, puede aportar una identidad completa válida;
todavía debe coincidir exactamente con nombre/alias y todos los calificadores.
La caché privada cambia a geocode-v2 para no heredar vacíos de consultas antiguas;
TTL, cuotas, deadlines, SSRF, TLS y partición por propietario se conservan.

## Pruebas

Antes del cambio, las regresiones de nombre/país fallan para Leuven/Lovaina y
Madrid; el seguimiento no contiene evidencia. Tras corregir, las tres regresiones
iniciales pasan (0,749 s): BE/Bélgica/Belgium, ciudad distinta con ES/FR, rechazo de
país incorrecto y mañana → recarga SQLite → pasado mañana con misma identidad,
fecha local correcta y cero inferencias. Se añade un cuarto caso de lengua
primaria vacía y región incorrecta, sin descartar restricciones. El primer ensayo
de seguimiento usaba enero mientras el coordinador validaba octubre: corregido
el reloj de fixture, no el control de fechas de producción.

Consultas externas del código REAL Weather + Fetcher con SSRF/TLS, desde Windows
(no i7), sin GGUF, Piper ni navegador:

| Lugar | ID | Candidatos pendientes | Tiempo puntual |
|---|---:|---:|---:|
| Leuven, BE | 2792482 | 0 | 0,4923 s |
| Leuven, Belgium | 2792482 | 0 | 0,4592 s |
| Lovaina, BE | 2792482 | 0 | 0,4956 s |
| Paris, FR | 2988507 | 0 | 0,7565 s |

Son tiempos de geocodificación/red, no previsión completa ni inferencia, benchmark
o aceptación física. El informe privado del baseline se conserva intacto, incluido
el fallo del seguimiento; no se reescriben sus resultados tras aplicar el arreglo.

Reproducir contrato público (no implica validar Jarvis):

```bash
curl --fail --silent --show-error --get 'https://geocoding-api.open-meteo.com/v1/search' \
  --data-urlencode 'name=Leuven' --data-urlencode 'countryCode=BE' \
  --data-urlencode 'language=es' --data-urlencode 'count=10' --data-urlencode 'format=json'
```

## Validación física pendiente

[Guía única ejecutable](web-physical-validation.md): seleccionar
`codex/weather-country-contract` y su SHA aprobado para la integración completa.
Primero extraer runner/corpus a directorio separado y medir #54 sin alterar el
checkout o servicios. Una sesión persistente por tanda y mismo valor de
--readiness-wait antes/después; no reenvío de fallos ni modificación del original.
Después respaldo/actualización/rollback conservan los 12 overlays en orden,
sudo, --env-file .env.local, cuentas, historial, voz, GGUF, CA y HTTPS.

Repetir corpus entero auto/manual 192 con ambos perfiles. Revisar específicamente
consulta meteorológica, seguimiento y corrección de ubicación/fecha; lectura
fallida, nueva explicación general sin pretensión de lectura, timeout → recursos
liberados → readiness → siguiente conversación. Conservar todos los fallos,
esperas, anomalías SSE, tokens y tiempos por fase. No borrar aclaraciones fallidas
del historial, reiniciar perfiles entre turnos o aumentar deadlines para aprobar.
El coste de planificación del poema sigue siendo un pendiente separado; las
mejoras ya existentes de #55–#57 se comparan, no se declaran medidas aquí.

### Coste de coordinación no ocultado

En la primera petición del poema no había respuesta previa: authored_route sólo
usa su atajo de escritura cuando existe una respuesta anterior. Se entra así en
planificación adaptativa (52,6713 s, 667/75 tokens) antes de redactar. No se cambia
ese protocolo en este PR geográfico ni se declara optimizado. El informe no
desglosa prefill y decodificación dentro de esa inferencia.

Artemis consume 52,0141 y 56,9164 s de revise (108,9305 s, 737/59 y 791/59 tokens),
además de 5,5237 s de herramientas. Sólo consta duckduckgo:captcha: la etiqueta
general «DuckDuckGo + Bing» no demuestra que se ejecutasen ambos. #55 añade
medidas, #56 corrige selección/ejecución y resultados parciales por motor, y #57
evita revise en alternativas técnicas autorizadas o cuando ambos motores fallan.
La optimización es condicional, no garantía de eliminar esos 108,9 s en cualquier
fallo. Tras recrear SearXNG comprobar los intentos reales y sus errores, no sólo
el nombre mostrado en Ajustes. No evadir CAPTCHA ni aumentar plazos para aprobar.

## Resultados integrados y fallo HTTP pendiente

Contenido funcional validado: integración geográfica `2c2efc4` sobre #58 corregido
`88cdb98`; los commits posteriores sólo documentan base, análisis y resultados.

- Primer ensayo: 466 pruebas, 2 fallos conversacionales y 1 omitida, 492,216 s.
  Se corrigió en #58 la confusión entre search elegido y consulta explícita sin
  cambiar los tests heredados. Focalizadas posteriores: 9 correctas, 6,774 s,
  incluidas esas dos regresiones; conjunto conversación/core: 41 correctas,
  53,599 s antes del último endurecimiento del criterio estructural.
- Segundo ensayo completo: **468 pruebas, 465 correctas, 2 errores y 1 omitida,
  530,075 s**. No es una suite verde. Omisión: symlink Windows sin privilegios.
  Pasan las regresiones añadidas de evaluador, procedencia, limpieza, geocodificación
  y seguimiento. Los dos errores siguientes no se convierten en aprobados.
- Evaluador/guía: 10 correctas, 63,470 s. Transporte/runtime: 6 correctas,
  18,731 s, antes de añadir el caso de fallo cleanup, que pasa en la suite completa.
  Geografía final: 4 correctas, 1,066 s. Compose config de los 11 overlays del
  repositorio, sintaxis Bash y git diff --check correctos. No Docker daemon.

Los dos errores completos son abortos del cliente Windows al esperar un **403**
por Origin inválido (antes de leer el cuerpo o entrar en el coordinador):

```text
test_adaptive_sessions.py:61
  test_admin_limits_csrf_origin_validation_busy_and_persistence
test_clarification_progress.py:197
  test_reset_requires_csrf_and_idle_and_does_not_change_history
Expected: response HTTP 403 for Origin http://evil.example
test_multiuser.py:54 -> conn.getresponse()
http/client.py:1430 -> response.begin()
http/client.py:331 -> self._read_status()
http/client.py:292 -> self.fp.readline(_MAXLINE + 1)
socket.py:719 -> self._sock.recv_into(b)
ConnectionAbortedError: [WinError 10053]
  An established connection was aborted by the software in your host machine
```

Una sola repetición focalizada de ambos: el primero pasa, el segundo vuelve a
abortar (2 pruebas, 1 error, 3,533 s). No se repite hasta obtener verde. Se conserva
la expectativa 403 y no se relaja Origin/CSRF ni se acepta un aborto como rechazo
HTTP correcto. El código comprueba Origin antes de leer el cuerpo y la conexión
puede cerrarse con cuerpo pendiente; una posible carrera de cierre es **hipótesis**,
no causa probada sin traza TCP. No se atribuye a un GGUF, fuga o caída del runtime.
Debe investigarse separadamente y repetir estos rechazos también en Ubuntu.

Reproducción local (sin datos del informe privado):

```bash
PYTHONPATH=src:tests python3 -m unittest test_web_evaluator test_source_obligations test_weather_country_contract test_turn_transport test_runtime_pipeline
PYTHONPATH=src:tests python3 -m unittest test_adaptive_sessions.AdaptiveApiTest.test_admin_limits_csrf_origin_validation_busy_and_persistence test_clarification_progress.ClarificationApiTest.test_reset_requires_csrf_and_idle_and_does_not_change_history
PYTHONPATH=src:tests python3 -m unittest discover -s tests
```

En Windows usar PYTHONPATH `src;tests`. No se ha ejecutado este corpus con GGUF o
Piper reales ni navegador real para esta corrección. WSL sólo expone distribuciones
Docker, no un entorno de inferencia verificado; docker_engine no está disponible.
No confundir las consultas externas reales del geocodificador con aceptación
del sistema completo en el i7 ni resolver los fallos de calidad aumentando plazos.
