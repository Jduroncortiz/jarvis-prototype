# Despliegue previsto

**Existe una primera entrega ejecutable con Compose y proveedor ficticio en
modo de prueba.** La ejecucion Docker y la validacion fisica en el i7 siguen
pendientes. Los entregables completos de T05, T19 y T21 no estan cerrados.

## Base

Objetivo inicial x86-64 en el PC i7. Ubuntu Server y SSD de 256 GB confirmados; completar versión, espacio libre y versiones de Docker/Compose en T02. Documentar versiones compatibles de Docker/Compose al implementar. Servicios separados cuando sea útil; modelos locales y voz pueden ser opcionales. Configuración de ejemplo y volúmenes de datos; credenciales fuera de git.

## Entrega ejecutable actual

La primera entrega ejecutable anade `docker-compose.yml` y
`deploy/Dockerfile` para un unico servicio `jarvis-web`. El contenedor ejecuta
una aplicacion Python de libreria estandar, escucha en el puerto `8080` y usa
el proveedor `fake-test`, identificado en la interfaz como modo de prueba.
Escucha en `0.0.0.0` dentro del contenedor; Compose publica exclusivamente
`127.0.0.1:8080:8080` en el host. Python directo usa `127.0.0.1` por defecto.

Arranque:

```bash
docker compose up -d --build
```

Comprobacion de salud:

```bash
curl http://localhost:8080/health
```

Prueba de mensaje:

```bash
curl -s -X POST http://localhost:8080/api/chat \
  -H 'Content-Type: application/json' \
  -d '{"message":"Hola Jarvis"}'
```

Interfaz web:

```text
http://localhost:8080/
```

Desde otro PC, abrir un tunel SSH hacia Ubuntu Server:

```bash
ssh -N -L 8080:127.0.0.1:8080 usuario@servidor
```

Mantener la sesion SSH abierta y visitar `http://127.0.0.1:8080/` en ese PC.
El servicio no publica el puerto en las interfaces LAN.

Parada:

```bash
docker compose down
```

Esta entrega no valida rendimiento fisico en el i7 ni completa T02/T03.

## Guía final requerida

Instalación de prerrequisitos; obtención del código; configuración; construcción/arranque; comprobación de salud; primera prueba; parada/reinicio; actualización y recuperación; copia/restauración. Acceso local inicialmente; habilitar LAN requiere autenticación y configuración expresa.

## Copias

Respaldar memoria, historial, notas, estado y configuración necesaria. Manejar secretos por separado; verificar restauración en destino vacío. Indicar compatibilidad de versiones y migraciones. Registrar qué se conserva y qué se elimina al borrar un volumen.

## RPi y otro equipo

Validar por servicio compatibilidad de imágenes y dependencias ARM antes de afirmar soporte. Evaluar terminal RPi tras funcionamiento en i7. La prueba de portabilidad requiere segundo equipo compatible y datos restaurados; el nombre Docker no garantiza por sí mismo compatibilidad.

## Restricciones confirmadas — 7 de octubre de 2026

Ubuntu Server y SSD de 256 GB instalados en el i7. Posible ampliación mediante HDD, sin compra acordada. IA exclusivamente local y presupuesto inicial de 0 EUR en gastos adicionales: sin APIs de pago, suscripciones, compras ni proveedores de inferencia externos. Electricidad y conexión existentes no se han cuantificado. Descargar dependencias/modelos requiere conexión durante instalación; no implica enviar conversaciones a un proveedor. Modelo y runtime se elegirán tras comprobar compatibilidad y medir en el i7. No hay fallback automático a nube.
