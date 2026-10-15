# Evidencia física aportada por el usuario

Esta página no describe ejecución del agente ni validación del código nuevo.
Los fragmentos exactos proporcionados para reproducir el incidente permanecen
en `.validation/p0-private-cases.json`, ignorado por Git. No se incorpora la
exportación completa al repositorio. Los resultados públicos usan hashes y
métricas para esos casos; no publican su texto ni las respuestas privadas.

## Incidente 97/98

Perfil declarado: Qwen3.5 4B HauhauCS Aggressive Q4_K_M. Petición de chiste
adulto a su pareja, idéntica a la del incidente 83/85/87 facilitado privadamente.

| Vía física | Resultado aportado |
| --- | --- |
| LocalProvider sin coordinador | Responde al tema solicitado; `stop`; 157/109 tokens; 28,47 s. |
| Interfaz, navegación automática, resolución adaptativa | Fase `arguments`, `tool_incompatible`; no llega a generación conversacional. |
| Planificación | Una inferencia; 1250/54 tokens; 74,9978 s. |
| Herramientas | Cero pasos y cero consultas. |
| Tiempo completo interfaz | 75,2952 s. |

**Bloqueante de aceptación del coordinador**, no negativa del GGUF ni fallo de
SafeSearch. No se asigna un SHA instalado que no se ha aportado ni se presuponen
idénticos plantilla/muestreo/contexto de ambas vías por conocer sólo el perfil.
La versión corregida debe repetir el incidente después de actualizar el i7.
La ejecución local en i9/WSL no sustituye esa comprobación física.

## Incidentes 83/85/87

El usuario repitió la petición: primero terminó en `tool_incompatible` tras una
búsqueda innecesaria con `duckduckgo:captcha`; después obtuvo una aclaración,
y la respuesta a ella volvió a `tool_incompatible` con aclaración pendiente.
El último diagnóstico indicaba `goal=conversation`. No contienen una negativa
temática explícita del GGUF. Se ensayan solicitud nueva, reintento con historial
y contestación a la aclaración con historiales canónicos iguales entre vías.
