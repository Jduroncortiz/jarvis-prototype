# Despliegue previsto

**Existe una primera entrega ejecutable con Compose y proveedor ficticio en
modo de prueba.** El usuario confirma build, arranque, contenedor healthy,
salud, chat e interfaz en el i7 para SHA `f45c0a2af551dfd06a384955895b0c3cfdcb7957`.
Los entregables completos de T05, T19 y T21 no estan cerrados.

## Base

Objetivo inicial x86-64 en el PC i7. Inventario aportado: Ubuntu Server 24.04.5 LTS,
kernel 6.8.0-146-generic, amd64; Docker 29.9.0 y Compose 5.6.0.
SSD Samsung de 128 GB nominales y HDD Seagate de 500 GB ext4 en `/srv/data`.
El usuario confirma ext4 rw, 453 GiB libres y montaje automatico tras reinicio,
ademas de arranque healthy de Jarvis. La nueva publicacion jarvis.home sigue
pendiente de aplicacion y prueba tras reiniciar; WOL no validado.
Versiones declaradas por el usuario, no verificadas por el agente en el servidor.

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
El despliegue por defecto no publica el puerto en las interfaces LAN.
La [guia de acceso LAN optativo](lan-home.md) prepara `http://jarvis.home`
mediante el relay, DNS local y reserva DHCP; no expone web/runtime.

Parada:

```bash
docker compose down
```

La validacion funcional aportada se detalla en [la evidencia](first-executable-delivery.md).
La medicion puntual del proveedor ficticio no valida inferencia ni completa T02/T03.

## Guía final requerida

Instalación de prerrequisitos; obtención del código; configuración; construcción/arranque; comprobación de salud; primera prueba; parada/reinicio; actualización y recuperación; copia/restauración. Acceso local inicialmente. La habilitacion LAN solicitada es expresa, sin autenticacion ni TLS en esta entrega, limitada a dispositivos de confianza; no equivale a publicacion en Internet.

## Copias

Respaldar memoria, historial, notas, estado y configuración necesaria. Manejar secretos por separado; verificar restauración en destino vacío. Indicar compatibilidad de versiones y migraciones. Registrar qué se conserva y qué se elimina al borrar un volumen.

## RPi y otro equipo

Validar por servicio compatibilidad de imágenes y dependencias ARM antes de afirmar soporte. Evaluar terminal RPi tras funcionamiento en i7. La prueba de portabilidad requiere segundo equipo compatible y datos restaurados; el nombre Docker no garantiza por sí mismo compatibilidad.

## Restricciones confirmadas — 7 de octubre de 2026

Inventario corregido por el usuario el 12 de octubre de 2026: Ubuntu Server 24.04.5 LTS, SSD Samsung de 128 GB nominales y HDD Seagate de 500 GB ext4 montado en /srv/data. Montaje persistente configurado; comprobacion tras reinicio pendiente. IA exclusivamente local y presupuesto inicial de 0 EUR en gastos adicionales: sin APIs de pago, suscripciones, compras ni proveedores de inferencia externos. Electricidad y conexión existentes no se han cuantificado. Descargar dependencias/modelos requiere conexión durante instalación; no implica enviar conversaciones a un proveedor. Modelo y runtime se elegirán tras comprobar compatibilidad y medir en el i7. No hay fallback automático a nube.
