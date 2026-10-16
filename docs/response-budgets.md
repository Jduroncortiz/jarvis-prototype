# B: longitud, plazos y continuación acotada

Depende de A `codex/clean-response-speech` (#45), y por ella del SHA exacto
de #44. Rama `codex/response-budget-continuations`, PR separado en borrador.
No cambia cuentas, modelos, contexto 2048, Piper, secretos ni overlays.

## Investigación: motivos distintos

Hechos del código base: perfiles con salida predeterminada 128 para llamadas
sin opciones, pero Sessions ya elegía hasta 768 en automático; el adaptador
envía el límite elegido. No es correcto atribuir todos los cortes a 128.
`finish_reason=length` es límite de salida; `timeout` es plazo, `cancelled`
cancelación y `context_exceeded` contexto insuficiente. EOF/transporte no
equivale a EOS. Los parciales y el motivo real se conservan, sin cierre inventado.
La evidencia física anterior de #44 fue un timeout, no prueba de `length`.

## Contrato

- Automático: objetivo por extensión estructural, no por tema ni nueva
  planificación: breve 256, ordinario 768, desarrollado hasta 1536; cifras
  explícitas de palabras/párrafos/líneas ajustan el objetivo. Es una estimación,
  no garantía de extensión. Siempre manda el menor límite administrativo,
  del proveedor y del contexto contado con la plantilla real.
- Primer bloque hasta 512 tokens; hasta dos continuaciones automáticas solo
  tras `length` con contenido y uso confirmado, dentro de aquel objetivo agregado,
  contexto, cuotas de inferencia y **el mismo deadline**. Sin cambio de muestreo.
  La continuación conserva todos los roles/instrucciones seleccionados. Si no
  caben, para; no resume/omite instrucciones silenciosamente para continuar.
- No se continúa EOS, cancelación, timeout, fallo ni consumo desconocido. Una
  continuación repetida se detiene y no duplica texto. Prefijo/sufijo exacto se
  solapa sin añadir frases. Máximo 16 KiB agregado. La continuación se entrega
  tras comprobar su progreso; el primer bloque sigue siendo progresivo.
- Manual conserva el límite elegido (incluidos 192 tokens), sin auto-continuar.
  «Continuar desde el corte» sigue siendo una petición explícita nueva y privada,
  incluso después de recargar. Idempotencia opera sobre todo el turno, no cada
  bloque. El mismo texto con identificador nuevo sigue siendo válido.
- Métricas privadas `generation.attempts`: fase, índice, límite, timeout real,
  tokens confirmados, motivo y segundos; total en `total_seconds`, planificación
  en `resolution.inference_usage`. Un consumo no confirmado permanece `null`.
  No sumar intentos parciales como si fueran un total conocido.

Se conserva estándar 120 s. `deadline_mode=extended` es optativo por usuario o
conversación; `extended_timeout` predeterminado/techo inicial 300 s. El administrador
puede reducir ese techo sin tocar preferencias guardadas. Precedencia habitual
conversación > usuario > defaults, limitada siempre por administración/proveedor.
No se amplía una tarea de herramientas agotada ni se renueva el plazo por bloque.

## Auditoría de capas

| Capa | Control |
| --- | --- |
| Interfaz | estándar/extendido explícitos; cancelación de seguridad +30 s, máximo 330 |
| Relay TCP/TLS | techo de conexión 330 s; no se renueva al recibir fragmentos |
| Sessions | un monotónico absoluto incluyendo planificación, tokens y generación |
| Adaptador | conexión/TLS/cabeceras/lectura bajo NetworkDeadline; techo 300 |
| Runtime | cabecera interna fija de saldo en ms, validada y acotada; watchdog máximo 302, llamadas antiguas 122 |
| Activación | conserva su propio control/carga; no confundir con plazo de generación |

La cabecera no autoriza destinos ni acciones. El runtime sigue sin puerto LAN.
Los permisos, SSRF y cuotas de herramientas se conservan. El control técnico
no demuestra que el 4B vaya a completar una respuesta dentro de 300 s.

## Comprobaciones y aceptación pendiente

```bash
PYTHONPATH=src:tests python3 -m unittest test_response_generation test_conversation_completion test_task_deadlines test_persistent_settings -v
PYTHONPATH=src python3 -m unittest discover -s tests -q
PYTHONPATH=src:tests JARVIS_TEST_LENGTH=1 python3 tests/browser/serve_chat_navigation.py
# Otro terminal, desde tests/browser: node response_budget.cjs
git diff --check
```

Regresiones controladas: EOS, length, 192 manual, repetición, agregado, contexto,
uso desconocido, timeout/cancelación, recarga/idempotencia, 237 s anteriores y
proveedor lento de #43, aislamiento y cuotas de #44. Reloj simulado no es latencia.

Resultados locales: 41 focalizadas correctas, 11,237 s en Windows; Edge real
1280×900 y 390×844 correcto (continuación en un turno, 192 manual, recarga,
preferencias extendidas, sin overflow/errores JS). Ambas configuraciones Compose
correctas y diff correcto. La primera suite Windows ejecutó 364 pruebas con dos
fallos: una expectativa antigua de cabeceras (actualizada al contrato A) y una
carrera socket/watchdog que liberaba el ID antes de cancelar. Se corrigió la
ruta de timeout sin relajar la aserción de reinicio; 26 pruebas del grupo pasan.
La repetición completa Ubuntu WSL/Python3.12 ejecutó 364 pruebas en 160,692 s:
357 correctas y siete omitidas por CLI Compose ausente. No se acepta
la suite original como verde ni se oculta el incidente HTTP Windows de #43.
Daemon Docker ausente: imágenes, reinicio y GGUF reales de esta revisión
pendientes. Las pruebas sintéticas no aceptan calidad ni rendimiento del 4B.

Experimento de contexto mayor: **no adoptado**. Ambos perfiles permanecen 2048.
Ensayar 4096 solo con un proceso/modelo aislado del despliegue y comparar entrada
efectiva, memoria máxima, TTFT, tiempo total, calidad y errores con ambos GGUF.
No cambiar el registro de perfiles ni readiness para afirmar compatibilidad.
La ampliación y rendimiento en el i7 quedan pendientes de esa medición.

## Actualizar, verificar y restaurar

Usar [el procedimiento de A](response-reading.md#operador-actualización-y-restauración)
con esta rama/SHA, respaldando antes de actualizar. Reconstruir **jarvis-web,
jarvis-ingress y llama-runtime** con proyecto, `.env.local`, origen y todos los
overlays reales. Mantener voces/modelos, no bootstrap ni `down -v`. No hace falta
migrar SQL; campos JSON adicionales se rellenan por defecto sin borrar valores.
No se ha ejecutado despliegue remoto.

```bash
dc config --quiet
dc build jarvis-web jarvis-ingress llama-runtime
dc up -d --force-recreate jarvis-web jarvis-ingress llama-runtime
curl -fsS http://127.0.0.1:8080/health
curl -fsS http://127.0.0.1:8080/ready
sha256sum src/jarvis/core/sessions.py src/jarvis/core/response_generation.py deploy/relay.py deploy/runtime.py
dc exec -T jarvis-web sha256sum /app/src/jarvis/core/sessions.py /app/src/jarvis/core/response_generation.py
dc exec -T jarvis-ingress sha256sum /app/relay.py
dc exec -T llama-runtime sha256sum /app/runtime.py
```

Confirmar rutas con los Dockerfiles si el operador usa una imagen personalizada.
En ambos GGUF: breve/extendido, manual192, generación normal, timeout, cancelar,
continuar y recargar. Registrar todos los cortes y fallos, tokens reales por fase,
TTFT y tiempo total separados; muestrear `docker stats --no-stream`, no llamarlo
pico absoluto. Comprobar que agradecimiento/cambio de tema no repiten herramientas.
Comparar el 4B con igual entrada/muestreo antes/después, no aceptar por HTTP200.
Restauración: detener escritores, guardar copia posterior, volver a SHA e imágenes
anteriores y lista de overlays anterior; estado exacto desde backup consistente,
conservando aparte los turnos posteriores. Los modelos/voz nunca se borran.
