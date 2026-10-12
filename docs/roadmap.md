# Hoja de ruta

Plan aprobado el 7 de octubre de 2026. T01 completada como definición de alcance; T02 y T03 parcialmente resueltas. No hay implementación: crear issues no equivale a completar software. Los hitos siguientes son hitos lógicos; no son milestones nativos de GitHub. El conector disponible no permite crear milestones ni un tablero Project.

## M0 — Alcance y equipo

Cierre del hito: Alcance y restricciones documentados.

| Tarea | Dependencias | Estado |
|---|---|---|
| [T01 — Definir cinco capacidades y el alcance del MVP](https://github.com/Jduroncortiz/jarvis-prototype/issues/1) | Ninguna | Terminada (alcance documentado) |
| [T02 — Inventariar el equipo y el entorno](https://github.com/Jduroncortiz/jarvis-prototype/issues/2) | Ninguna | Pendiente |
| [T03 — Acordar autonomía, privacidad y presupuesto](https://github.com/Jduroncortiz/jarvis-prototype/issues/3) | [T01](https://github.com/Jduroncortiz/jarvis-prototype/issues/1), [T02](https://github.com/Jduroncortiz/jarvis-prototype/issues/2) | Parcial: local y presupuesto confirmados |

## M1 — Base desplegable

Cierre del hito: Arranque limpio y datos conservados al reiniciar.

| Tarea | Dependencias | Estado |
|---|---|---|
| [T04 — Definir estructura modular y contratos](https://github.com/Jduroncortiz/jarvis-prototype/issues/4) | [T01](https://github.com/Jduroncortiz/jarvis-prototype/issues/1), [T03](https://github.com/Jduroncortiz/jarvis-prototype/issues/3) | Pendiente |
| [T05 — Preparar Docker Compose y configuración](https://github.com/Jduroncortiz/jarvis-prototype/issues/5) | [T02](https://github.com/Jduroncortiz/jarvis-prototype/issues/2), [T04](https://github.com/Jduroncortiz/jarvis-prototype/issues/4) | Pendiente |
| [T06 — Añadir persistencia, salud y registros](https://github.com/Jduroncortiz/jarvis-prototype/issues/6) | [T05](https://github.com/Jduroncortiz/jarvis-prototype/issues/5) | Pendiente |

## M2 — Conversación por texto

Cierre del hito: Conversación funcional y proveedor sustituible.

| Tarea | Dependencias | Estado |
|---|---|---|
| [T07 — Implementar interfaz web de texto](https://github.com/Jduroncortiz/jarvis-prototype/issues/7) | [T04](https://github.com/Jduroncortiz/jarvis-prototype/issues/4), [T05](https://github.com/Jduroncortiz/jarvis-prototype/issues/5) | Pendiente |
| [T08 — Implementar adaptador intercambiable de modelos](https://github.com/Jduroncortiz/jarvis-prototype/issues/8) | [T02](https://github.com/Jduroncortiz/jarvis-prototype/issues/2), [T03](https://github.com/Jduroncortiz/jarvis-prototype/issues/3), [T04](https://github.com/Jduroncortiz/jarvis-prototype/issues/4) | Pendiente |
| [T09 — Añadir historial, cancelación y errores](https://github.com/Jduroncortiz/jarvis-prototype/issues/9) | [T06](https://github.com/Jduroncortiz/jarvis-prototype/issues/6), [T07](https://github.com/Jduroncortiz/jarvis-prototype/issues/7), [T08](https://github.com/Jduroncortiz/jarvis-prototype/issues/8) | Pendiente |

## M3 — Memoria controlable

Cierre del hito: Preferencias persistentes, consultables y corregibles.

| Tarea | Dependencias | Estado |
|---|---|---|
| [T10 — Guardar preferencias explícitas](https://github.com/Jduroncortiz/jarvis-prototype/issues/10) | [T03](https://github.com/Jduroncortiz/jarvis-prototype/issues/3), [T06](https://github.com/Jduroncortiz/jarvis-prototype/issues/6), [T09](https://github.com/Jduroncortiz/jarvis-prototype/issues/9) | Pendiente |
| [T11 — Recuperar contexto pertinente](https://github.com/Jduroncortiz/jarvis-prototype/issues/11) | [T08](https://github.com/Jduroncortiz/jarvis-prototype/issues/8), [T10](https://github.com/Jduroncortiz/jarvis-prototype/issues/10) | Pendiente |
| [T12 — Consultar, corregir y eliminar recuerdos](https://github.com/Jduroncortiz/jarvis-prototype/issues/12) | [T10](https://github.com/Jduroncortiz/jarvis-prototype/issues/10), [T11](https://github.com/Jduroncortiz/jarvis-prototype/issues/11) | Pendiente |

## M4 — Herramientas y tareas

Cierre del hito: Tarea ejecutada con permisos y resultado verificable.

| Tarea | Dependencias | Estado |
|---|---|---|
| [T13 — Registrar herramientas con contratos](https://github.com/Jduroncortiz/jarvis-prototype/issues/13) | [T04](https://github.com/Jduroncortiz/jarvis-prototype/issues/4), [T09](https://github.com/Jduroncortiz/jarvis-prototype/issues/9) | Pendiente |
| [T14 — Aplicar permisos y confirmaciones](https://github.com/Jduroncortiz/jarvis-prototype/issues/14) | [T03](https://github.com/Jduroncortiz/jarvis-prototype/issues/3), [T13](https://github.com/Jduroncortiz/jarvis-prototype/issues/13) | Pendiente |
| [T15 — Gestionar ejecución y estado de tareas](https://github.com/Jduroncortiz/jarvis-prototype/issues/15) | [T06](https://github.com/Jduroncortiz/jarvis-prototype/issues/6), [T13](https://github.com/Jduroncortiz/jarvis-prototype/issues/13), [T14](https://github.com/Jduroncortiz/jarvis-prototype/issues/14) | Pendiente |

## M5 — Voz y ampliaciones

Cierre del hito: Petición por voz y módulo añadido sin reescribir núcleo.

| Tarea | Dependencias | Estado |
|---|---|---|
| [T16 — Añadir entrada y salida de voz](https://github.com/Jduroncortiz/jarvis-prototype/issues/16) | [T02](https://github.com/Jduroncortiz/jarvis-prototype/issues/2), [T09](https://github.com/Jduroncortiz/jarvis-prototype/issues/9), [T15](https://github.com/Jduroncortiz/jarvis-prototype/issues/15) | Pendiente |
| [T17 — Definir agentes especializados](https://github.com/Jduroncortiz/jarvis-prototype/issues/17) | [T04](https://github.com/Jduroncortiz/jarvis-prototype/issues/4), [T08](https://github.com/Jduroncortiz/jarvis-prototype/issues/8), [T15](https://github.com/Jduroncortiz/jarvis-prototype/issues/15) | Pendiente |
| [T18 — Seleccionar e implementar primera integración](https://github.com/Jduroncortiz/jarvis-prototype/issues/18) | [T01](https://github.com/Jduroncortiz/jarvis-prototype/issues/1), [T03](https://github.com/Jduroncortiz/jarvis-prototype/issues/3), [T14](https://github.com/Jduroncortiz/jarvis-prototype/issues/14), [T15](https://github.com/Jduroncortiz/jarvis-prototype/issues/15) | Pendiente |

## M6 — Operación y portabilidad

Cierre del hito: Restauración y despliegue reproducibles con limitaciones medidas.

| Tarea | Dependencias | Estado |
|---|---|---|
| [T19 — Preparar copia y restauración](https://github.com/Jduroncortiz/jarvis-prototype/issues/19) | [T06](https://github.com/Jduroncortiz/jarvis-prototype/issues/6), [T12](https://github.com/Jduroncortiz/jarvis-prototype/issues/12), [T15](https://github.com/Jduroncortiz/jarvis-prototype/issues/15) | Pendiente |
| [T20 — Evaluar fallos y rendimiento en i7](https://github.com/Jduroncortiz/jarvis-prototype/issues/20) | [T09](https://github.com/Jduroncortiz/jarvis-prototype/issues/9), [T12](https://github.com/Jduroncortiz/jarvis-prototype/issues/12), [T15](https://github.com/Jduroncortiz/jarvis-prototype/issues/15), [T16](https://github.com/Jduroncortiz/jarvis-prototype/issues/16), [T17](https://github.com/Jduroncortiz/jarvis-prototype/issues/17), [T18](https://github.com/Jduroncortiz/jarvis-prototype/issues/18) | Pendiente |
| [T21 — Documentar despliegue y evaluar nodos RPi](https://github.com/Jduroncortiz/jarvis-prototype/issues/21) | [T19](https://github.com/Jduroncortiz/jarvis-prototype/issues/19), [T20](https://github.com/Jduroncortiz/jarvis-prototype/issues/20) | Pendiente |

## Orden de ejecución

Comenzar T01 y T02 en paralelo; T03 requiere ambas. Después T04 y T05. T08 puede avanzar tras T04 y M0 mientras se prepara interfaz/persistencia. T13–T15 pueden desarrollarse una vez disponible conversación, en paralelo con memoria cuando sus dependencias se hayan cumplido. T16, T17 y T18 son ramas independientes tras herramientas. No iniciar tareas bloqueadas ni cerrar issues sin evidencia.

## Próximo paso

T01: cinco capacidades aprobadas y documentadas. T02: completar versión de Ubuntu, espacio libre, Docker/Compose y audio. T03: IA local y 0 EUR adicionales confirmados; autonomía y retención pendientes. Preparar T04/T05 sin acciones externas; no cerrar M0 hasta completar sus criterios. Primera entrega: estructura modular, arranque Docker y comprobación de salud; después interfaz de texto con proveedor ficticio claramente identificado y modelo local real.

## Seguimiento

Usar Pendiente, Preparada, En curso, En revisión y Terminada. Indicar bloqueos en el issue. Una tarea está Preparada cuando sus dependencias han cumplido aceptación. Terminada exige evidencia. Fechas y estimaciones se fijarán tras M0; no hay plazos de ejecución comprometidos.

## Restricciones confirmadas — 7 de octubre de 2026

Inventario corregido por el usuario el 12 de octubre de 2026: Ubuntu Server 24.04.5 LTS, SSD Samsung de 128 GB nominales y HDD Seagate de 500 GB ext4 montado en /srv/data. Montaje persistente configurado; comprobacion tras reinicio pendiente. IA exclusivamente local y presupuesto inicial de 0 EUR en gastos adicionales: sin APIs de pago, suscripciones, compras ni proveedores de inferencia externos. Electricidad y conexión existentes no se han cuantificado. Descargar dependencias/modelos requiere conexión durante instalación; no implica enviar conversaciones a un proveedor. Modelo y runtime se elegirán tras comprobar compatibilidad y medir en el i7. No hay fallback automático a nube.
