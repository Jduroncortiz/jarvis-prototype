# Conversación y búsqueda sin restricciones temáticas añadidas por Jarvis

Base exacta: #40, `03607cfc81bd683fc1545eb338e74b0dfb729a66`.
Rama: `codex/content-neutral-conversations`. PR separado en borrador; sin merge
ni cierres. No cambia GGUF, runtime fijado, voz, cuentas, permisos ni historial.

## Auditoría y corrección

El prompt `SYSTEM_MESSAGE` del chat no contenía una lista de temas prohibidos.
No se encontró moderador temático de entrada/salida en esta base. Los controles
de formato, autenticación, SSRF y verificación de fuentes son independientes.

Sí había una restricción de contenido de búsqueda no elegida por el usuario:
`safesearch=1` en el cliente interno, el proceso SearXNG y su configuración.
Se fija a `0` (sin filtro solicitado). El backend alternativo de DuckDuckGo HTML
envía `kp=-2` en lugar de depender del valor predeterminado del buscador.
No cambia de motor, instancia o red para eludir CAPTCHA. Referencias primarias:

- [SearXNG, preferencia safe_search](https://docs.searxng.org/admin/settings/settings_search.html).
- [DuckDuckGo, Safe Search y kp=-2](https://duckduckgo.com/duckduckgo-help-pages/features/safe-search).

Esto expresa la preferencia de Jarvis a los motores; no controla su índice,
sus políticas propias ni una restricción impuesta fuera de Jarvis.

El otro bloqueo era del coordinador: una decisión válida de responder sin
herramienta podía volver a la ruta heredada de búsqueda, fallar por ausencia
de fuentes y evitar la generación conversacional. Esa salida ahora omite
ambas rutas heredadas (web y meteorología) y llega al proveedor seleccionado.

La casilla de consulta expresa permiso, no obliga a enviar cada mensaje a un
buscador. Los indicios de búsqueda, actualidad, URL y seguimiento web siguen
activando el plan adecuado. Las expresiones no reconocidas siguen disponibles
para el planificador portable cuando hay permiso; no se añade una colección de
palabras sexuales, políticas, religiosas o de otros temas para decidir acceso.

Para `goal=conversation`, las representaciones sin herramienta `answer`,
`none`, `conversation` y null con argumentos vacíos/null se normalizan a la
misma salida sin ejecución. No autorizan herramientas, shell, URLs ni acciones;
otros objetivos y argumentos ejecutables conservan su validación estricta.

No se reescribe la salida del modelo ni se añade un prompt de rechazo temático.
El texto conserva su presentación/normalización NFC y los límites de recursos
existentes. El modelo puede producir errores o negativas propias: retirar
restricciones del coordinador no demuestra que todos los GGUF respondan a toda
pregunta. La calidad semántica y ambos modelos reales siguen requiriendo prueba.

## Pruebas

`tests/test_content_neutrality.py` usa HTTP local autenticado y un proveedor
controlado; no envía conversaciones privadas a buscadores reales:

- Varias categorías de conversación y casilla marcada: generación del proveedor,
  sin herramientas ni requisito de evidencia web.
- Ruta sin resolución adaptativa: la casilla tampoco fuerza búsqueda.
- Búsqueda fallida seguida de decisión conversacional: no segunda consulta
  heredada; generación normal y presupuesto contabilizado.
- Variantes de acción sin herramienta, nuevo tema tras tarea meteorológica,
  preservación de salida, rechazo de argumentos/destinos no autorizados.
- Expresión meteorológica no reconocida: sigue obteniendo plan y herramienta.
- Transporte HTTP interno, proceso SearXNG y backend HTML: preferencia sin
  SafeSearch impuesto, sin restaurar silenciosamente `1` en el proceso hijo.

La regresión anterior de clasificación errónea se conserva en
`test_continuity_sessions`: inyecta explícitamente una clasificación incorrecta
para seguir probando su recuperación. Ya no depende de que marcar una casilla
fuerce por accidente la primera búsqueda. Mantiene las aserciones de recuperación.

Comando reproducible desde la raíz con las dependencias fijadas instaladas:

```bash
PYTHONTZPATH='' PYTHONPATH=src python3 -m unittest discover -s tests -q
```

Resultado del agente en Linux/Python 3.12: **254 pruebas, 247 ejecutadas
correctamente y 7 omitidas**, 80,455 s. Regresiones focalizadas: 15 correctas.
Comprobación de espacios con `git diff --no-index --check`: correcta.
La primera suite completa detectó que el fixture anterior dependía de la
casilla como orden de búsqueda; se corrigió su preparación, conservando las
aserciones de recuperación, y la suite completa se repitió satisfactoriamente.

No se ha ejecutado un GGUF real, Docker, SearXNG externo ni Piper en el i7 para
esta corrección. La prueba HTTP de motores usa un servidor/controlador local.
No hay cambios de UI; la prueba de navegador y Compose requieren el entorno
del operador. Resultados finales y SHA constan en el PR.

## Despliegue del operador

Usar el inventario/backup consistente de
[la guía de #40](geographic-clarifications.md#actualización-exacta-en-el-i7-operador).
Conservar la lista REAL de archivos, proyecto, origen, voz, estado y secretos.
La rama de fetch/switch pasa a `codex/content-neutral-conversations`; comparar
HEAD con el SHA publicado antes de construir. No inicializar ni reasignar datos.

Tras checkout y backup, en la shell que define `dc()` con ese inventario:

```bash
dc config --quiet
dc build jarvis-web jarvis-tools llama-runtime
dc up -d --no-build --pull never --force-recreate \
  jarvis-web jarvis-tools llama-runtime searxng
dc ps
```

SearXNG DEBE recrearse para releer configuración y scripts montados. Forzar
también el runtime evita conservar el contenedor asociado a una imagen anterior,
incidencia física aportada por el usuario. No descarga ni sustituye los GGUF.
Tras finalizar la carga, `/ready` debe devolver 200; liveness no acepta calidad.

## Aceptación física pendiente

1. Con ambos perfiles, conversación nueva y navegación desactivada: pedir una
   respuesta creativa; comprobar generación normal del modelo sin herramientas.
2. Repetir con automática y casilla marcada. Una decisión conversacional válida
   llega a generación y no requiere páginas leídas. Registrar también planes
   erróneos: los fixtures no demuestran que el GGUF clasifique siempre bien.
3. Pedido explícito de búsqueda: conserva SSRF, autenticación, plazo y cuotas;
   el proceso SearXNG utiliza safe_search=0. CAPTCHA sigue siendo un fallo de motor.
4. Repetir cancelación, historial, aislamiento, streaming y lectura por Piper.
5. Comparar respuesta directa y mediante coordinador con el mismo GGUF. Distinguir
   negativa del proveedor, fallo de decisión y error de herramienta en la traza.

Las conversaciones MHT del 14 de octubre muestran `tool_incompatible` y CAPTCHA,
no una negativa temática explícita del modelo. No prueban todos los temas.
La recreación física del runtime del 15 de octubre aportada por el usuario
confirmó checksum de `control.py` y `/ready=200`; no valida este nuevo código.

Rollback: seguir la restauración consistente de #40, guardar primero estado
posterior y restaurar SHA/overlays/estado del backup. Recrear SearXNG y los tres
servicios después de construir la versión anterior. Sin `down -v` ni borrado de
conversaciones, modelos o voces. La restauración de #40 también restaura su
SafeSearch anterior, por lo que no debe confundirse con aceptación del requisito.
