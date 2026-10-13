# Correccion del plazo absoluto de consulta web (#28)

Misma rama codex/web-tools, base de la correccion
3214d1f94d5fe7508a1cb19122dc7806af102287. Sin merge ni cierres.

## Implementacion

Un timeout por lectura NO es un deadline total: un servidor puede enviar una
cabecera o metadatos chunked a pequenos intervalos y no agotar el timeout del
socket. NetworkDeadline usa el plazo monotonic absoluto compartido por Fetcher,
sin renovarlo en redirecciones o fragmentos. Un vigilante interrumpe mediante
shutdown el socket desde ANTES de connect, durante handshake TLS, envio, lectura
de cabeceras y cuerpo. Los timeouts de inactividad<=3 s siguen siendo distintos.
El vencimiento absoluto produce web_timeout, no se confunde con un fallo/timeout
de inactividad anterior al deadline.

Sockets registrados antes de operaciones bloqueantes; traspaso a SSL atomico,
handshake fuera del lock. Descriptor TCP de control duplicado para interrumpir
tambien cuando http.client cede el socket a un buffer TLS y lo marca cerrado.
El vigilante no cambia el objeto SSL que esta leyendo: shutdown TCP nativo;
el propietario de la operacion cierra el wrapper/HTTPResponse al salir. Cierre
en finally incluso tras error, cancel y join del temporizador antes de devolver
el slot. No se dejan workers de lectura/futures ejecutandose tras devolver error.
Si no se puede arrancar el vigilante, fallar SIN lanzar la conexion.

El servicio libera su slot antes de escribir al cliente: uno desconectado/lento
no mantiene ocupada la unica operacion de salida. El presupuesto corresponde a
la consulta saliente tras validar el cuerpo del RPC, no al timeout de lectura
del cuerpo entrante. DNS conserva helper matable y su plazo restante; pinning,
peer, CA/SNI/hostname, SSRF y limites previos se mantienen. Sin configuracion que
permita destinos privados. No cambia modelos, voces, permisos ni redes Compose.

## Regresiones locales

13 tests nuevos con TCP/HTTP reales controlados en loopback (solo el transporte
se mapea en los tests; produccion conserva rechazo de privados): cabeceras lentas,
cuerpo lento, linea chunked lenta, TLS parado, fase connect bloqueada simulada
sobre socket real, redirects sin renovar plazo, HTTPS con Connection: close,
segunda consulta tras abortar y tras desconexion del cliente del servicio.
Tambien CA no fiable/hostname incorrecto rechazados, peer privado bloqueado,
vigilante que no puede arrancar y respuesta progresiva valida que tarda>3 s sin
confundir inactividad con deadline (presupuesto total generoso de10 s).

Presupuesto de pruebas de aborto: 0,45 s; tolerancia explicita de planificacion/
limpieza0,35 s (upper bound0,80 s), no presupuesto adicional de red. Caso del
servicio con cliente desconectado:1 s +0,35 s. Llegada cada20 ms, menor que timeout
de inactividad. Exigir web_timeout, comprobar fileno=-1, timers cancelados/join,
workers y sockets de los servidores terminados y segunda consulta correcta.
TLS usa certificado/clave PUBLICOS exclusivamente de fixtures; no se instalan
en imagenes ni trust store global. Ver tests/fixtures/README.md.

Windows/Python3.13: suite completa101 tests OK (29,825 s), regresiones
especificas13 OK (11,480 s). WSL Ubuntu24.04/Python3.12.3: esas13 OK (9,248 s).
Compose basico/local/integrado y diff --check correctos. El PR registra el SHA.
WSL NO es
Docker ni i7; tiempos de tests no son benchmark de inferencia. El motor Docker
sigue ausente (pipe docker_engine); build, arranque y pruebas de imagen/i7 pendientes.

Reproduccion local (sin internet, solo loopback; no OpenSSL CLI necesario):

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -p test_web_deadline.py -v
PYTHONPATH=src python3 -m unittest discover -s tests
docker compose config --quiet
docker compose -f docker-compose.yml -f docker-compose.local.yml config --quiet
docker compose -f docker-compose.yml -f docker-compose.local.yml -f docker-compose.app.yml -f docker-compose.tools.yml -f docker-compose.home-reset.yml -f docker-compose.home.yml config --quiet
git diff --check
```

## Docker e i7 pendientes

Conservar TODOS los overlays/estado/modelos de stage-c.md y su funcion dc.
Verificar HEAD contra SHA corregido del PR antes de construir. No se atribuyen
estos comandos al agente; no se ejecutaron en servidor ni con daemon Docker.

```bash
cd ~/proyectos/jarvis-prototype
git status --short
git fetch origin codex/web-tools
git switch --detach origin/codex/web-tools
git rev-parse HEAD
dc config
dc build jarvis-tools
dc up -d --no-deps jarvis-tools
dc ps
# Ejecutar regresiones contra la imagen REAL, aislada y sin modificar el servicio:
IMAGE=$(sudo docker inspect "$(dc ps -q jarvis-tools)" --format '{{.Image}}')
sudo docker run --rm --network none --read-only --cap-drop ALL \
  --security-opt no-new-privileges --pids-limit 32 --memory 128m \
  --mount "type=bind,source=$(pwd)/tests,target=/app/tests,readonly" \
  "$IMAGE" python -m unittest discover -s /app/tests -p test_web_deadline.py -v
curl -i http://jarvis.home/ready
```

La imagen no incluye tests: se montan solo para esa ejecucion aislada, loopback
disponible aunque network none, sin privilegios/socket Docker en Jarvis. Probar
busqueda/lectura normales desde interfaz, fallo de tools y recuperacion conforme
a stage-c.md. Registrar SHA/imagen/resultados/tolerancia real en i7; si falla un
bound, registrar fallo, no aumentar tolerancia silenciosamente ni aceptar criterio.
Este cambio no valida rendimiento ni cierra la matriz A/B/C/M0.
