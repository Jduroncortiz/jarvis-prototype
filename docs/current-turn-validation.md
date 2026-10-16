# Validación de la coordinación del turno

**Informe histórico**, anterior a la corrección P0. Los resultados actuales,
con ambos GGUF sobre la misma revisión, están en
[validación P0](coordinator-p0-validation.md). La vía breve descrita aquí ya no
entrega texto en producción. Se conservan los fallos y ensayos anteriores.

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
Corpus: cuenta sintética, navegación automática, resolución habilitada, límite
manual de 192 tokens, temperatura 0 y seed 42, plazo común de 120 s. Los restantes
parámetros efectivos figuran en `model_requests.sampling` cuando están
instrumentados (no confundirlos con los defaults de la ficha del GGUF).

El corpus fijo contiene dos conversaciones sintéticas reconstruidas (14 turnos).
Herramientas controladas: sus cifras **no son previsiones reales**, y el fallo
simulado de búsqueda no prueba SearXNG externo. El modelo sí es el GGUF real.
Se guardan entrada efectiva al modelo, propuesta estructurada reducida (no
salida bruta ni razonamientos), tokens, truncamientos, errores, tiempos y respuesta
del corpus sintético. `manual_scores: null`: puntuación humana aún pendiente.
La revisión cualitativa que sigue es del agente sobre esas respuestas, no un
juez-modelo ni aceptación física. La rúbrica 0/1/2 se fijó antes de evaluar.

## Automatizadas

Sobre `dc98ea5`: Windows/Python 3.13 **274 pruebas OK**
(155,726 s); Ubuntu WSL/Python 3.12 **274 pruebas, 267 ejecutadas OK y 7 omitidas**
(135,306 s). Omisiones: clases de Compose de auth/home/tools y prueba general
search Compose, por ausencia de CLI Docker/Compose en WSL. No se omiten las
regresiones del coordinador, aislamiento, CSRF, cuotas, red, cancelación o voz.
Regresiones focalizadas y reproducción aislada de voz/CSRF: **46 OK** (28,761 s).
Los eventos `model_verification_failed` de esas pruebas son fixtures esperados
de corrupción/eliminación del GGUF, no fallos de los artefactos reales.
Una repetición anterior de Windows tuvo `WinError 10053` en la petición de voz
con Origin inválido (conexión abortada por el host). La reproducción aislada y
la suite final pasaron sin modificar ni omitir esa prueba, la red o CSRF. No se
declara resuelta una causa de intermitencia que no se ha demostrado.

```powershell
$env:PYTHONPATH='src;tests'
python -m unittest discover -s tests -q
python -m unittest test_current_turn test_adaptive_core test_content_neutrality -q
```

```bash
bash scripts/validate_linux.sh
```

Playwright/Edge local: `clarifications.cjs`, escritorio 1280x900 y móvil 390x844,
correcto; botón/texto, recarga, cero inferencias de selección, Unicode y voz con
estado separado del chat. Audio del fixture es sintético, **no Piper real**.
También `current_turn.cjs`: respuesta validada en una pasada, diagnóstico,
una inferencia, recarga y dos envíos sin duplicados, Unicode/ñ, voz/chat separados
y ausencia de desbordamiento horizontal. Capturas inspeccionadas en ambos anchos.
Repetido sobre `4509afd`: ambos anchos OK. No se ha cambiado el DOM ni los
overlays de producción. Muestras de voz de esta prueba son WAV sintéticos.

Ambos Compose (fake+tools/search/voz y CPU+app+LAN/HTTPS/voz) válidos con
`docker compose config --quiet`. Daemon Docker inaccesible: build/arranque/
healthcheck/chat en contenedores de esta corrección siguen pendientes.
`git diff --check` correcto. Los archivos de SafeSearch son idénticos a #41.

```powershell
docker compose -f docker-compose.yml -f docker-compose.tools.yml -f docker-compose.search.yml -f docker-compose.voice.yml config --quiet
$env:JARVIS_MODELS_DIR='/srv/data/jarvis/models'
docker compose -f docker-compose.yml -f docker-compose.local.yml -f docker-compose.app.yml -f docker-compose.tools.yml -f docker-compose.search.yml -f docker-compose.home-reset.yml -f docker-compose.home.yml -f docker-compose.https.yml -f docker-compose.voice.yml config --quiet
git diff --check
```

## Consulta externa real

Open-Meteo consultado por el agente el 2026-10-15, `fetched_at`
`2026-10-15T09:58:03.773929+00:00`, mediante Weather/Fetcher con plazo 20 s.
Entrada `location="Leuven, Belgium", day_offset=1`. Identidad GeoNames 2792482,
alias Lovaina/Leuven, país BE/Bélgica/Belgium, zona Europe/Brussels;
previsión para **2026-10-16**, no observación: mínima 12,1 °C, máxima 20,3 °C,
precipitación máxima 84 %, viento máximo 18,4 km/h. Datos históricos de esta
consulta, no una previsión vigente para reutilizar en otro momento.
No se consultó SearXNG real ni se eludieron CAPTCHA.
La invocación completa del cliente duró 3,39 s, incluyendo arranque de Python;
no se presenta como latencia aislada de herramienta ni benchmark.

## Exploración real y fallos conservados

Se hicieron ejecuciones parciales y corpus completos de exploración; no se
mezclan con el contrato final. [Índice e informes](current-turn-evidence/README.md).
Primera ruta 4B: cambio de ciudad con contexto 579/57 tokens,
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

El corpus completo de dos pasadas conserva seis timeouts de 14 turnos. El de
`926bd43` terminó 14/14 sin error técnico, pero aún ofrecía escribir en vez de
entregar el cuento. La repetición creativa de `7785b76` sí entrega un cuento y
lo acorta; no transforma los fallos anteriores en éxitos ni es otro corpus de 14.
El primer corpus 1,5B (`5500704`) conserva cinco errores de decisión, una
aclaración innecesaria y consejo de calidad insuficiente. Se acotó relación
ambigua/acción y exclusión fecha/día de semana, eligiendo acción antes de dominio.
El runtime avisó además de que `\\d` no estaba soportado en patrones: se cambió
a `[0-9]`, sin retirar la validación de fecha posterior.

## Corpus 1,5B con acción primero

Informe [action-first-15b.json](current-turn-evidence/action-first-15b.json),
`68558d9`, 14 turnos con GGUF real y herramientas controladas, recarga entre
turnos. El cambio posterior `4509afd` sólo ajusta patrón ISO del esquema y su
regresión; no se atribuye este corpus a ese SHA. **13 `stop`, 1 error por
truncamiento**, cero timeouts; eso no significa 13 respuestas satisfactorias.

| Turnos | Revisión cualitativa del agente |
| --- | --- |
| W1-W3 | Bruselas → Leuven, misma fecha; argumento sin «mañana en». Cero inferencias. |
| W4 | Usa datos sin consulta nueva, pero recomienda «ropa de cama»: consejo inadecuado; no aceptado. Dos inferencias, 28,8827 s. |
| W5 | Consejo genérico, sin inventar previsión horaria; adaptación insuficiente. Una inferencia, 27,6557 s. |
| W6 | Cero herramientas, pero repite el consejo tras «Gracias»: continuidad fallida. 26,3474 s. |
| W7 | Cambia a pasado mañana conservando identidad. Cero inferencias. |
| W8 | Clasifica `current/answer/replace`, repite la corrección como pregunta sin dar hoy: fallo semántico, 13,7586 s. No inventa cifras. |
| W9-W10 | Aclara Santiago y selecciona Chile conservando mañana; selección sin inferencias. |
| C1 | Decisión truncada en 192 tokens; resolución incompleta visible, no respuesta satisfactoria. |
| C2-C4 | Sugiere una trama en vez de cuento terminado, no lo acorta y repite tras agradecer. No aceptados, aunque `stop`. Cero búsquedas. |

No se ha ocultado esta insuficiencia con frases especiales, filtros temáticos,
reescritura de respuestas ni aumento de plazos. Hay que mejorar/volver a evaluar
la fiabilidad semántica del 1,5B antes de aceptar esa experiencia. Los controles
estructurales no prueban que la intención elegida sea correcta.

## Corpus 4B con acción primero

Informe [action-first-4b.json](current-turn-evidence/action-first-4b.json),
`4509afd`: 14 turnos, **12 `stop`, 2 truncamientos**, cero timeouts. Siete
consultas controladas y ocho inferencias en total. No es aceptación 12/14 de
calidad. El 1,5B anterior empleó seis consultas y nueve inferencias; la consulta
ausente de hoy fue un fallo, no una optimización.

| Turnos | Revisión cualitativa del agente |
| --- | --- |
| W1-W3 | Cambio Bruselas → Leuven, mañana conservada, cero inferencias. |
| W4 | Consejo impermeable/capas/calzado respaldado por datos; cero consultas nuevas, 50,5057 s. |
| W5 | Repite mucho el consejo e incluye noche sin responder bien a caminar temprano: adaptación parcial, 52,9502 s; no inventa cifras horarias. |
| W6 | Agradecimiento conversacional, cero herramientas, 43,3116 s. Encabezado de evidencia reutilizada algo excesivo para este turno. |
| W7-W8 | Pasado mañana y después hoy, lugar/día correctos; hoy usa una consulta y una inferencia, 29,4197 s. |
| W9-W10 | Opciones de Santiago y selección sin inferencia; mañana preservada. |
| C1-C2 | JSON truncado a 192 tokens: fallo mostrado como incompleto. |
| C3 | No hay cuento válido anterior y la salida no satisface la versión breve. |
| C4 | Agradecimiento correcto sin búsqueda. |

La revisión `dc98ea5` pide expresamente una o dos frases/60 palabras en la vía
breve, sin ampliar límite ni plazo. Es instrucción de generación, no garantía
de conteo de palabras. Se repiten los cuatro casos creativos por separado; no
se atribuyen los 14 turnos anteriores a esa revisión.

Repetición [brief-creative-4b.json](current-turn-evidence/brief-creative-4b.json):
cuatro `stop`, sin truncamientos, herramientas ni búsquedas, una inferencia por
turno. 46,3724 / 45,9425 / 38,1844 / 37,3668 s. El agente observa cuento entregado,
adaptación a niña/final alegre y versión más corta. **Corrección de la valoración
anterior:** al responder a «Gracias» vuelve a contar otro cuento; no es un
agradecimiento satisfactorio. El `stop` de ese turno no acepta continuidad.

Repetición [brief-creative-15b.json](current-turn-evidence/brief-creative-15b.json):
primer turno sigue truncado; los siguientes sugieren qué contar y repiten
contenido en vez de producir/acortar el cuento. No aceptados. No se oculta el
problema porque el transporte termine con `stop`.

### Comparación de dos pasadas del 1,5B

Se probó también deshabilitar `inline_allowed` en el evaluador (no en el código
de producción) y repetir el corpus con el mismo GGUF, muestreo, 192 tokens y
120 s. El enrutamiento produce decisiones sin texto y después generación normal.
No se adopta como arreglo: consejo repetido, la corrección a hoy vuelve a pedir
información pese a la consulta y los cuentos se repiten/truncan. Consumir otra
inferencia no demuestra una mejora de calidad. El informe se etiqueta como
**ablación con override del evaluador**, no ejecución sin cambios del head.
[Informe completo](current-turn-evidence/separate-ablation-15b.json): 12 `stop`
y dos `length` en generación, sin errores de transporte. La ausencia de error
no cambia la evaluación semántica anterior. Para reproducir esa ablación local,
con el único 1,5B ya cargado en loopback:8082 (no contra estado de producción):

```python
# Ejecutar desde la raíz del repo; no modifica archivos de producción.
import sys
sys.path[:0] = ['src', 'scripts']
from jarvis.core.adaptive import PortableDecider
from evaluate_current_turn import main
original = PortableDecider.call
def separate(self, kind, document):
    return original(self, kind, {**document, 'inline_allowed': False})
PortableDecider.call = separate
sys.argv = ['evaluate_current_turn.py', '--profile', 'qwen2.5-1.5b-instruct-q4_k_m',
            '--output', '.validation/separate-ablation-15b.json']
main()
```

## Tiempos y recursos

`total_seconds` del corpus mide Sessions/coordinador en proceso, **no** HTTP
completo de `/api/chat`. `model_requests` registra todas las inferencias,
incluida generación normal; la traza de resolución desglosa sus propias fases.
Los pasos deterministas con fixtures no miden latencia de Open-Meteo.

Sondas SSE adicionales, una muestra caliente por modelo, no benchmark ni p95:

| GGUF / entrada | TTFT runtime (primer token JSON) | Primer texto proveedor | SSE completo | Tokens entrada/salida |
| --- | --- | --- | --- | --- |
| 4B, entrada de `926bd43` | 68,2336 s | 68,2931 s | 96,8154 s | 780/113 |
| 1,5B, entrada de `68558d9` | 11,4613 s | 11,5112 s | 15,5614 s | 942/66 |

[ttft-4b.json](current-turn-evidence/ttft-4b.json) y
[ttft-15b.json](current-turn-evidence/ttft-15b.json) identifican entrada por hash.
No son primer texto validado que ve el usuario, no son el mismo protocolo entre
filas y no permiten afirmar una mejora antes/después. El contexto aún es costoso;
no se da por optimizado ni se extrapola al i7.

RSS puntual de `ps` en WSL: 4B 3183904 KiB (~3109 MiB), 1,5B 1372860 KiB
(~1341 MiB). No picos, memoria total del despliegue ni `docker stats`. La
medición histórica fake-test se mantiene como muestra puntual con
`docker stats --no-stream`, no rendimiento de inferencia.

## Pendientes

La aceptación funcional/semántica de todo el corpus **no está cumplida**, en
particular con el 1,5B. Antes de aceptar hay que corregir y repetir los casos que
fallan, además de la validación física; ni tests verdes ni una sonda HTTP bastan.
Las comparaciones P0 posteriores muestran también contribución del formato de
contexto del coordinador; no se atribuyen todos los fallos al 1,5B. El trabajo
pendiente y los replay directos están en el informe nuevo, sin ampliar plazos,
ocultar fallos ni dar por aprobada una solución por mocks. Esta corrección
estructural se publica en borrador; **no está lista para aceptación completa**.

Pendientes físicos: repetir todo el corpus real con ambos perfiles en el i7,
comparar #40/#41, puntuar calidad, medir inferencias/consultas, latencias por fase,
TTFT desde POST completions hasta primer token (separado de primer texto del
proveedor y del tiempo total), memoria/CPU, voz, cancelación, recarga y reinicio.
Seguir [guía de despliegue/restauración](current-turn-coordination.md). No merge,
cierre de issues/hitos/M0 ni sustitución de aceptación física por estos tests.
