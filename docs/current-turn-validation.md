# Validación de la coordinación del turno

Base integrada actual: #41 `4ae91f0128db14db22a61c8f6674ad6ab3faf622`.
Esta página distingue ejecución del agente, fixtures y evidencia del usuario.
No declara aceptación universal, física del i7 ni rendimiento de producción.

## Entorno y método

Agente: Windows/Python 3.13 y Ubuntu 24.04 WSL/Python 3.12 sobre i9-12900H,
no el i7-3770. llama.cpp CPU conservador fijado en
`8bb3cf0d216a5ae48360179f2931daf284be4d01`, cuatro threads, contexto 2048,
una secuencia, GPU 0, reasoning off para el 4B. Sin APIs de inferencia.
Algunos ensayos coincidieron con tests/descargas: las latencias son muestras
de diagnóstico, no benchmark comparativo ni p95.

GGUF 4B: 2707513696 bytes, SHA-256
`79e28ecacf84e75b6056cf4059636d435aa9eb67795780f7b7dbc7d32a962741`.
GGUF 1,5B descargado explícitamente y verificado antes de carga: 1117320736 bytes,
SHA-256 `6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e`.
No se cargan ambos a la vez ni se modifica un perfil o artefacto del despliegue.

El corpus fijo contiene dos conversaciones sintéticas reconstruidas (14 turnos).
Herramientas controladas: sus cifras **no son previsiones reales**, y el fallo
simulado de búsqueda no prueba SearXNG externo. El modelo sí es el GGUF real.
Se guardan entrada efectiva al modelo, propuesta estructurada reducida (no
salida bruta ni razonamientos), tokens, truncamientos, errores, tiempos y respuesta
del corpus sintético. Puntuación humana 0/1/2 según rúbrica fijada; no un juez-modelo.

## Automatizadas

Antes de incorporar #41: suite Windows 253 correctas; Ubuntu WSL 253 pruebas,
246 ejecutadas correctamente y 7 omitidas. Tras incorporar #41: 25 regresiones
focalizadas correctas, incluidas SafeSearch, controles conversacionales y ambas
conversaciones. Se repetirá la suite completa integrada antes de publicar resultados
finales. Las omisiones Linux se deben a dependencias/CLI Compose del entorno.

Playwright/Edge local: `clarifications.cjs`, escritorio 1280x900 y móvil 390x844,
correcto; botón/texto, recarga, cero inferencias de selección, Unicode y voz con
estado separado del chat. Audio del fixture es sintético, **no Piper real**.
No se ha cambiado el DOM ni los overlays al incorporar #41.

Ambos Compose (fake+tools/search/voz y CPU+app+LAN/HTTPS/voz) válidos con
`docker compose config --quiet`. Daemon Docker inaccesible: build/arranque/
healthcheck/chat en contenedores de esta corrección siguen pendientes.
`git diff --check` correcto. Los archivos de SafeSearch son idénticos a #41.

## Consulta externa real

Open-Meteo consultado por el agente el 2026-10-15, `fetched_at`
`2026-10-15T09:58:03.773929+00:00`, mediante Weather/Fetcher con plazo 20 s.
Entrada `location="Leuven, Belgium", day_offset=1`. Identidad GeoNames 2792482,
alias Lovaina/Leuven, país BE/Bélgica/Belgium, zona Europe/Brussels;
previsión para **2026-10-16**, no observación: mínima 12,1 °C, máxima 20,3 °C,
precipitación máxima 84 %, viento máximo 18,4 km/h. Datos históricos de esta
consulta, no una previsión vigente para reutilizar en otro momento.
No se consultó SearXNG real ni se eludieron CAPTCHA.

## Exploración real y fallos conservados

Se hicieron ejecuciones parciales para diagnosticar, no se cuentan como corpus
completos. Primera ruta 4B: cambio de ciudad con contexto 579/57 tokens,
60,4692 s de inferencia, después generación: timeout total 120,129 s.
La edición explícita sin inferencia resolvió después ese mismo cambio.

Consejo de ropa inicial: contexto 590/57 tokens, 65,2421 s; generación comenzó
47,5964 s después de invocar el proveedor y se cortó al agotar 120,1783 s.
Esos tiempos de primera salida incluían salud/conteo: **no TTFT puro**.

Protocolo reducido: 423/309 tokens, 110,1434 s; `weather/answer` fue rechazado.
Se separó objetivo de herramienta. Primera prueba de esquema: 436/253 tokens,
115,417 s; JSON válido, pero `arguments` incluía claves inventadas para consejo.
Se comprobó el parser del commit: `json_schema` con `schema` en nivel erróneo
no aplicaba el esquema. Se corrigió a `json_object` + `schema`, se preservó la
validación posterior y se repitió. No se ocultan estos fallos como éxitos HTTP.

## Corpus final y pendientes

La ejecución completa final de ambos GGUF está en curso; los resultados y
fallos completos se añadirán aquí antes del cierre de esta tarea. Aún no se
acepta calidad ni coste del 4B por los ensayos parciales.

Pendientes físicos: repetir todo el corpus real con ambos perfiles en el i7,
comparar #40/#41, puntuar calidad, medir inferencias/consultas, latencias por fase,
TTFT desde POST completions hasta primer token (separado de primer texto del
proveedor y del tiempo total), memoria/CPU, voz, cancelación, recarga y reinicio.
Seguir [guía de despliegue/restauración](current-turn-coordination.md). No merge,
cierre de issues/hitos/M0 ni sustitución de aceptación física por estos tests.
