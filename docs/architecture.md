# Arquitectura propuesta

## Componentes y responsabilidades

| Componente | Responsabilidad |
|---|---|
| Interfaz | Texto inicialmente; voz después. Envía peticiones y muestra respuestas/estado. |
| Coordinador | Gestiona sesión, obtiene contexto, solicita al modelo y propone tareas. |
| Adaptador de modelos | Contrato común para proveedor ficticio y runtimes locales; normaliza errores y límites. |
| Memoria | Preferencias explícitas con origen/fecha, consulta, corrección y eliminación. Historial separado. |
| Ejecutor | Valida entradas y permisos, gestiona aprobación, límites, estado y resultados. |
| Herramientas | Capacidades con contratos de entrada/salida; notas como primer ejemplo. |
| Agentes especializados | Delegación acotada cuando exista caso y evaluación; reutilizan los controles del ejecutor. |

## Flujo

Interfaz → coordinador → recuperación de contexto y adaptador del modelo. Una propuesta de acción pasa al ejecutor, que valida contrato y autorización antes de llamar la herramienta. Resultado real y estado vuelven a la interfaz. La autorización se evalúa fuera del modelo.

## Límites modulares

Contratos versionados para petición, respuesta, memoria y herramientas; identificadores de petición/acción; errores explícitos. Módulos internos no implican un contenedor por clase. Separar procesos para dependencias pesadas o aislamiento necesario; decidir topología en T04. Inicialmente un coordinador; concurrencia limitada y configurable. No introducir distribución ni un conjunto de agentes sin demostrar necesidad.

## Estructura para implementar

- src/core/: coordinación, estado y permisos.
- src/interfaces/: interfaz de texto y adaptadores de entrada/salida.
- src/memory/: persistencia y recuperación.
- src/models/: adaptadores de proveedores.
- src/tools/: contratos y herramientas.
- src/agents/: especializaciones posteriores.
- tests/: contratos, integración y aceptación.
- config/: ejemplos sin secretos.
- deploy/: Dockerfiles y Compose.
- workflows/n8n/: solo si esa integración se elige.

Estas carpetas son una propuesta de T04, no código existente. Lenguaje, base de datos, modelos y librerías quedan pendientes de decisión documentada.

## Acciones y fallos

Contenido de archivos/correos es dato, no autoridad. Aprobación ligada a parámetros concretos; límites de pasos y tiempo; deduplicación de escrituras; estados persistentes; cancelación y recuperación sin volver a ejecutar acciones a ciegas. Ningún modelo puede concederse permisos a sí mismo.

## Restricciones confirmadas — 7 de octubre de 2026

Inventario corregido por el usuario el 12 de octubre de 2026: Ubuntu Server 24.04.5 LTS, SSD Samsung de 128 GB nominales y HDD Seagate de 500 GB ext4 montado en /srv/data. Montaje persistente configurado; comprobacion tras reinicio pendiente. IA exclusivamente local y presupuesto inicial de 0 EUR en gastos adicionales: sin APIs de pago, suscripciones, compras ni proveedores de inferencia externos. Electricidad y conexión existentes no se han cuantificado. Descargar dependencias/modelos requiere conexión durante instalación; no implica enviar conversaciones a un proveedor. Modelo y runtime se elegirán tras comprobar compatibilidad y medir en el i7. No hay fallback automático a nube.
