# Jarvis Prototype

Plataforma modular de asistente personal para ejecutar en equipo propio mediante Docker Compose. Jarvis recibirá peticiones, recuperará contexto y ejecutará tareas con herramientas autorizadas. Voz, agentes especializados y conexiones externas se incorporarán por fases.

**Estado:** primera entrega ejecutable acotada de T04-T07 en modo de prueba con
proveedor ficticio. El usuario ha validado build, arranque, salud, chat e interfaz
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

## Empezar

Resolver T01–T03 de M0: casos de uso, inventario y autonomía/privacidad/presupuesto. Después implementar las tareas según sus dependencias. Cada issue contiene entregable y criterios de aceptación. El objetivo de la primera demo es conversar por texto, guardar una preferencia, reiniciar, recuperarla y crear una nota verificable.

## Primera entrega ejecutable

Esta rama contiene una entrega acotada de T04-T07: interfaz web de texto,
coordinador, adaptador de modelos, proveedor ficticio determinista en modo de
prueba, endpoint `/health`, registros JSON y Docker Compose.

Arranque rapido:

```bash
docker compose up -d --build
curl http://localhost:8080/health
curl -s -X POST http://localhost:8080/api/chat \
  -H 'Content-Type: application/json' \
  -d '{"message":"Hola Jarvis"}'
```

Pruebas automatizadas:

```bash
PYTHONPATH=src python -m unittest discover -s tests
```

El proveedor actual no es IA real. Solo valida que interfaz, coordinador y
adaptador estan conectados sin APIs externas ni dependencia de GPU.

El Compose basico conserva `fake-test`. Esta rama anade el proveedor real
`llama-cpp-local` mediante `docker-compose.local.yml`: ver la guia enlazada
para descargar/verificar el GGUF y construir. El usuario confirma build, healthy,
readiness interno y chat Qwen2.5 en el i7 con SHA `b11599c9c9a7e2af16d6778952e271f6f4b98ff9`.
El perfil Qwen3.5 4B y el nuevo ingress siguen pendientes de prueba fisica;
calidad, rendimiento y recuperacion completos no estan medidos.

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
Aplicacion remota y persistencia de este nuevo acceso pendientes de validacion.

## Restricciones confirmadas — 7 de octubre de 2026

La nueva etapa optativa usa estado externo, administracion protegida,
conversaciones y SSE, y herramientas web en servicio separado. Ver A/B/C:
requiere overlays app/tools y configuracion del operador. Los Compose basicos
y fake-test siguen disponibles. El usuario confirma jarvis.home en la base;
persistencia/modelos/rendimiento de esta etapa no estan validados en el i7.

Inventario corregido por el usuario el 12 de octubre de 2026: Ubuntu Server 24.04.5 LTS, SSD Samsung de 128 GB nominales y HDD Seagate de 500 GB ext4 montado en /srv/data. Montaje persistente configurado; comprobacion tras reinicio pendiente. IA exclusivamente local y presupuesto inicial de 0 EUR en gastos adicionales: sin APIs de pago, suscripciones, compras ni proveedores de inferencia externos. Electricidad y conexión existentes no se han cuantificado. Descargar dependencias/modelos requiere conexión durante instalación; no implica enviar conversaciones a un proveedor. Modelo y runtime se elegirán tras comprobar compatibilidad y medir en el i7. No hay fallback automático a nube.
