# Jarvis Prototype

Delegación de programación optativa, todavía sin aceptación física:
[diseño y límites de admisión](docs/coding-tasks-design.md),
[servicio persistente](docs/coding-tasks-backend.md),
[web y Telegram/OpenClaw](docs/coding-tasks-workflow.md),
[instalación, evidencia y restauración](docs/coding-tasks-deployment.md).
Desactivada por defecto; no modifica el despliegue existente automáticamente.

Antes de medir #54 o actualizar #55–#57: [guía física única, runner corregido,
tiempos y restauración](docs/web-physical-validation.md).
[Procedencia de fuentes, cierre tras limpieza y recuperación: alcance y pruebas](docs/source-obligations-recovery.md).
[País y nombre geográfico: contrato, consultas externas y seguimiento](docs/weather-country-contract.md).
[Cometido y procedencia por turno](docs/turn-intent-recovery.md);
[recuperación visible y voz, pruebas y guía física](docs/turn-visibility-recovery.md).

Iteración sobre #54: [métricas, búsqueda y coordinación; referencia y límites](docs/web-efficiency.md).
[Entrega integrada C, pruebas, muestra de voz y aceptación pendiente](docs/web-resolution-delivery.md).

Correcciones encadenadas sobre #51: [navegación móvil, recuperación de turnos y
voz progresiva; pruebas y guía de 12 overlays](docs/mobile-recovery-voice.md).
PR en borrador, sin despliegue remoto; aceptación física Android/i7 pendiente.

Reorganización UI/UX sobre #50: [Conversación y Ajustes por rol, pruebas y
actualización/restauración](docs/ui-workspace.md). PR independiente en borrador;
no modifica motores ni contratos API. Validación física de esta UI pendiente.

Iteración sobre #47: [diseño, evidencia del usuario y actualización sin perder
overlays](docs/language-voice-library-design.md). Preferencias independientes
de interfaz y respuesta: [idiomas por cuenta](docs/per-user-languages.md).
Voz semidúplex con VAD local: [sesión continua y límites](docs/continuous-voice.md).

Lectura sin anotaciones del coordinador: [entrega A y restauración](docs/response-reading.md).
Longitud y continuaciones dentro de un plazo absoluto: [entrega B](docs/response-budgets.md).
Compositor de voz optativo, reconocimiento exclusivamente local y transición
HTTPS: [entrega C, validación y restauración](docs/voice-conversation.md).

Conversación sin cuotas de herramientas heredadas y recuperación explícita de
parciales: [corrección, límites y validación física](docs/conversation-completion-delivery.md).

Corrección de #43: [plazo original de petición, cambio de tarea e investigación
separada del aborto HTTP Windows](docs/task-deadline-correction.md).

Corrección separada de #42: [progreso de aclaraciones, pruebas y actualización
con restauración](docs/clarification-progress-delivery.md). Detener un bucle no
equivale a resolver la petición ni a una negativa del modelo.

Continuación de contexto y suficiencia de #42: [roles, datos del día correcto,
comparaciones GGUF y aceptación física separada](docs/coordinator-context-validation.md).
El bloqueo conversacional y la calidad/rendimiento tienen estados de aceptación
independientes; ambos requieren sus propias comprobaciones en el i7.

Continuación P0 de #42: [correcciones, comparaciones con ambos GGUF y
guía de reproducción física](docs/coordinator-p0-validation.md). El PR sigue
en borrador: hay fallos semánticos registrados y validación Docker/i7 pendiente.

Corrección amplia sobre #41: [turno actual, reutilización de evidencia y guía
física de actualización/restauración](docs/current-turn-coordination.md).

Corrección independiente de #40: [conversación sin puertas de herramientas
y preferencia de búsqueda sin SafeSearch impuesto](docs/content-neutrality.md).

Corrección de #39: [identidades geográficas, aclaraciones sin inferencia,
español/UTF-8 y estados de voz separados](docs/geographic-clarifications.md).
Incluye evidencia física del usuario, reproducción local con el 4B,
muestras Piper y guía de actualización/restauración. Validación Docker/i7 de
esta corrección pendiente; M0 e issues no se cierran automáticamente.

Entrega Internet encadenada: [meteorologia estructurada](docs/internet-weather.md).
Segunda entrega: [SearXNG privado y lectura publica](docs/internet-search.md).
Entrega integrada: [coordinacion, pruebas y actualizacion/restauracion del i7](docs/internet-delivery.md).
Pruebas locales y consultas externas no sustituyen validacion Docker/i7.
Coordinacion adaptativa optativa: [diseno previo](docs/adaptive-design.md) y
[entrega, comparacion y restauracion](docs/adaptive-delivery.md).
Correccion de [continuidad, tareas privadas e idempotencia](docs/continuity-delivery.md).
Lectura opcional [por voz local CPU](docs/voice-delivery.md), con [muestras](docs/voice-samples/README.md),
artefactos fijados. El usuario confirma escucha correcta de Piper en el i7;
naturalidad, rendimiento y aceptación de esta corrección siguen pendientes. No instala dos motores
por defecto ni incorpora microfono, reconocimiento o fallback a nube.

Plataforma modular de asistente personal para ejecutar en equipo propio mediante Docker Compose. Jarvis recibirá peticiones, recuperará contexto y ejecutará tareas con herramientas autorizadas. Voz, agentes especializados y conexiones externas se incorporarán por fases.

**Estado de esta rama:** autenticacion multiusuario, preferencias e historial
privados, administracion y HTTPS local optativo; pendiente de validacion fisica.
Incluye las entregas A-C de #28 y conserva el proveedor ficticio.
Evidencia historica: el usuario ha validado build, arranque, salud, chat e interfaz
en el i7 con SHA `f45c0a2af551dfd06a384955895b0c3cfdcb7957`.
M0 sigue abierto por datos y permisos pendientes; no hay benchmark de inferencia.

Equipo inicial: Intel Core i7-3770, 16 GB RAM, sin dependencia de GPU. Las RPi podrán incorporarse como terminales o nodos auxiliares tras evaluación. Gmail, Telegram y n8n son integraciones opcionales.

## Documentación

- [Alcance y primera demostración](docs/scope.md)
- [Arquitectura y estructura propuesta](docs/architecture.md)
- [Hoja de ruta M0–M6 y 21 tareas](docs/roadmap.md)
- [Decisiones y cuestiones pendientes](docs/decisions/README.md)
- [Despliegue previsto](docs/deployment.md)
- [Evaluación y aceptación](docs/evaluation.md)
- [Primera entrega ejecutable](docs/first-executable-delivery.md)
- [Propuesta de conversacion local por CPU](docs/local-cpu-proposal.md)
- [Entrega local CPU y validacion fisica pendiente](docs/local-cpu-delivery.md)
- [Perfiles CPU, prueba 4B y acceso estable](docs/model-profiles-delivery.md)
- [Acceso LAN optativo por jarvis.home y restauracion](docs/lan-home.md)
- [Plan de funciones independientes del modelo](docs/next-stage-plan.md)
- [A: Configuracion persistente y activacion](docs/stage-a.md)
- [B: Conversaciones, contexto y streaming](docs/stage-b.md)
- [C: Consulta web y validacion integrada](docs/stage-c.md)
- [Multiusuario: actualizacion, HTTPS y restauracion en el i7](docs/multiuser-auth.md)
- [Chat progresivo y estados de navegacion](docs/chat-navigation-fixes.md)
- [Propuesta de buscador general autohospedado](docs/general-search-proposal.md)
- [A: activacion asincrona y estado confirmado](docs/model-activation-state.md)
- [B: reloj local y pertinencia de fuentes](docs/local-tools-relevance.md)
- [C: interfaz compartida, QA y restauracion](docs/coherent-interface.md)

## Empezar

Resolver T01–T03 de M0: casos de uso, inventario y autonomía/privacidad/presupuesto. Después implementar las tareas según sus dependencias. Cada issue contiene entregable y criterios de aceptación. El objetivo de la primera demo es conversar por texto, guardar una preferencia, reiniciar, recuperarla y crear una nota verificable.

## Primera entrega ejecutable

Iteración posterior a #47, todavía en borrador: [idiomas personales](docs/per-user-languages.md),
[voz continua](docs/continuous-voice.md) y [biblioteca de modelos y guía integrada](docs/model-library.md).
La evidencia física del usuario confirma #47 y HTTPS; no acepta automáticamente
la precisión, latencia o funcionamiento de estas tres entregas nuevas.

La base contiene una entrega acotada de T04-T07: interfaz web de texto,
coordinador, adaptador de modelos, proveedor ficticio determinista en modo de
prueba, endpoint `/health`, registros JSON y Docker Compose.

Arranque rapido de un despliegue NUEVO de prueba (no sobre los overlays del i7):

```bash
export JARVIS_PUBLIC_ORIGIN=http://127.0.0.1:8080
docker compose build jarvis-web jarvis-ingress
docker compose run --rm --no-deps jarvis-web python -m jarvis.bootstrap
docker compose up -d
curl http://localhost:8080/health
# Abrir http://127.0.0.1:8080/login con la cuenta creada interactivamente.
# /api/chat tambien exige sesion, CSRF y Origin; no acepta la antigua clave.
```

Pruebas automatizadas:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --only-binary=:all: --require-hashes -r requirements.auth.txt
python -m pip install --only-binary=:all: --require-hashes -r requirements.tools-local.txt
python -m pip install --only-binary=:all: --require-hashes -r requirements.reader.txt
PYTHONPATH=src python -m unittest discover -s tests
```

El proveedor del Compose basico no es IA real. Solo valida que interfaz, coordinador y
adaptador estan conectados sin APIs externas ni dependencia de GPU.

El Compose basico conserva `fake-test`. Esta rama anade el proveedor real
`llama-cpp-local` mediante `docker-compose.local.yml`: ver la guia enlazada
para descargar/verificar el GGUF y construir. El usuario confirma build, healthy,
readiness interno y chat Qwen2.5 en el i7 con SHA `b11599c9c9a7e2af16d6778952e271f6f4b98ff9`.
El usuario confirma también #47 (`063c921ec89b362d45beea87683a1b539dc994a8`)
desplegado en el i7: hashes host/contenedores, 4B disponible, Whisper base
verificado y HTTPS operativo. No es aceptación de calidad, latencia o de
las nuevas entregas A/B/C; recuperación y rendimiento completos siguen pendientes.

El puerto loopback ahora lo publica `jarvis-ingress`, que reenvia al servicio
web por DNS; web y runtime permanecen solo en red interna. Ver la guia de
perfiles para seleccionar por operador y volver explicitamente a Qwen2.5.

Compose publica solo en `127.0.0.1:8080`; Python directo tambien usa loopback
por defecto. Para acceder desde otro PC, ejecutar alli:

```bash
ssh -N -L 8080:127.0.0.1:8080 usuario@servidor
```

Mantener el tunel abierto y visitar `http://127.0.0.1:8080/` en ese PC.

Para la LAN de este proyecto, la [guia jarvis.home](docs/lan-home.md) prepara
publicacion optativa del relay en `10.42.0.127:80`, conservando loopback para
diagnostico, DNS exacto en la RPi3 y reserva DHCP. No cambia el valor por defecto.
El usuario confirma acceso jarvis.home y HTTPS en #47. Docker y reinicio de
la iteración A/B/C de esta rama siguen pendientes, sin repetir bootstrap.
Actualizar segun la guia multiusuario: respaldar ANTES de migrar, asignar
explicitamente historial al primer administrador y conservar overlays externos.
HTTP LAN transmite contrasenas y sesiones sin cifrar; no exponer a internet.

## Restricciones confirmadas — 7 de octubre de 2026

La nueva etapa optativa usa estado externo, administracion protegida,
conversaciones y SSE, y herramientas web en servicio separado. Ver A/B/C:
requiere overlays app/tools y configuracion del operador. Los Compose basicos
y fake-test siguen disponibles. El usuario confirma jarvis.home en la base;
persistencia/modelos/rendimiento de esta etapa no estan validados en el i7.

Inventario corregido por el usuario: Ubuntu Server 24.04.5 LTS, SSD Samsung de 128 GB nominales y HDD Seagate de 500 GB ext4 en /srv/data. El usuario confirma montaje ext4 rw, 453 GiB libres y arranque healthy de la primera entrega tras reiniciar. WOL no validado. IA exclusivamente local y presupuesto de 0 EUR adicionales: sin APIs de pago, suscripciones, compras ni inferencia externa. Electricidad y conexion existentes no cuantificadas. Descargar dependencias/modelos requiere conexion de instalacion; no envia conversaciones a un proveedor. La aceptacion fisica de esta rama y rendimiento por perfil siguen pendientes. Sin fallback a nube.
