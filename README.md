# Jarvis Prototype

Plataforma modular de asistente personal para ejecutar en equipo propio mediante Docker Compose. Jarvis recibirá peticiones, recuperará contexto y ejecutará tareas con herramientas autorizadas. Voz, agentes especializados y conexiones externas se incorporarán por fases.

**Estado:** planificación aprobada; aún no hay software ejecutable. No se ofrece un despliegue funcional en esta etapa.

Equipo inicial: Intel Core i7-3770, 16 GB RAM, sin dependencia de GPU. Las RPi podrán incorporarse como terminales o nodos auxiliares tras evaluación. Gmail, Telegram y n8n son integraciones opcionales.

## Documentación

- [Alcance y primera demostración](docs/scope.md)
- [Arquitectura y estructura propuesta](docs/architecture.md)
- [Hoja de ruta M0–M6 y 21 tareas](docs/roadmap.md)
- [Decisiones y cuestiones pendientes](docs/decisions/README.md)
- [Despliegue previsto](docs/deployment.md)
- [Evaluación y aceptación](docs/evaluation.md)
- [Primera entrega ejecutable](docs/first-executable-delivery.md)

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

## Restricciones confirmadas — 7 de octubre de 2026

Ubuntu Server y SSD de 256 GB instalados en el i7. Posible ampliación mediante HDD, sin compra acordada. IA exclusivamente local y presupuesto inicial de 0 EUR en gastos adicionales: sin APIs de pago, suscripciones, compras ni proveedores de inferencia externos. Electricidad y conexión existentes no se han cuantificado. Descargar dependencias/modelos requiere conexión durante instalación; no implica enviar conversaciones a un proveedor. Modelo y runtime se elegirán tras comprobar compatibilidad y medir en el i7. No hay fallback automático a nube.
