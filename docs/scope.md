# Alcance

## Objetivo aprobado

Construir una suite de asistente personal desplegable en equipo propio, modular y ampliable. El coordinador conecta conversación, contexto y ejecución de tareas. El usuario conserva control de memoria y acciones. Docker Compose podrá ejecutar varios servicios juntos: no se obliga a poner todo en un único contenedor.

## Capacidades previstas

| Capacidad aprobada | Entrada de ejemplo | Resultado esperado y límite |
|---|---|---|
| Conversar | Ayúdame a organizar lo que tengo que hacer hoy | Respuesta por texto; no inventar compromisos ni ejecutar acciones externas. |
| Recordar preferencias | Recuerda que prefiero respuestas en español | Guardar preferencia explícita, recuperable tras reinicio y corregible/eliminable. |
| Notas y tareas | Guarda esta idea y enséñamela después | Crear y recuperar nota/tarea dentro del espacio de Jarvis; sin escribir fuera de él. |
| Consultar documentos autorizados | Busca qué decidimos sobre este proyecto | Consultar solo archivos autorizados, indicar fuente y reconocer ausencia de evidencia. |
| Usar herramientas | Consulta el estado de un servicio | Ejecutar herramienta registrada con permiso; sin shell arbitrario ni cambios en servicios por defecto. |

Voz es una interfaz posterior de estas capacidades. La consulta documental requiere una tarea de implementación definida antes de prometerla: no queda realizada por aprobar este alcance.


## Primera demostración

1. Abrir interfaz de texto y conversar.
2. Solicitar guardar una preferencia explícita.
3. Reiniciar servicios y recuperar la preferencia.
4. Pedir crear una nota dentro del espacio autorizado.
5. Consultar la nota y comprobar resultado y registro de ejecución.

## Hardware aportado

Intel Core i7-3770 a 3,4 GHz, 4 núcleos, 8 hilos, 16 GB RAM, GPU antigua de 1 GB. El núcleo no dependerá de GPU. Ubuntu Server y SSD de 256 GB confirmados. Versión exacta, espacio libre, Docker/Compose, audio y RPi disponibles se inventariarán en T02. Modelos locales requieren benchmark en este equipo; no se promete una latencia antes de medir.

## Alcance posterior

Correo, Telegram, n8n y HomeServer son candidatos opcionales. Las RPi podrán actuar como terminales de voz o nodos auxiliares después de probar arquitectura y compatibilidad. Distribución y soporte ARM no son requisitos del primer MVP.

## Pendiente del propietario

Autonomía por herramienta y retención de datos pendientes. Cinco capacidades, Ubuntu Server, SSD y presupuesto inicial sin gastos adicionales confirmados. No se autoriza inferencia externa. La aprobación del plan no autoriza conectar cuentas, contratar servicios, divulgar datos ni operar otros sistemas.

## Restricciones confirmadas — 7 de octubre de 2026

Ubuntu Server y SSD de 256 GB instalados en el i7. Posible ampliación mediante HDD, sin compra acordada. IA exclusivamente local y presupuesto inicial de 0 EUR en gastos adicionales: sin APIs de pago, suscripciones, compras ni proveedores de inferencia externos. Electricidad y conexión existentes no se han cuantificado. Descargar dependencias/modelos requiere conexión durante instalación; no implica enviar conversaciones a un proveedor. Modelo y runtime se elegirán tras comprobar compatibilidad y medir en el i7. No hay fallback automático a nube.
