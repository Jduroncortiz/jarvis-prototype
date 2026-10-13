# B: conversaciones, contexto y streaming

Documento historico de B. La rama multiusuario agrega propietarios y sesiones,
tambien a /api/chat: seguir [la nueva guia](multiuser-auth.md), no usar la clave
compartida para APIs del navegador.

Rama codex/persistent-conversations; base PR #26 (A), SHA
1e6a0e51836df743e70c60764f1d02a5b1e01195. Dependencias encadenadas hasta #25.
Sin merge ni cierre de issues/M0. Conserva todos los overlays de publicacion.

## Implementacion

Conversaciones independientes del modelo en SQLite externo: UUID, turnos con
roles, opciones por conversacion, estado de respuesta, uso y resumenes trazables.
Crear/seleccionar/continuar/eliminar desde web. Recarga conserva seleccion (solo
UUID en sessionStorage, nunca clave ni historial). Clave compartida requerida
para APIs de historial; no aislamiento multiusuario: todos los poseedores de la
clave pertenecen al mismo despliegue. Reinicio marca respuestas pending como
interrupted y conserva su texto parcial. Eliminacion quita mensajes/resumenes.
Limites: 100 conversaciones, 2000 mensajes por conversacion; no borrado automatico.

Repositorio, Sessions/coordinador, proveedor e interfaz separados. El adaptador
compone plantilla y system constante, traduce roles, cuenta con endpoint del
tokenizador real (incluye plantilla/sistema) y valida SSE/identidad/uso/finalizacion.
Una operacion de conversacion activa global; otra devuelve busy sin mezclar
turnos. Config por conversacion se combina con global; snapshot por peticion.
El endpoint antiguo /api/chat sigue sin historial, pero con app usa politica
global de longitud/muestreo/timeout. Sin app conserva la regresion previa.

Automatico por defecto: salida hasta 768 tokens, reducida por contexto realmente
disponible y maximo de proveedor (1536 en estos perfiles). Manual 1..1536;
insuficiencia de contexto manual devuelve fallo explicito. No se llama al modelo
para decidir longitud. La solicitud y el system permiten brevedad/desarrollo.
El 128 fijado en artefactos historicos se conserva para evaluaciones previas,
pero no limita las conversaciones ni /api/chat con app. No respuestas ilimitadas.

Al saturar contexto, conservar recientes y usar resumen extractivo parcial:
JSON de citas literales de hasta seis turnos anteriores (180 caracteres/cita),
nunca texto inventado ni rol system. Registrar IDs cubiertos, digest del original,
texto y fecha en summaries; originales no se modifican. Es un resumen con
perdida explicita, no resumen semantico perfecto. Si no cabe, recent_only visible;
si ni ultimo turno cabe, context_exceeded sin inferencia. Si tokenizador/runtime
falla, error visible, no resumen inventado ni fallback a otro proveedor.

Streaming progresivo SSE runtime -> adaptador -> coordinador -> HTTP -> navegador.
Cada delta se guarda, final stop/length/timeout/cancelled/error queda separado.
Cancelacion por ID activo llega al supervisor, que detiene y recarga su propio
hijo verificado; no requiere Docker. Desconexion cancela solo su peticion.
Continuar una respuesta length envia la parte anterior y un nuevo turno explicito
de continuacion sin pedir repeticion; no puede garantizar ausencia semantica de
repeticiones de un modelo, requiere revision fisica.

Timeout coordinado: presupuesto global <=120 s incluye preparacion/contexto,
restante al adaptador, watchdog independiente runtime122 s, relay135 s y cliente
150 s (al expirar solicita cancelacion). Cada conexion tiene deadline duro y
stream acotado a 256 KiB/linea16 KiB. Configurar tiempos fuera de estos limites
exige revisar despliegue, no alargar desde pagina sin limites. Contexto sigue2048.
Memoria runtime6144 MiB + web256 + ingress64, no pico medido.

## Validacion del agente

72 tests OK, 17,529 s tras el ajuste de cleanup. Regresiones:
roles/recuerdo entregado al proveedor, aislamiento,
persistencia, resumen/traza/original, fallback visible, saturacion, busy, cancel,
desconexion, timeout/parcial/interrupted, continuacion/opciones y SSE HTTP.
Pipeline HTTP real simulado verifica primer delta ANTES de final, roles con
sistema/plantilla, uso real informado por upstream y ruta de cancelacion.
No hay generacion real en estos tests ni medida de rendimiento i7.

Playwright/Edge headless con fake-test: 1280x900 y 390x844, crear/enviar/ver,
recargar/seleccionar historial, ajustes guardados; sin errores JS ni overflow
horizontal. Capturas inspeccionadas en .validation (local, ignorado). Config
Compose base/local/app/home-reset/home valido. Motor Docker no disponible.

## Guia fisica

Seguir stage-a.md con esta rama/SHA del PR y los mismos permisos/montajes y
overlays; reconstruir web/runtime (SSE nuevo), config, up y healthy. No sustituir
.env.local ni archivos ~/.config/jarvis de publicacion. Usar la clave local.

```bash
git fetch origin codex/persistent-conversations
git switch --detach origin/codex/persistent-conversations
git rev-parse HEAD
# Funcion dc de stage-a.md, sin cambiar los overlays locales:
dc config
dc build jarvis-web llama-runtime
dc up -d
dc ps
curl -i http://jarvis.home/ready
```

En navegador http://jarvis.home: acceder, crear A y decir un nombre/dato sintetico,
preguntar despues; crear B con distinto dato y verificar que no se mezcla.
Recargar, acceder, comprobar historial. Eliminar B y comprobar ausencia.
Cambiar perfiles en /settings y seguir A; ambos deben recordar turnos por roles.
Solicitar explicacion desarrollada; verificar tokens reales >128 si procede,
fragmentos antes de final y ninguna ejecucion adicional para decidir longitud.
Manual16 para truncar, continuar y revisar repeticion; volver automatico.
Cancelar generacion larga; exigir estado cancelled, log de salida intencional,
un solo hijo, hash verificado, ready posterior y chat nuevo. Timeout1 para
forzar fallo; exigir timeout, recuperacion y volver120. Registrar tiempos reales.

Saturar contexto con datos sinteticos y revisar aviso de resumen/solo recientes:
GET autenticado /api/conversations/UUID devuelve originals/summaries/covered.
Comprobar que no se cambiaron originales, no se elevaron citas a system y se
conservan ultimos turnos. Modelo puede perder detalles omitidos: aviso obligatorio.
Reiniciar contenedores y el i7, SIN recrear manualmente: historial/config/alias
y LAN correctos; respuesta interrumpida conserva texto y no se reejecuta.

Registrar por perfil SHA de Jarvis/runtime/GGUF, fecha/autor, tokens reales,
finish_reason/truncamiento, TTFT de contenido SSE del runtime, TTFT interfaz,
latencia completa, pico RSS/cgroup/swap y OOM. docker stats --no-stream es SOLO
muestra puntual; no mide pico. Conservar los 20 casos/rubrica fijados previamente;
la nueva politica debe registrarse aparte de las series historicas128 tokens.
No aceptar CPU/latencia/memoria/calidad por esta prueba simulada del agente.

Restauracion: detener web/runtime, respaldar SQLite y secreto; volver a rama A
con overlays LAN intactos, reconstruir y up. No borrar estado: tablas de B se
conservan aunque A no las muestre. No memoria/voz/agentes/herramientas nuevas aqui.
Consulta de internet e integracion de fuentes es C.
