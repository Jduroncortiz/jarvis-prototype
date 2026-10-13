# Acceso LAN persistente: jarvis.home

Entrega optativa, rama `codex/lan-dns-access`, basada en #24 abierto/en borrador,
head verificado `b5f5bcf2c630442ad35e82190a18fd4176ec4609`. El PR apunta a
`codex/cpu-model-profiles`: depende de #24, sin modificarlo ni integrarlo.
No cambia modelos, interfaz, coordinador, inferencia, permisos ni M0.

## Estado y atribucion

El usuario confirma Jarvis funcionando en `10.42.0.127:8080`; Windows usa
DNS `10.42.0.11` (`welcome.home`), `server.home` resuelve a `10.42.0.10`
y `jarvis.home` devuelve NXDOMAIN. Docker arranca automaticamente y tiene
`RequiresMountsFor=/srv/data`. Override existente externo al repo:
`~/.config/jarvis/compose.lan.yml`. Evidencia previa aportada: tras reiniciar
el i7, HDD ext4 rw en /srv/data, 453 GiB libres, Jarvis healthy. WOL no validado.
Estos datos no son ejecuciones del agente ni una prueba de esta entrega.

El agente intento SSH sin contrasena y con comprobacion estricta de host:
i7 `home@10.42.0.127` rechazo autenticacion; `welcome.home` no tenia clave
de host verificada. No se deshabilito esa comprobacion. No se inspeccionaron
servicios/archivos remotos ni se cambio DNS, puertos, firewall o DHCP.
Puerto 80 libre, DNS activo, aplicacion y persistencia del cambio siguen
pendientes de los siguientes bloques, ejecutados por el usuario.

## Publicacion optativa

`docker-compose.home-reset.yml` y despues `docker-compose.home.yml` se aplican
AL FINAL, en ese orden. El primero usa `!reset []` para eliminar publicaciones
previas; el segundo anade los dos puertos. No se acumulan los puertos anteriores.
Se valida con el cliente real, incluido Compose 2.23.3 disponible al agente;
usuario declara 5.6.0:

```text
cliente LAN -> DNS 10.42.0.11 -> jarvis.home = 10.42.0.127
cliente LAN -> 10.42.0.127:80 -> jarvis-ingress:8080 -> jarvis-web:8080
diagnostico i7 -> 127.0.0.1:8080 -> mismo relay
web -> llama-runtime:8081 (solo local-only internal:true)
```

Solo el relay tiene publicacion y bridge externo. No se anaden privilegios,
socket Docker, host networking ni acceso externo al runtime/web. El relay sigue
escuchando 0.0.0.0:8080 dentro del contenedor, no necesita bind privilegiado.
El Compose por defecto permanece loopback. LAN es una habilitacion expresa:
HTTP sin autenticacion/TLS, para dispositivos de confianza en esta LAN.
No configurar redireccion de puerto en FRITZ!Box ni exposicion a Internet.

## i7: inspeccionar antes de cambiar

Ejecutar en Bash en el i7. No continuar si git tiene cambios sin revisar.
El bloque no descarga modelos ni selecciona otro perfil. Conservar .env.local.

```bash
cd ~/proyectos/jarvis-prototype
git status --short
git fetch origin codex/lan-dns-access
git switch --detach origin/codex/lan-dns-access
git rev-parse HEAD
findmnt /srv/data
df -h /srv/data
ip -4 address
sudo systemctl show docker -p RequiresMountsFor -p UnitFileState -p ActiveState
sudo systemctl cat docker
systemctl list-unit-files --type=service | grep -i jarvis || true
# Inspeccionar las unidades Jarvis encontradas: systemctl cat NOMBRE.service
docker compose version
test -f .env.local
test -f "$HOME/.config/jarvis/compose.lan.yml"
cat .env.local
cat "$HOME/.config/jarvis/compose.lan.yml"
sudo ss -ltnp '( sport = :80 )'
sudo docker ps --format 'table {{.Names}}\t{{.Ports}}'
# La comprobacion de bind debe terminar sin error; no mata al ocupante.
sudo python3 - <<'PY'
import socket
with socket.socket() as sock:
    sock.bind(('10.42.0.127', 80))
print('10.42.0.127:80 libre en este instante')
PY
```

Si ss/Docker muestran un ocupante, o bind falla, detenerse e identificarlo;
no sustituir ni detener otros servicios. La comprobacion no elimina una carrera:
Compose puede rechazar posteriormente un puerto ocupado. Revisar que el override
existente no publique web/runtime ni les anada redes externas. Si lo hace, no
continuar: el override nuevo solo cambia ingress y no corrige otros servicios.
Confirmar proyecto Compose existente (etiqueta com.docker.compose.project) y
usar el mismo nombre; los bloques mantienen el directorio original y no usan -p.

## i7: preparar y aplicar

Ejecutar solo tras las comprobaciones. La copia del override original no se edita;
el nuevo archivo externo queda disponible aunque se cambie la rama del repo.
Si existen compose.home.yml/home-reset de otra instalacion, revisar y respaldar antes.

```bash
cd ~/proyectos/jarvis-prototype
set -e
CFG="$HOME/.config/jarvis"
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
BACKUP="$CFG/backup-home-$STAMP"
mkdir -m 700 "$BACKUP"
cp -a "$CFG/compose.lan.yml" "$BACKUP/compose.lan.yml"
cp -a .env.local "$BACKUP/env.local"
test ! -e "$CFG/compose.home.yml"
test ! -e "$CFG/compose.home-reset.yml"
cp docker-compose.home-reset.yml "$CFG/compose.home-reset.yml"
cp docker-compose.home.yml "$CFG/compose.home.yml"
dc_previous() {
  sudo env -u JARVIS_MODEL_PROFILE -u JARVIS_RUNTIME_MEMORY_MIB \
    JARVIS_MODEL_TIMEOUT="${JARVIS_MODEL_TIMEOUT:-120}" \
    LLAMA_THREADS="${LLAMA_THREADS:-4}" \
    JARVIS_MODELS_DIR="${JARVIS_MODELS_DIR:-/srv/data/jarvis/models}" \
    docker compose --env-file .env.local -f docker-compose.yml \
    -f docker-compose.local.yml -f "$CFG/compose.lan.yml" "$@"
}
dc_home() {
  dc_previous -f "$CFG/compose.home-reset.yml" -f "$CFG/compose.home.yml" "$@"
}
dc_previous config --format json > "$BACKUP/before.json"
dc_home config --format json > "$BACKUP/after.json"
python3 - "$BACKUP/after.json" <<'PY'
import json, sys
c = json.load(open(sys.argv[1]))
s = c['services']
p = s['jarvis-ingress']['ports']
assert len(p) == 2
assert {(x['host_ip'], str(x['published']), x['target']) for x in p} == {
    ('127.0.0.1', '8080', 8080), ('10.42.0.127', '80', 8080)}
assert c['networks']['local-only']['internal'] is True
for name in ('jarvis-web', 'llama-runtime'):
    assert not s[name].get('ports'), name
    assert set(s[name]['networks']) == {'local-only'}, name
assert s['jarvis-ingress']['restart'] == 'unless-stopped'
print('Publicacion y redes correctas; revisar tambien before.json/after.json')
PY
# Revisar diferencias: solo deben cambiar los puertos de ingress.
diff -u "$BACKUP/before.json" "$BACKUP/after.json" || test "$?" = 1
printf 'Backup para restauracion: %s\n' "$BACKUP"
dc_home up -d --no-deps jarvis-ingress
dc_home ps
sudo docker inspect "$(dc_home ps -q jarvis-ingress)" --format '{{json .NetworkSettings.Ports}}'
curl --fail-with-body --max-time 10 http://127.0.0.1:8080/ready
curl --fail-with-body --max-time 10 http://10.42.0.127/ready
```

No down/build del runtime: se recrea solo ingress. Si el arranque falla, usar
la restauracion. Si hay un servicio systemd que ejecuta compose up al arrancar,
identificar su unidad y anadir home-reset y home como ultimos -f, conservando el
resto de ExecStart/env/proyecto. No basta con Docker restart si esa unidad vuelve
a recrear con la configuracion anterior. Verificar tambien restart de web/runtime
en after.json. No se inventa una unidad que el agente no ha podido inspeccionar.

## RPi3: identificar el DNS real

En una sesion verificada en 10.42.0.11, ejecutar solo inspeccion primero:

```bash
hostname
ip -4 address
sudo ss -luntp '( sport = :53 )'
systemctl list-units --type=service --all | grep -Ei 'dnsmasq|pihole|resolved|bind|unbound'
sudo systemctl status dnsmasq.service --no-pager
sudo systemctl cat dnsmasq.service
sudo systemctl show dnsmasq.service -p MainPID -p ExecStart -p EnvironmentFiles -p UnitFileState
sudo ps -C dnsmasq -o pid,args
# Leer /proc/PID/cmdline del PID que escucha en :53, sin truncamiento de ps:
# sudo cat /proc/PID/cmdline | tr '\0' '\n'
sudo grep -nE '^[[:space:]]*(conf-file|conf-dir|host-record|address|addn-hosts|hostsdir|domain|local)=' /etc/dnsmasq.conf
sudo grep -RnsE 'jarvis\.home|server\.home|conf-file=|conf-dir=' /etc/dnsmasq.d /etc/hosts
dig @10.42.0.11 server.home A +noall +answer
dig @10.42.0.11 jarvis.home A +noall +answer +comments
```

Si dig no esta instalado, usar nslookup o las consultas Windows de abajo; no
instalar ni sustituir DNS a ciegas. Verificar que el PID que escucha en .11:53
corresponde al servicio inspeccionado, sus flags (-C/--conf-file, -7/--conf-dir),
includes y archivos generados por wrappers. Leer esos archivos actuales; no
tomar la configuracion historica como prueba. Si es Pi-hole, contenedor u otro
DNS, detenerse: el siguiente bloque NO sirve para modificar su config gestionada.

## RPi3: registro exacto, prueba y reinicio

Este bloque es para dnsmasq nativo confirmado. Completar las tres variables
con lo observado; la ruta no debe ser un archivo generado. DNS_TEST_ARGS debe
reproducir TODOS los argumentos/includes de configuracion activos, incluidos
conf-dir con sus filtros. Ejemplo solo si se confirma arranque estandar:
`DNS_SERVICE=dnsmasq.service`, `DNS_CONF=/etc/dnsmasq.conf`,
`DNS_TEST_ARGS=(--conf-file="$DNS_CONF")` (si ExecStart tambien incluye -7,
anadir ese --conf-dir con el mismo valor). No ejecutar ese ejemplo sin verificar.

```bash
set -e
: "${DNS_SERVICE:?Asignar unidad verificada}"
: "${DNS_CONF:?Asignar archivo principal verificado}"
declare -p DNS_TEST_ARGS
test "${#DNS_TEST_ARGS[@]}" -gt 0
sudo test -f "$DNS_CONF"
sudo systemctl is-active "$DNS_SERVICE"
sudo dnsmasq --test "${DNS_TEST_ARGS[@]}"
# Confirmar ausencia de jarvis.home en todos los includes/hosts activos.
# Si ya existe un registro, parar y revisarlo, no anadir un duplicado.
sudo grep -n 'jarvis\.home' "$DNS_CONF" && exit 1
DNS_BACKUP_DIR="/var/backups/jarvis-dns-$(date -u +%Y%m%dT%H%M%SZ)"
sudo mkdir -m 700 "$DNS_BACKUP_DIR"
DNS_BACKUP="$DNS_BACKUP_DIR/dnsmasq.conf"
sudo cp -a "$DNS_CONF" "$DNS_BACKUP"
printf '\n# Jarvis LAN: registro exacto, sin comodin\nhost-record=jarvis.home,10.42.0.127\n' | sudo tee -a "$DNS_CONF" >/dev/null
if ! sudo dnsmasq --test "${DNS_TEST_ARGS[@]}"; then
  sudo cp -a "$DNS_BACKUP" "$DNS_CONF"
  echo 'Restaurado; NO se reinicio DNS' >&2
  exit 1
fi
# Breve interrupcion DNS/DHCP si ambos los sirve esta unidad.
if ! sudo systemctl restart "$DNS_SERVICE"; then
  sudo cp -a "$DNS_BACKUP" "$DNS_CONF"
  sudo systemctl restart "$DNS_SERVICE"
  exit 1
fi
sudo systemctl is-active "$DNS_SERVICE"
sudo systemctl is-enabled "$DNS_SERVICE"
sudo journalctl -u "$DNS_SERVICE" -n 30 --no-pager
dig @10.42.0.11 jarvis.home A +noall +answer
dig +tcp @10.42.0.11 jarvis.home A +noall +answer
dig @10.42.0.11 server.home A +noall +answer
printf 'Backup DNS: %s\n' "$DNS_BACKUP"
```

Esperado: A exacto .127, server.home sigue .10, todos los demas registros
conservados (solo se anade una linea). Comprobar otros nombres locales conocidos.
El operador debe revisar resultados y restaurar si no coinciden; la salida 0
de dig por si sola no prueba respuesta correcta. Si la unidad esta deshabilitada,
identificar su mecanismo de arranque antes de cambiarlo.
`host-record` no crea una regla de sufijo para subdominios. Reiniciar, no enviar
solo SIGHUP: este no relee configuracion, segun el
[manual oficial de dnsmasq](https://thekelleys.org.uk/dnsmasq/docs/dnsmasq-man.html).

## Reserva DHCP FRITZ!Box

Desde la interfaz local del router: Red domestica / Red / Conexiones de red,
editar el i7 identificado por su MAC fisica e IP .127 (comprobar `ip link` en i7).
Confirmar IPv4 `10.42.0.127`, habilitar la opcion de asignar siempre la misma
IPv4 y guardar. Conservar captura/fecha/MAC e IP reservada, sin credenciales.
No reservar otra MAC ni duplicar una IP; confirmar que este FRITZ!Box es el
DHCP efectivo del i7 y que el i7 usa DHCP (si usa estatica, revisar su configuracion
antes de cambiarla). No cambiar DNS DHCP ni server.home. Si hay reserva anterior,
anotar sus valores para restauracion. Procedimiento de
[FRITZ! oficial](https://en.fritz.com/service/knowledge-base/dok/FRITZ-Box-7582-int/201_Configuring-FRITZ-Box-to-always-assign-the-same-IP-address-to-a-network-device/);
las etiquetas dependen del modelo/idioma. La reserva no crea el A en dnsmasq.

## Windows y otro dispositivo

En PowerShell, con Windows usando DNS local (no sustituir por hosts):

```powershell
Get-DnsClientServerAddress -AddressFamily IPv4
Resolve-DnsName jarvis.home -Server 10.42.0.11 -Type A -DnsOnly
Resolve-DnsName server.home -Server 10.42.0.11 -Type A -DnsOnly
Clear-DnsClientCache
Resolve-DnsName jarvis.home -Type A -DnsOnly
curl.exe --fail-with-body --max-time 10 http://jarvis.home/ready
Invoke-RestMethod -Method Post -Uri 'http://jarvis.home/api/chat' -ContentType 'application/json' -Body '{"message":"Responde solo hola."}' -TimeoutSec 150
Start-Process 'http://jarvis.home/'
```

Esperado: .127 en ambas resoluciones, server.home .10, /ready HTTP200, chat
HTTP200 y respuesta/perfil reales, no fallback. /ready 503 mientras carga no es
exito; esperar readiness y repetir. Escribir tambien un mensaje en la interfaz.
Desde otro PC/tableta/movil conectado a la LAN con DNS .11 abrir la misma URL,
enviar un mensaje y registrar dispositivo/DNS/hora. Desactivar para esta prueba
DNS seguro/DoH privado que omita el DNS local, sin cambiar la config del servidor.
Puerto 8080 LAN debe dejar de funcionar; loopback sigue para diagnostico.

## Persistencia y aceptacion fisica

Tras tener DNS, DHCP y HTTP correctos, reiniciar el i7 en una ventana acordada:

```bash
sudo reboot
# Tras reconectar y volver a definir CFG/dc_previous/dc_home:
cd ~/proyectos/jarvis-prototype
git rev-parse HEAD
findmnt /srv/data
ip -4 address
sudo systemctl is-active docker
dc_home ps
sudo docker inspect "$(dc_home ps -q jarvis-ingress)" --format '{{json .NetworkSettings.Ports}}'
curl --fail-with-body --max-time 10 http://127.0.0.1:8080/ready
curl --fail-with-body --max-time 10 http://10.42.0.127/ready
```

Repetir resoluciones, /ready, chat e interfaz Windows y otro dispositivo DESPUES
del reinicio, sin compose up manual. Si tarda, registrar tiempo hasta readiness.
Exigir IP .127, mount correcto, healthy, puertos solo loopback8080/LAN80,
web/runtime solo internal y sin publicacion, nombre resuelto por DNS local,
respuesta visible y restauracion practicable. Registrar SHA/config/fecha/autor
y resultados, sin conversaciones personales. DNS y reserva persisten en sus
archivos/router; el reinicio de RPi3 no se infiere del reinicio del i7.
Esta prueba no valida WOL ni benchmark/calidad CPU ni completa issues/M0.

## Restauracion

En i7, con la misma funcion dc_previous y CFG definidos, retirar SOLO los dos
overrides nuevos de la invocacion: LAN anterior y .env.local no se cambiaron.

```bash
dc_previous config
dc_previous up -d --no-deps jarvis-ingress
dc_previous ps
curl --fail-with-body http://127.0.0.1:8080/ready
```

Volver a la invocacion anterior en cualquier unidad systemd modificada por el
operador. Conservar compose.home.yml y backup para diagnostico, no hace falta
borrarlos. Si se editaron otros archivos aparte de estos bloques, comparar con
backup antes de restaurar; no sobrescribir cambios posteriores sin revisar.

En RPi3, asignar DNS_BACKUP a la ruta impresa y las mismas variables verificadas:

```bash
sudo diff -u "$DNS_BACKUP" "$DNS_CONF" || test "$?" = 1
# Solo si la diferencia es nuestra adicion y no hay cambios posteriores:
sudo cp -a "$DNS_BACKUP" "$DNS_CONF"
sudo dnsmasq --test "${DNS_TEST_ARGS[@]}"
sudo systemctl restart "$DNS_SERVICE"
dig @10.42.0.11 server.home A +noall +answer
dig @10.42.0.11 jarvis.home A +noall +answer +comments
```

Esperado: estado anterior (jarvis.home NXDOMAIN, server.home .10). Vaciar cache
Windows. Restaurar en FRITZ!Box solo la opcion/IP anterior documentada si procede;
no liberar una reserva que ya existia antes de esta tarea.

## Comprobaciones del agente

El 13 de octubre de 2026, Windows/Python 3.13, Compose 2.23.3-desktop.2:

- Suite completa: 55 tests OK, 14,138 s; cuatro regresiones nuevas del parser
  real: default loopback, LAN fake, LAN CPU e invalidacion de puertos antiguos.
- Compose config: basico, CPU, basico+reset+home, CPU+reset+home correctos.
- git diff --check: correcto; avisos de conversion LF/CRLF no son errores.
- docker info: motor no disponible (pipe docker_engine ausente). Sin build,
  arranque, healthcheck, publicacion real, DNS remoto ni reinicios por el agente.

El primer intento !override fallo la regresion de puertos anteriores en este
cliente antiguo (anterior al soporte documentado); se sustituyo por reset+home,
no se acepto ese resultado como validacion. Las regresiones validan configuracion
declarada, no red fisica. No se atribuyen al agente los bloques remotos anteriores.

Reproducir desde raiz, sin daemon (el parser Compose debe estar instalado):

```bash
PYTHONPATH=src python3 -m unittest discover -s tests
docker compose config --quiet
docker compose -f docker-compose.yml -f docker-compose.local.yml config --quiet
docker compose -f docker-compose.yml -f docker-compose.home-reset.yml -f docker-compose.home.yml config --quiet
docker compose -f docker-compose.yml -f docker-compose.local.yml -f docker-compose.home-reset.yml -f docker-compose.home.yml config --quiet
git diff --check
```

Siguiente paso concreto: ejecutar la inspeccion de puerto/override en i7 y del
DNS activo en RPi3; solo despues aplicar, reservar DHCP y aportar la matriz de
resolucion/HTTP/chat antes y despues del reinicio. No declarar objetivo completado
hasta contar con esa evidencia; sin merge ni cierre de issues o hitos.
