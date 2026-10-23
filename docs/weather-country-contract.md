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
