# Despliegue previsto

**Aún no existe Compose ni software funcional.** Esta guía define entregables de T05, T19 y T21; no contiene comandos de arranque ficticios.

## Base

Objetivo inicial x86-64 en el PC i7. Confirmar Linux/SO y disco en T02. Documentar versiones compatibles de Docker/Compose al implementar. Servicios separados cuando sea útil; modelos locales y voz pueden ser opcionales. Configuración de ejemplo y volúmenes de datos; credenciales fuera de git.

## Guía final requerida

Instalación de prerrequisitos; obtención del código; configuración; construcción/arranque; comprobación de salud; primera prueba; parada/reinicio; actualización y recuperación; copia/restauración. Acceso local inicialmente; habilitar LAN requiere autenticación y configuración expresa.

## Copias

Respaldar memoria, historial, notas, estado y configuración necesaria. Manejar secretos por separado; verificar restauración en destino vacío. Indicar compatibilidad de versiones y migraciones. Registrar qué se conserva y qué se elimina al borrar un volumen.

## RPi y otro equipo

Validar por servicio compatibilidad de imágenes y dependencias ARM antes de afirmar soporte. Evaluar terminal RPi tras funcionamiento en i7. La prueba de portabilidad requiere segundo equipo compatible y datos restaurados; el nombre Docker no garantiza por sí mismo compatibilidad.
