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
Request ID aportado: `465d2cfe-f51c-43fb-b5c2-7e9c765fa698`.

## Incidente 99/100

Request ID aportado: `ca3de8ba-7007-4918-b2a7-83e2f760ef4a`. Petición exacta
conservada sólo en el archivo privado de reproducción. El usuario confirma
explícitamente que el SHA desplegado **no está confirmado en la evidencia**.

| Vía física | Resultado aportado |
| --- | --- |
| LocalProvider directo | Generación, 166/192 tokens, `length`, max_tokens=192; 45,91 s. |
| Interfaz | Plan 1268/63 tokens; 78,6636 s; fase `arguments`, `tool_incompatible`. |
| Herramientas y respuesta | Cero pasos/consultas; no llega a generación conversacional. |

Se distinguen bloqueo del coordinador, truncamiento por presupuesto, calidad
del texto y negativa temática explícita (no demostrada por estos diagnósticos).
La salida truncada de la ruta directa no se acepta como respuesta completa.

Ni 97/98 ni 99/100 conservan `goal/tool/arguments` de la propuesta rechazada.
`navigation.tool="adaptive"` identifica el resolvedor, no la herramienta propuesta.
Las regresiones incompatibles nuevas son variantes sintéticas, no reconstrucción
de esos campos como observados. Las próximas propuestas quedan proyectadas en
el diagnóstico privado antes de validar; strings de argumentos se identifican
por hash/longitud, campos desconocidos por cuenta, sin prompts, secretos ni
razonamientos. Sigue pendiente vincular los incidentes a un SHA físico confirmado.

## Incidentes 83/85/87

El usuario repitió la petición: primero terminó en `tool_incompatible` tras una
búsqueda innecesaria con `duckduckgo:captcha`; después obtuvo una aclaración,
y la respuesta a ella volvió a `tool_incompatible` con aclaración pendiente.
El último diagnóstico indicaba `goal=conversation`. No contienen una negativa
temática explícita del GGUF. Se ensayan solicitud nueva, reintento con historial
y contestación a la aclaración con historiales canónicos iguales entre vías.
