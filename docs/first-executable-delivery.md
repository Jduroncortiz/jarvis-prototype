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

Abrir la interfaz desde un navegador en el equipo o en la LAN autorizada:

```text
http://IP_DEL_SERVIDOR:8080/
```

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

## Limitaciones

- No hay memoria persistente, preferencias ni notas.
- No hay proveedor local real de IA.
- No hay voz, agentes especializados, herramientas ni integraciones.
- No hay autenticacion; exponer en LAN o internet requiere una tarea separada.
- M0 no queda terminado: faltan datos de T02 y decisiones de T03.
