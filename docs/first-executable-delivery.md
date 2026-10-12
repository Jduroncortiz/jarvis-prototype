# Primera entrega ejecutable

Esta entrega cubre una porcion acotada de T04-T07: estructura modular, Docker
Compose reproducible, endpoint de salud, registros basicos e interfaz web de
texto con un proveedor ficticio determinista.

## Alcance implementado

- Interfaz: servidor HTTP con pagina web en `/` y endpoint `POST /api/chat`.
- Coordinador: valida mensajes, genera un identificador de solicitud y llama al
  adaptador de modelos.
- Adaptador de modelos: contrato comun y proveedor `fake-test`.
- Salud: `GET /health` devuelve estado, modo y proveedor activo.
- Registros: salida JSON a `stdout` para arranque, solicitudes HTTP y chat.
- Docker Compose: servicio `jarvis-web`, puerto `8080` y healthcheck local.

El proveedor ficticio se identifica como `modo de prueba: proveedor ficticio
determinista`. No usa IA real, no llama APIs externas y no ejecuta acciones
externas.

## Arranque en Ubuntu Server

Requisitos:

- Ubuntu Server x86-64.
- Docker Engine instalado.
- Plugin Docker Compose disponible como `docker compose`.
- Conexion a internet solo para clonar el repositorio y descargar la imagen base
  de Python si no existe localmente.

Comandos:

```bash
git clone https://github.com/Jduroncortiz/jarvis-prototype.git
cd jarvis-prototype
git checkout codex/first-executable-delivery
docker compose up -d --build
docker compose ps
curl http://localhost:8080/health
curl -s -X POST http://localhost:8080/api/chat \
  -H 'Content-Type: application/json' \
  -d '{"message":"Hola Jarvis"}'
```

Compose publica exclusivamente en loopback del servidor. Dentro del contenedor
se mantiene `0.0.0.0`. Python directo usa loopback por defecto.
Desde otro PC, abrir un tunel SSH (requiere acceso SSH al servidor):

```bash
ssh -N -L 8080:127.0.0.1:8080 usuario@servidor
```

Mantener el tunel abierto y abrir `http://127.0.0.1:8080/` en ese PC.

Parada:

```bash
docker compose down
```

## Validacion automatizada

Desde una copia con Python 3.12 o compatible:

```bash
PYTHONPATH=src python -m unittest discover -s tests
```

Desde Docker:

```bash
docker compose up -d --build
docker compose ps
curl http://localhost:8080/health
docker compose logs --tail=50 jarvis-web
```

## Validacion fisica en el i7

Evidencia aportada por el usuario el 12 de octubre de 2026, para el SHA
`f45c0a2af551dfd06a384955895b0c3cfdcb7957`. El agente no ha ejecutado ni
observado estas comprobaciones en el servidor; se registra el informe del usuario.

- Ubuntu Server 24.04.5 LTS, kernel 6.8.0-146-generic, amd64.
- Intel i7-3770, 16 GB RAM, sin GPU util para inferencia.
- SSD Samsung de 128 GB nominales; corrige el inventario anterior de 256 GB.
- HDD Seagate de 500 GB, ext4, montado en `/srv/data`.
  Montaje persistente configurado; comprobacion tras reinicio pendiente.
- Docker 29.9.0 y Compose 5.6.0, versiones aportadas por el usuario.
- Build y arranque correctos; contenedor healthy.
- `/health` y `/api/chat` correctos.
- Interfaz web probada desde Windows mediante tunel SSH:
  puerto local 18080 hacia `127.0.0.1:8080` del servidor.
- Medicion puntual con proveedor ficticio: 16,1 MiB RAM y 0,01 % CPU.
  Metodo aclarado por el usuario: `docker stats --no-stream`, muestra puntual
  con fake-test. No representa rendimiento de inferencia ni pico de memoria.
- WOL desde apagado sin confirmacion explicita.

Tunel utilizado (desde Windows), y URL local:

```bash
ssh -N -L 18080:127.0.0.1:8080 usuario@servidor
```

Abrir `http://127.0.0.1:18080/`. Esta evidencia no valida un modelo real,
no confirma el montaje tras reinicio y no cierra T02/T03 ni M0.

## Evidencia de revision del PR 22 (8 de octubre de 2026)

Actualizacion posterior aportada por el usuario para la primera entrega:
tras reiniciar el i7, `/srv/data` se monta automaticamente ext4 rw con 453 GiB
disponibles. Jarvis arranca automaticamente healthy, solo en 127.0.0.1:8080.
Flags presentes: sse4_1, sse4_2, avx y f16c; ausentes: avx2, fma, bmi2 y avx512.
Esto valida montaje/arranque de la primera entrega, no el nuevo binario/modelo.
WOL no se ha validado con esta prueba. Evidencia ampliada en la guia CPU.

- Windows, Python directo: `python -m unittest discover -s tests` con
  `PYTHONPATH=src`: 14 pruebas correctas, incluyendo HTTP real por sockets,
  limite exacto, longitudes rechazadas sin lectura, timeout y cuerpo incompleto.
- `docker compose config`: correcto; confirma `host_ip: 127.0.0.1` y
  `JARVIS_HOST: 0.0.0.0` dentro del contenedor.
- `git diff --check`: correcto, con avisos de conversion LF/CRLF en Windows.
- En el entorno del agente el motor Docker no estaba disponible (`docker_engine`
  no existe). El agente no valido build, arranque, healthcheck ni chat en Docker.
- A fecha de esa revision no habia validacion fisica. El informe posterior del
  usuario aparece arriba; M0 sigue abierto.

## Comprobaciones del agente (12 de octubre de 2026)

Esta actualizacion solo cambia documentacion. En Windows, el agente ejecuto
las 14 pruebas existentes: correctas (4,249 s). La primera ejecucion con
PYTHONPATH configurado fallo por conexiones loopback bloqueadas en el sandbox
(`WinError 10013`); la repeticion fuera del sandbox paso.
`docker compose config` y `git diff --check`: correctos, con avisos LF/CRLF.
El agente no repitio Docker build ni pruebas fisicas y no ejecuto inferencia.
La propuesta de segunda entrega no modifica el software validado por el usuario.

## Contrato HTTP

`POST /api/chat` exige un unico `Content-Length` decimal no negativo y un
cuerpo de hasta 65536 bytes (64 KiB). Longitudes invalidas devuelven 400 y
excesivas 413 antes de leer el cuerpo. La lectura tiene un timeout de 5 segundos
(408); cuerpos incompletos, JSON o UTF-8 invalidos devuelven 400.
`message` debe ser una cadena no vacia tras `strip()`; otros tipos devuelven 400.

## Limitaciones

- No hay memoria persistente, preferencias ni notas.
- No hay proveedor local real de IA.
- No hay voz, agentes especializados, herramientas ni integraciones.
- No hay autenticacion; exponer en LAN o internet requiere una tarea separada.
- M0 no queda terminado: faltan datos de T02 y decisiones de T03.
