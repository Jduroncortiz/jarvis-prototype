# Registro de decisiones

## Acordado

- Jarvis es una plataforma ejecutable en equipo propio, no un flujo de correo.
- Equipo inicial i7-3770 con 16 GB RAM; núcleo sin requisito de GPU.
- Despliegue mediante Docker Compose, con datos persistentes.
- Componentes modulares, proveedor de modelos sustituible.
- Primera demo por texto, preferencia persistente y herramienta de notas.
- Voz, agentes e integraciones se amplían por fases.

## Pendiente

| Decisión | Resolver en | Evidencia necesaria |
|---|---|---|
| Cinco capacidades | T01 | Aprobadas; ejemplos y límites en scope.md |
| SO y SSD confirmados; versión/espacio/audio | T02 | Completar inventario real |
| Autonomía y retención; 0 EUR extra confirmado | T03 | Completar matriz de permisos |
| Lenguaje, persistencia y procesos | T04 | Contratos y razonamiento |
| Modelo y runtime exclusivamente locales | T08 | Compatibilidad y benchmark en i7 |
| STT/TTS | T16 | Calidad/latencia en equipo real |
| Primera integración | T18 | Utilidad y permisos |
| Uso de RPi | T21 | Compatibilidad y resultados |

## Formato de una decisión

Registrar contexto, alternativas, elección, motivo, consecuencias, validación y fecha. Distinguir propuesta de decisión aprobada. El presupuesto inicial es 0 EUR adicionales. Modelo concreto, permisos de cuentas y rendimiento siguen pendientes.

## Restricciones confirmadas — 7 de octubre de 2026

Ubuntu Server y SSD de 256 GB instalados en el i7. Posible ampliación mediante HDD, sin compra acordada. IA exclusivamente local y presupuesto inicial de 0 EUR en gastos adicionales: sin APIs de pago, suscripciones, compras ni proveedores de inferencia externos. Electricidad y conexión existentes no se han cuantificado. Descargar dependencias/modelos requiere conexión durante instalación; no implica enviar conversaciones a un proveedor. Modelo y runtime se elegirán tras comprobar compatibilidad y medir en el i7. No hay fallback automático a nube.
