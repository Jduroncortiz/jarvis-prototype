# Informes de coordinación

Datos exclusivamente sintéticos del corpus fijado en
`tests/fixtures/current-turn-corpus.json`. No contienen cuentas ni historiales
del usuario. Los GGUF son reales; las herramientas meteorológicas son fixtures
y la búsqueda devuelve un fallo controlado. No son pruebas Docker/i7.

Se conserva la entrada efectiva al adaptador, muestreo cuando fue instrumentado,
tokens, truncamientos, acciones, códigos de fallo y respuesta del corpus. No se
conservan salida bruta de decisiones rechazadas ni razonamientos del modelo.
`manual_scores: null` significa que falta puntuación humana: `stop` no acepta
calidad. La revisión cualitativa del agente está en la página de validación.

| Archivo | Revisión y propósito |
| --- | --- |
| `two-pass-4b.json` | Exploración: planificación y generación separadas; incluye seis timeouts de 14 turnos. |
| `before-current-request-priority-4b.json` | Exploración anterior a priorizar la solicitud literal al final; incluye respuestas repetidas/incompletas. |
| `before-advice-gate-4b.json` | `b4cbb3e`: 14 turnos; consejo sustituido por previsión en un seguimiento. |
| `final-4b.json` | `926bd43`: 14 turnos, gate de entrega de datos; aún tenía defectos creativos. No es la revisión final del PR. |
| `creative-retest-4b.json` | `7785b76`: repetición sólo de los cuatro turnos creativos tras aclarar la instrucción de escritura. |
| `before-action-first-15b.json` | `5500704`: 14 turnos con el 1,5B, incluidos cinco errores de decisión y aclaraciones innecesarias. |
| `action-first-15b.json` | `68558d9`: corpus completo de 14; un truncamiento y varios fallos semánticos conservados. |
| `action-first-4b.json` | `4509afd`: corpus completo de 14; dos truncamientos creativos y adaptación de consejo parcial. |
| `brief-creative-4b.json` | `dc98ea5`: sólo cuatro turnos creativos; texto completo y versión más breve, sin truncamiento. |
| `brief-creative-15b.json` | `dc98ea5`: sólo cuatro turnos creativos; siguen truncamiento inicial y respuestas insuficientes/repetidas. |
| `separate-ablation-15b.json` | `dc98ea5` más override transitorio de `PortableDecider.call` con `inline_allowed=false` en el evaluador: 14 turnos, no adoptado como arreglo. No es ejecución inalterada del head. |
| `ttft-4b.json` | Sonda SSE adicional sobre la entrada sintética de `926bd43`, no repetición del corpus. |
| `ttft-15b.json` | Sonda SSE adicional sobre la entrada sintética de `68558d9`, no repetición del corpus. |

Los informes posteriores incluyen `code_sha`; no atribuir los informes de
exploración anteriores al head final. Véanse los resultados y limitaciones en
[validación](../current-turn-validation.md).
