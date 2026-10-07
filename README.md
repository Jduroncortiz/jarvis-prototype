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

## Empezar

Resolver T01–T03 de M0: casos de uso, inventario y autonomía/privacidad/presupuesto. Después implementar las tareas según sus dependencias. Cada issue contiene entregable y criterios de aceptación. El objetivo de la primera demo es conversar por texto, guardar una preferencia, reiniciar, recuperarla y crear una nota verificable.
