# Alcance

## Objetivo aprobado

Construir una suite de asistente personal desplegable en equipo propio, modular y ampliable. El coordinador conecta conversación, contexto y ejecución de tareas. El usuario conserva control de memoria y acciones. Docker Compose podrá ejecutar varios servicios juntos: no se obliga a poner todo en un único contenedor.

## Capacidades previstas

Conversación por texto; preferencias persistentes controlables; herramientas para notas y tareas; entrada/salida de voz; agentes especializados e integraciones opcionales. T01 debe convertir estas capacidades en cinco casos concretos. Son objetivos, no funciones implementadas.

## Primera demostración

1. Abrir interfaz de texto y conversar.
2. Solicitar guardar una preferencia explícita.
3. Reiniciar servicios y recuperar la preferencia.
4. Pedir crear una nota dentro del espacio autorizado.
5. Consultar la nota y comprobar resultado y registro de ejecución.

## Hardware aportado

Intel Core i7-3770 a 3,4 GHz, 4 núcleos, 8 hilos, 16 GB RAM, GPU antigua de 1 GB. El núcleo no dependerá de GPU. SSD de 256 GB recomendado, pero su instalación no está confirmada. SO, espacio real, audio y RPi disponibles se inventariarán en T02. Modelos locales requieren benchmark en este equipo; no se promete una latencia antes de medir.

## Alcance posterior

Correo, Telegram, n8n y HomeServer son candidatos opcionales. Las RPi podrán actuar como terminales de voz o nodos auxiliares después de probar arquitectura y compatibilidad. Distribución y soporte ARM no son requisitos del primer MVP.

## Pendiente del propietario

Prioridades de cinco casos, sistema operativo y almacenamiento, autonomía por herramienta, retención de datos, permiso para proveedores externos y presupuesto. La aprobación del plan no autoriza conectar cuentas, contratar servicios, divulgar datos ni operar otros sistemas.
