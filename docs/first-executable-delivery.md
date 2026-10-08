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

Pendiente. Esta rama no se ha ejecutado en el i7-3770 real, por lo que no se
declaran latencias, consumo de CPU/RAM ni compatibilidad final del entorno
fisico. T02 sigue pendiente para inventario real de version de Ubuntu, espacio
libre y versiones Docker/Compose.

## Evidencia de revision del PR 22 (8 de octubre de 2026)

- Windows, Python directo: `python -m unittest discover -s tests` con
  `PYTHONPATH=src`: 14 pruebas correctas, incluyendo HTTP real por sockets,
  limite exacto, longitudes rechazadas sin lectura, timeout y cuerpo incompleto.
- `docker compose config`: correcto; confirma `host_ip: 127.0.0.1` y
  `JARVIS_HOST: 0.0.0.0` dentro del contenedor.
- `git diff --check`: correcto, con avisos de conversion LF/CRLF en Windows.
- Motor Docker no disponible (`docker_engine` no existe). Build, arranque,
  healthcheck y chat dentro de Docker siguen pendientes.
- Ubuntu Server y hardware i7-3770: sin validacion fisica; M0 sigue abierto.

## Limites HTTP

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
