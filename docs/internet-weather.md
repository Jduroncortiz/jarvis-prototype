# Internet A: meteorologia estructurada

Base #33: `7cd2bc842fa79046cb80159df3fdf4b9674d758a`.
Rama `codex/weather-internet-tools`; sin merge ni cierres.
La pregunta de Bruselas enviada a Wikipedia es evidencia fisica aportada
por el usuario, no una ejecucion remota del agente.

## Implementacion

Open-Meteo vive en jarvis-tools, nunca en el modelo. Geocodifica ciudad/pais,
pide aclaracion ante ambiguedad y calcula hoy/manana/pasado manana con la
zona IANA de la ubicacion antes de pedir la prevision diaria. Respuesta
determinista: minima/maxima en grados C, probabilidad maxima de precipitacion
en %, viento maximo en km/h y descripcion WMO. No son observaciones.
Campos ausentes/unidades inesperadas no se convierten en cifras. Ubicacion,
fecha, proveedor y consulta se guardan junto al turno. Cache muestra la
fecha de consulta original. Una capital nacional unica sin otra ciudad
regional/importante candidata se considera dominante; Santiago exige pais.

El seguimiento usa la ultima ubicacion meteorologica de ESTA conversacion,
comprobada por propietario; persiste en web_runs sin modificar el esquema
de cuentas/historial. No se envia historial a Open-Meteo. Prevision explicita
autoriza esta herramienta cuando navegacion no esta desactivada; no exige
la casilla de busqueda de paginas. Desactivado significa cero trafico externo.

Contrato /execute: herramienta, argumentos validados, particion HMAC del
propietario, id y presupuesto <=20 s. /cancel no espera el slot y solo
cancela particion/id. La particion nunca sale a proveedores. DNS sigue
siendo un subproceso fijo acotado, ahora cancelable. Se conservan deadline
absoluto en conexion/TLS/cabeceras/cuerpo, pinning, CA/SNI, SSRF y controles
en cada redireccion. Timers cancelados y unidos, slot liberado antes de
escribir. Cuota 30 ejecuciones/particion/10 min, 256 particiones recientes.
Cache LRU 128 entradas <=32 KiB: geocodificacion 24 h, prevision 10 min,
clave por fecha local absoluta, sin cache de errores ni fugas entre usuarios.

Sin pagos/API keys. API gratuita para uso no comercial, con limites;
atribucion Open-Meteo/GeoNames y datos CC BY 4.0:
[prevision](https://open-meteo.com/en/docs),
[geocodificacion](https://open-meteo.com/en/docs/geocoding-api),
[condiciones](https://open-meteo.com/en/terms).
Sin inferencia externa/fallback, inventario/tarifas, login o JavaScript.

## Evidencia

Consulta externa REAL desde Windows por Engine/Fetcher,
2026-10-13T21:28:25Z: Bruselas, Europe/Brussels, prevision 2026-10-14,
11.6/19 grados C, precipitacion 0 %, viento 11.5 km/h, cubierto.
Herramienta 0.5753 s: muestra puntual en Windows, NO rendimiento del i7.
Valores variables, no fijados en tests. test_weather_tools.py cubre fecha
local/cambio de dia/cache, ambiguedad, datos ausentes, cuotas, aislamiento,
recarga, cero inferencias, cancelacion de cabeceras/cuerpo, segunda consulta
y ausencia de timers abandonados. Resultados completos se registran en PR.

Validacion local Windows: 159 tests OK (57.768 s), incluidos 9 nuevos;
Compose completo con tools/LAN y git diff --check OK. Docker daemon no
disponible en esta maquina; no se ha ejecutado build/arranque ni acceso SSH.

## Probar en i7

Preservar overlays LAN/HTTPS y estado. Detener web con el mismo Compose
habitual y guardar backup SQLite consistente y copia privada de secretos/
configuracion antes de actualizar. Reconstruir web/tools incluyendo
docker-compose.tools.yml. Tools instala tzdata ya fijado por version/hash,
sin GPU/privilegios/socket. Procedimiento completo en la entrega C.
Iniciar sesion, activar navegacion en Mis preferencias y preguntar:

1. Que clima hara manana en Bruselas?
2. Y pasado manana?
3. Prevision del tiempo manana en Santiago? Repetir indicando pais.
4. Desactivar navegacion y repetir: no consulta externa.

Docker build/arranque, consultas reales desde Docker, recursos/compatibilidad
y ambos modelos en i7 siguen PENDIENTES. Restaurar SHA previo y reconstruir
los mismos servicios/overlays; no cambia esquema de cuentas/conversaciones.
No se modifica evidencia HDD/arranque/WOL ni M0.
