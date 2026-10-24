# Solicitudes indirectas de recursos: seguimiento separado

## Reconciliación inicial

Árbol local limpio, HEAD en #60 `54e2e5d647ce339560ee3433bcbd51c78867653c`.
Coincidían ramas locales, ls-remote y GitHub:

- #58: `2af5f73e03cc8fb5f4490a32e293c12341729c81`.
- #59: `0b7d313082944ef6db711f5b9c238308af0b14a9`.
- #60: `54e2e5d647ce339560ee3433bcbd51c78867653c`.

No había una corrección indirecta local sin publicar. El arreglo anterior de
«enlace» como sustantivo no cubría la formulación indirecta; sus resultados no
son evidencia de este seguimiento. Se trabajó en la misma rama de #58 y se
propagó a #59/#60, con leases sobre los heads comprobados, sin merge/cierres.

## Observación exacta antes y después

Solicitud pública de prueba:

> Me gustaría que me dieras un enlace de YouTube a una de sus canciones

API HTTP autenticada con cookies/CSRF, SQLite de prueba, navegación automática.
El proveedor controlado propone answer/compose válido y no aporta fuentes.

| Campo | Antes, #58 2af5f73 | Después del seguimiento |
|---|---|---|
| frame.resource | false | true |
| source_requirement | null | search, url=null, origin=user_request, resource=true |
| HTTP | 200 (SSE) | 200 (SSE) |
| terminal finish_reason | stop | error |
| terminal code | null | source_requirement_unmet |
| generaciones | 1 | 0 |
| inferencias de planificación | 1 | 1 |
| consultas | 0 | 0 |

El cambio impide inventar un recurso cuando una decisión answer elude la
petición indirecta. La falta de consultas en ese ensayo es deliberada: el
proveedor propone answer, no search. No demuestra búsqueda real ni que se haya
localizado una canción. Un error terminal del SSE no es un error HTTP ni éxito
de la tarea. No se ha alterado una respuesta real del GGUF ni el JSON privado.

## Corrección acotada

La gramática de entrega conserva acción y objeto directo dentro de peticiones
indirectas: deseo en primera persona + subordinada de entrega en español, o
petición a you to + verbo de entrega en inglés. Incluye infinitivos de recepción
y formas subjuntivas de los verbos de entrega/localización. No elimina el
envoltorio para buscar cualquier sustantivo link/enlace dentro del tema.

Pedir explicar una relación o escribir un poema sigue sin obligación externa;
también se prueban negaciones y pedir una explicación como objeto directo.
Las órdenes indirectas dentro de texto que se traduce no autorizan red. Se
conservan permisos automatic/requested/disabled, procedencia de enlaces, URLs
autorizadas, TLS/SSRF, CSRF/sesiones y aislamiento por propietario.

No hay nueva inferencia obligatoria, filtros temáticos, modelos/prompts nuevos,
cambios de voz/UI/overlays, migración de SQLite ni despliegue remoto. La gramática
es acotada: no se declara comprensión universal de peticiones indirectas.

## Regresiones nuevas y reproducción

Se añadieron sólo tests nuevos a #58 2af5f73 antes de tocar producción:
**5 métodos, 14 subcasos fallidos, 13,543 s**, con observación de la frase exacta.
Después de corregir: **esos 5 métodos correctos en 15,208 s**. Siete peticiones
indirectas ES/EN, discusión/creación sin recurso, negaciones, datos citados,
traducción y aislamiento. La API verifica los terminales, número de generaciones,
consultas e inferencias, no sólo un booleano. No puntúa calidad de respuesta.

Prueba nueva, independiente del corpus anterior (Bash):

```bash
PYTHONPATH=src:tests JARVIS_TEST_RESOURCE_OBSERVATION=1 python3 -m unittest test_indirect_resource_request -q
```

PowerShell:

```powershell
$env:PYTHONPATH='src;tests'
$env:PYTHONIOENCODING='utf-8'
$env:JARVIS_TEST_RESOURCE_OBSERVATION='1'
python -m unittest test_indirect_resource_request -q
```

La línea INDIRECT_OBSERVATION muestra la frase, frame.resource,
source_requirement y resultado API sin cookies/credenciales. Los logs locales
before-final y after quedan bajo .validation, no son informes privados del i7.
Los tests anteriores se ejecutan aparte como controles de no regresión, no como
prueba de haber implementado solicitudes indirectas. Resultados integrados y
SHAs finales se registran en los tres PR.

GGUF/Piper reales, Docker ejecutable y aceptación física del i7 no se deducen
de estas pruebas. La guía física única, tmux, 12 overlays en orden, dotenv/CA,
respaldo y restauración siguen vigentes. No restaurar datos antiguos para
deshacer un cambio de clasificación ni ejecutar un despliegue remoto automático.
