# B: transporte, aborto y recuperación

Rama `codex/turn-transport-recovery`, encadenada a A
`202fefd663c812a8983eaf40841f91ffed80b6bb` (#52). #51 no se modifica.
[Diseño e investigación](mobile-recovery-voice-design.md).

## Hechos y causas

El MHT privado autorizado confirma mensajes 137/138, respuesta `pending`,
navegación `planning` y request ID transcrito por el usuario. La captura muestra
controles deshabilitados. No identifica el timer causante del aborto, ni un
fallo del GGUF. No se publican el MHT, la captura ni el historial privado.

En la base, cerrar el lector SSE cierra el generador, que cancela el turno.
Se reproduce con un lector HTTP real y proveedor controlado lento; no se
atribuye automáticamente ese mecanismo al incidente físico. Los GET del
historial usan SQL corto y un snapshot del lock de identidad, no esperan al
slot de inferencia; se comprueba durante planificación/generación >8 s.

## Corrección

Un único worker de turno, bajo el slot y deadline existentes, publica en un
canal acotado (256 eventos/256 KiB). El cierre del suscriptor solo lo separa;
el trabajo aceptado sigue persistiendo. No hay comandos, socket Docker ni
privilegios nuevos. Hasta 16 canales recientes; clientes lentos reciben
`reconcile`, nunca un falso `done`. Revocación de sesión se verifica tanto
en productor como suscriptor. Un reintento explícito con la misma clave/owner/
conversación no duplica inferencias ni mensajes y rechaza otro contenido.

GET conserva 8 s. Razones: `client_get_timeout`, `client_watchdog`,
`explicit_cancel`, `view_left`, `background`, `stream_closed`, `network_error`,
`subscriber_lag`. Estado visible comprensible; códigos y milisegundos quedan
en diagnóstico privado acotado, con esquema cerrado. Sin prompts, contraseñas,
cookies, audio ni excepciones brutas en logs generales. Cada actualización de
evidencia preserva esos diagnósticos frente a escrituras concurrentes.

No se reenvía automáticamente un POST incierto. Se consulta la conversación
con submission/request ID existentes y se recuperan texto/terminal persistidos.
Recuperar estado y cancelar siguen disponibles. Los GET fallidos reintentan
al estar visible; polling se detiene al salir/ocultar. Reconciliar aparta el
render directo del SSE para no sumar deltas a un snapshot ya actualizado.
Salir o pasar a segundo plano libera audio/micrófono, no cancela texto por
el mero cierre de vista. Logout/revocación y cancelación explícita sí cancelan.
El watchdog conserva el plazo configurado +30 s de gracia del cliente; no se
amplió el deadline del servidor ni los timeouts generales.

## Reproducir

```powershell
$env:PYTHONPATH='src;tests'
python -m unittest test_turn_transport test_multiuser test_continuity_sessions test_adaptive_sessions
$env:JARVIS_TEST_TRANSPORT='1'
python tests/browser/serve_chat_navigation.py
# Otro terminal; fixture nuevo para cada archivo:
cd tests/browser
node turn_recovery.cjs
node transport_compare.cjs after
```

Proveedor **controlado**, plan con 9 s de espera y 45 deltas separados 250 ms.
No es el GGUF 4B ni su calidad. La pregunta aportada se ejecuta en modo
automático/desactivado sin imponer herramientas: el plan controlado propone
answer; los GET no deben heredar la espera. Corte real del reader, respuesta
perdida, GET retrasado >8 s, recarga/atrás y watchdog (solo timer de test acelerado).
Regresiones: 31 pruebas OK (52,752 s); incluyen >8 s de desconexión, cancelación,
revocación, aislamiento, replay y esquema de diagnóstico. Suite completa al
integrar C; no se declara ejecutada por separado aquí.

Para comparar antes, extraer `202fefd663c812a8983eaf40841f91ffed80b6bb`
en carpeta aislada (sin estado), ejecutar **el mismo fixture actual** con
`PYTHONPATH=<copia-A>/src;tests` y `node transport_compare.cjs before`.
No cambiar ramas publicadas ni copiar datos personales. Informe y métricas
[antes](turn-recovery-evidence/compare-before.json),
[después](turn-recovery-evidence/compare-after.json),
[casos completos](turn-recovery-evidence/result.json) y
[vídeo sintético](turn-recovery-evidence/mobile.webm).

Medición puntual Windows/i9 con exactamente el mismo proveedor controlado:
antes, reader cerrado → `cancelled`, 0 caracteres, 9,276 s; después → `stop`,
620 caracteres, 21,255 s. Se conserva el trabajo, no se hace más rápida la
generación simulada. Máximo de snapshots: 41,3 ms/40 muestras antes,
39,6 ms/92 después; no son p95 ni inferencia real. La pregunta aportada:
automático 21,768 s, GET abortado a 8001 ms registrado y recuperación sin POST
duplicado; desactivado también completa sin herramientas obligatorias.
No se atribuye ese coste controlado de plan (9 s) a los GGUF ni al i7.

## Límites

Host local Windows/i9-12900H (14 cores/20 threads). Los GGUF existen, pero los
binarios fijados disponibles son Linux; no hay llama/Piper/ONNX Runtime nativos
Windows instalados, ni Ubuntu WSL registrado (solo Docker Desktop).
No se reconfiguró WSL ni se cambió de modelo para obtener una aceptación.
Repetir con ambos GGUF reales y el i7, además de Android/red real, sigue pendiente.
No se declara qué causó el MHT ni que su rendimiento esté corregido.

Mantener los 12 overlays, entorno `.env.local`, CA/HTTPS, cuentas, biblioteca,
perfiles y voz según guía integrada de C; sudo Docker y checkout umask 022.
Sin merge, cierres, despliegue remoto ni cambio de comportamiento de contenido.
