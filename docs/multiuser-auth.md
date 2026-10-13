# Autenticacion multiusuario

Rama `codex/multiuser-auth`, entrega independiente basada exactamente en #28,
`d97f9688823ba072f729b31fc99cedccc536d816`. #28 no se integra con este trabajo:
el PR nuevo depende de su rama `codex/web-tools`. Sin merge ni cierres de issues,
hitos o M0. No cambia runtime/GGUF, flags CPU, herramientas, voz ni agentes.

## Implementacion

- `auth.py`: identidades, preferencias, sesiones SQLite y migracion v1.
  `bootstrap.py`: primer administrador exclusivamente mediante terminal local.
- Interfaz HTTP autentica TODAS las APIs, incluido `/api/chat`. `/health` y
  `/ready` siguen publicos para diagnostico. HTML publico no contiene historial.
- Repositorio acotado por propietario y coordinador separado del proveedor.
  Administradores tampoco pueden acceder al contenido ajeno mediante UUID,
  modificar opciones, eliminar, continuar, transmitir SSE o cancelar su operacion.
  Cancelacion desconocida/ajena devuelve `cancelled:false`, sin enumerarla.
- `/account`: preferencias y cambio de contrasena propia. `/admin`: crear,
  habilitar/deshabilitar, roles y restablecer contrasenas. No hay eliminacion de
  cuentas; tampoco se admite deshabilitar/degradar al ultimo admin habilitado.
- Conversacion > preferencias del usuario > defaults globales. Los limites
  globales restringen timeout (hasta120 s), salida (hasta1536 tokens) y numero de
  conversaciones por cuenta (hasta100); el proveedor restringe contexto, salida
  y muestreo a sus capacidades. Preferencias originales se conservan aunque un
  limite reduzca su valor efectivo. Restaurar herencia borra solo overrides.
- Modelo GLOBAL, unico para todas las cuentas: solo admin lo activa, mediante
  coordinacion global compartida con SSE y `/api/chat`; supervisor conserva su
  verificacion y bloqueo durante carga. No carga por usuario ni acceso a Docker.
  Memoria, hilos, contexto y secretos del despliegue siguen siendo del operador:
  no se editan arbitrariamente ni se ejecutan comandos desde la administracion.

## Seguridad

Argon2id `argon2-cffi==25.1.0`, dependencias transitivas y hashes fijados en
`requirements.auth.txt`; instalacion solo de wheels amd64 CPython3.12/3.13.
Parametros explicitos: 32768 KiB, dos iteraciones, un hilo, salt aleatoria.
Una comprobacion de login simultanea; cuentas desconocidas/deshabilitadas usan
la misma verificacion costosa y error generico que una contrasena incorrecta.
Referencia: [API oficial](https://argon2-cffi.readthedocs.io/en/stable/api.html)
y [minimos OWASP](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html).
La memoria/latencia de hashing en el i7 sigue sin medirse.

Cookie host-only `jarvis_session`, opaca aleatoria de 256 bits, HttpOnly,
SameSite=Strict, Path=/, Secure si `JARVIS_PUBLIC_ORIGIN` es HTTPS. Solo su SHA-256
se guarda en SQLite. Caduca a ocho horas absolutas o treinta minutos sin uso;
maximo diez sesiones por cuenta. Persiste tras reiniciar, salvo caducidad o
revocacion. Logout elimina esa sesion y cancela la operacion activa de la cuenta.
Cambiar/restablecer contrasena, deshabilitar o cambiar rol revoca todas sus
sesiones y solicita cancelar su operacion; guardas durante streaming impiden
entregar nuevos deltas tras la revocacion. No se cancelan operaciones ajenas.
Durante una consulta tools ya iniciada, su deadline de hasta20 s sigue vigente.

Mutaciones exigen JSON, Host y Origin exactos, cookie y `X-CSRF-Token` de esa
sesion. Login exige JSON/Host/Origin y no admite formularios cross-origin. CSRF
se obtiene con `/api/session` y se mantiene solo en memoria. Sin CORS abierto,
tokens en URL o localStorage; sessionStorage conserva solo UUID de seleccion.
Logs HTTP sin URL, query, cuerpo, cabeceras, cookies, tokens o historial.

Limites de login en ventana de cinco minutos: cinco intentos por nombre,
veinte por IP y sesenta globales; error429 generico. Memoria de buckets acotada;
no se confia en X-Forwarded-For. El relay TCP comparte IP entre usuarios, por lo
que el limite IP actua tambien sobre el conjunto LAN. Se reinician estos buckets
al reiniciar web, no las cuentas/sesiones. No es proteccion frente a un atacante
que ya controla el host o dispone del disco: proteger SQLite y respaldos.

`jarvis-admin` sigue como secreto EXCLUSIVAMENTE interno web-runtime; el nombre
historico del archivo se conserva para no romper montajes. NO sirve para login.
Tools tiene `jarvis-tools` separado; ninguno se entrega al navegador. Sin
privilegios, socket Docker, nube o dependencias de inferencia externas.

HTTP LAN transmite contrasenas y sesiones SIN CIFRAR. Solo para transicion
controlada en red de confianza; no equivale a una autenticacion segura frente
a quien escucha la LAN. HTTPS optativo se prepara abajo y requiere validar
confianza local antes de usarlo normalmente. No abrir puertos en el router.

## Migracion

Detener web antes de ejecutar bootstrap. No migra silenciosamente al arrancar:
sin version1, APIs responden503 y NO modifican mensajes pending ni historial.
Bootstrap valida entradas, exige confirmacion explicita `ASIGNAR` si existe
historial y crea `before-auth-v1-FECHA-ALEATORIO.sqlite3` mediante SQLite backup,
permisos0600, ANTES de modificar esquema/datos. Guarda el archivo fuera de
alcance del navegador. Su acceso equivale a acceso al historial antiguo.

DDL, cuenta admin, propietario de todas las conversaciones, limites y
`PRAGMA user_version=1` se aplican en una transaccion `BEGIN IMMEDIATE`, sin
`executescript` (que confirmaria implicitamente). Fallo revierte toda la
migracion. Repetir el comando no cambia cuentas, contrasenas ni propietarios.
Se conservan UUID, mensajes, estados, resumenes, digest, fuentes y opciones;
settings actuales siguen como defaults globales. Nuevas cuentas nacen sin
historial ni preferencias propias. Al arrancar DESPUES de migrar, respuestas
pending se marcan interrupted, sin repetir inferencia.

## Actualizar el i7

Estos comandos son para el OPERADOR. El agente no los ha ejecutado en el i7.
Revisar primero checkout, overlays y unidad que arranca Compose; conservar
`.env.local` y `~/.config/jarvis/compose.*.yml`. No usar reset ni `down -v`.
Esta entrega requiere acceso interactivo al contenedor para getpass.

```bash
set -euo pipefail
cd ~/proyectos/jarvis-prototype
git status --short
OLD_SHA=$(git rev-parse HEAD)
findmnt /srv/data
CFG="$HOME/.config/jarvis"
# Conservar lista/orden de archivos reales. Esta es la lista de las entregas A-C:
dc() {
  sudo env -u JARVIS_MODEL_PROFILE -u JARVIS_RUNTIME_MEMORY_MIB \
    JARVIS_MODEL_TIMEOUT="${JARVIS_MODEL_TIMEOUT:-120}" LLAMA_THREADS="${LLAMA_THREADS:-4}" \
    JARVIS_MODELS_DIR=/srv/data/jarvis/models docker compose --env-file .env.local \
    -f docker-compose.yml -f docker-compose.local.yml -f docker-compose.app.yml \
    -f docker-compose.tools.yml -f "$CFG/compose.lan.yml" \
    -f "$CFG/compose.home-reset.yml" -f "$CFG/compose.home.yml" "$@"
}
dc config --quiet
dc stop jarvis-web llama-runtime
BACKUP="/srv/data/jarvis/backups/auth-$(date -u +%Y%m%dT%H%M%SZ)"
sudo install -d -m 700 "$BACKUP"
sudo cp -a /srv/data/jarvis/state "$BACKUP/state"
sudo cp -a "$CFG" "$BACKUP/overlays"
sudo cp -a .env.local "$BACKUP/env.local"
printf '%s\n' "$OLD_SHA" | sudo tee "$BACKUP/previous-sha" >/dev/null
# Guardar BACKUP en una nota del operador. No adjuntar secretos/historial al PR.
git fetch origin codex/multiuser-auth
git switch --detach origin/codex/multiuser-auth
git rev-parse HEAD
dc config --quiet
dc build jarvis-web jarvis-ingress
# NO -T: contrasena interactiva, nunca argumento, variable de entorno ni pipe.
dc run --rm --no-deps jarvis-web python -m jarvis.bootstrap
# Responder ASIGNAR y comprobar la ruta de respaldo; anotar, no mostrar su contenido.
dc up -d
dc ps
curl -fsS http://127.0.0.1:8080/health
curl -fsS http://jarvis.home/ready
# Debe ser 401 sin sesion (Host correcto):
curl -s -o /dev/null -w '%{http_code}\n' http://jarvis.home/api/conversations
```

Si no estaba instalado tools, conservar su omision previa. Estado externo debe
ser escribible por UID10001 y directorios700; secretos internos400/UID10001.
No regenerar ni copiar al navegador claves internas. Base fake tambien exige
autenticacion, con volumen nombrado persistente (app lo sustituye por bind):

```bash
# SOLO despliegue de prueba nuevo, no sobre el Compose del i7 en produccion:
JARVIS_PUBLIC_ORIGIN=http://127.0.0.1:8080 docker compose build jarvis-web jarvis-ingress
JARVIS_PUBLIC_ORIGIN=http://127.0.0.1:8080 docker compose run --rm --no-deps jarvis-web python -m jarvis.bootstrap
JARVIS_PUBLIC_ORIGIN=http://127.0.0.1:8080 docker compose up -d
```

Para Python directo en un estado de prueba separado:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --only-binary=:all: --require-hashes -r requirements.auth.txt
export PYTHONPATH=src JARVIS_STATE_DIR="$HOME/.local/state/jarvis-test"
export JARVIS_PUBLIC_ORIGIN=http://127.0.0.1:8080
python -m jarvis.bootstrap
python -m jarvis
```

Abrir `/login`, acceder con la cuenta creada, revisar historial migrado y crear
una conversacion. En `/admin` crear dos cuentas SIN compartir historial; usar
perfiles de navegador separados. Probar `/account` y herencia por conversacion.
Los dispositivos deben usar exactamente el origen configurado, no IP/alias
alternativo; `/health` y `/ready` loopback siguen disponibles para diagnostico.

## HTTPS local optativo

Certificado local con SAN jarvis.home y CA privada del operador; sin ACME,
servicios de pago, salida a internet o socket Docker. El relay acepta TLS1.2+
en8443 y solo reenvia a jarvis-web en la red interna. Overlay publica443 SOLO
en10.42.0.127, conserva80 y loopback8080 existentes. No cambia DNS/DHCP.

Generar una vez en Ubuntu con OpenSSL3 (si los archivos existen, detenerse y
reutilizar/renovar explicitamente; no sustituir una CA ya distribuida):

```bash
set -euo pipefail
sudo install -d -m 700 /srv/data/jarvis/pki /srv/data/jarvis/tls
sudo test ! -e /srv/data/jarvis/pki/ca.key
sudo test ! -e /srv/data/jarvis/tls/jarvis.key
# Continuar SOLO si ambos test anteriores terminaron con codigo0.
sudo openssl genpkey -algorithm RSA -aes-256-cbc \
  -pkeyopt rsa_keygen_bits:3072 -out /srv/data/jarvis/pki/ca.key
# Passphrase de la CA interactiva; nunca argumentos ni variables.
sudo openssl req -x509 -new -sha256 -days 3650 \
  -key /srv/data/jarvis/pki/ca.key -out /srv/data/jarvis/pki/ca.crt \
  -subj '/CN=Jarvis Local CA' -addext 'basicConstraints=critical,CA:TRUE' \
  -addext 'keyUsage=critical,keyCertSign,cRLSign'
sudo openssl req -new -newkey rsa:2048 -noenc \
  -keyout /srv/data/jarvis/tls/jarvis.key -out /srv/data/jarvis/pki/jarvis.csr \
  -subj '/CN=jarvis.home'
sudo tee /srv/data/jarvis/pki/jarvis.ext >/dev/null <<'EOF'
subjectAltName=DNS:jarvis.home
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
EOF
sudo openssl x509 -req -in /srv/data/jarvis/pki/jarvis.csr \
  -CA /srv/data/jarvis/pki/ca.crt -CAkey /srv/data/jarvis/pki/ca.key \
  -CAcreateserial -out /srv/data/jarvis/tls/jarvis.crt -days 365 -sha256 \
  -extfile /srv/data/jarvis/pki/jarvis.ext
sudo chmod 600 /srv/data/jarvis/pki/ca.key
sudo chown 10001:10001 /srv/data/jarvis/tls/jarvis.key /srv/data/jarvis/tls/jarvis.crt
sudo chmod 400 /srv/data/jarvis/tls/jarvis.key
sudo openssl verify -CAfile /srv/data/jarvis/pki/ca.crt /srv/data/jarvis/tls/jarvis.crt
sudo openssl x509 -in /srv/data/jarvis/pki/ca.crt -noout -fingerprint -sha256
sudo ss -ltnp 'sport = :443'
# Continuar SOLO si443 esta libre.
```

Transferir SOLO ca.crt mediante canal seguro (SSH o soporte local), nunca ca.key
ni jarvis.key. Comparar huella por canal independiente antes de confiar. En
Windows, importar CA al almacen del usuario (no afecta otros usuarios Windows):

```powershell
certutil -user -addstore Root .\jarvis-local-ca.crt
```

En el Ubuntu que ejecuta probe Python, instalar SOLO el certificado publico
despues de verificar su huella:

```bash
sudo install -m 644 /srv/data/jarvis/pki/ca.crt /usr/local/share/ca-certificates/jarvis-local-ca.crt
sudo update-ca-certificates
```

En otros dispositivos instalar esa CA mediante su gestor de confianza; algunos
navegadores tienen almacen propio. No omitir errores TLS ni usar curl -k.
Eliminar confianza al retirar esta CA y renovar hoja antes de365 dias.

Definir una segunda funcion, copiando EXACTAMENTE los mismos overlays del dc
real y anadiendo el HTTPS al FINAL; no editar/reemplazar esos archivos:

```bash
dctls() {
  sudo env -u JARVIS_MODEL_PROFILE -u JARVIS_RUNTIME_MEMORY_MIB \
    JARVIS_MODEL_TIMEOUT="${JARVIS_MODEL_TIMEOUT:-120}" LLAMA_THREADS="${LLAMA_THREADS:-4}" \
    JARVIS_MODELS_DIR=/srv/data/jarvis/models docker compose --env-file .env.local \
    -f docker-compose.yml -f docker-compose.local.yml -f docker-compose.app.yml \
    -f docker-compose.tools.yml -f "$CFG/compose.lan.yml" \
    -f "$CFG/compose.home-reset.yml" -f "$CFG/compose.home.yml" \
    -f docker-compose.https.yml "$@"
}
dctls config --quiet
dctls up -d --build jarvis-web jarvis-ingress
curl --cacert /srv/data/jarvis/pki/ca.crt -fsS https://jarvis.home/ready
```

Abrir https://jarvis.home en Windows y otro dispositivo CON confianza instalada,
sin advertencias. Iniciar sesion de nuevo: la cookie es Secure; las mutaciones
con Origin HTTP ahora fallan403. Paginas HTTP redirigen en navegador antes de
mostrar/usar contrasenas; esto no protege el HTTP frente a manipulacion de red,
por lo que la entrada cotidiana debe ser URL HTTPS guardada directamente.
No confiar en X-Forwarded-Proto para decidir Secure: lo determina el origen
configurado por operador. Terminar transicion SOLO despues de validar LAN,
streaming, sesiones, reinicio y unit systemd: actualizar su lista de overlays
para incluir HTTPS. Hasta entonces conservar copia de funcion/config HTTP.
Tras aceptar HTTPS, el operador puede retirar publicacion80 de SU overlay;
no retirar127.0.0.1:8080 de diagnostico ni abrir interfaces adicionales.

## Restauracion

Antes de volver atras, detener web/runtime, guardar otra copia del estado NUEVO
(incluidas cuentas/conversaciones posteriores) y retirar HTTPS de la funcion
Compose/unidad si se habia activado. No arrancar #28 sobre SQLite v1: su antiguo
INSERT sin owner no es compatible y su interfaz compartida expondria todo.
El respaldo previo pertenece al estado ANTERIOR, no incorpora cambios nuevos.

```bash
set -euo pipefail
# Si es una terminal nueva, volver a definir CFG y dc con los overlays revisados.
read -r -p 'Ruta completa del backup PREVIO auth-...: ' BACKUP
BACKUP=$(realpath -e -- "$BACKUP")
case "$BACKUP" in /srv/data/jarvis/backups/auth-*) ;; *) echo 'Backup fuera de la ruta prevista'; exit 1;; esac
# Usar dctls stop si fue la configuracion activa:
dc stop jarvis-web llama-runtime
AFTER="/srv/data/jarvis/backups/auth-after-$(date -u +%Y%m%dT%H%M%SZ)"
sudo install -d -m 700 "$AFTER"
sudo cp -a /srv/data/jarvis/state "$AFTER/state"
RESTORE_SHA=$(sudo cat "$BACKUP/previous-sha")
git cat-file -e "$RESTORE_SHA^{commit}"
git switch --detach "$RESTORE_SHA"
# Comprobar BACKUP concreto y ambos destinos antes de mover/copiar:
sudo test -f "$BACKUP/state/web/jarvis.sqlite3"
sudo mv /srv/data/jarvis/state/web "$AFTER/web-current"
sudo cp -a "$BACKUP/state/web" /srv/data/jarvis/state/web
sudo mv /srv/data/jarvis/state/runtime "$AFTER/runtime-current"
sudo cp -a "$BACKUP/state/runtime" /srv/data/jarvis/state/runtime
dc config --quiet
dc build jarvis-web jarvis-ingress
dc up -d
curl -fsS http://jarvis.home/ready
```

No sobrescribir modelos, claves internas, .env ni overlays que no cambiaron.
Si se cambio una unidad de arranque/origen, restaurarla desde la copia revisada.
Rollback a #28 recupera politica de clave compartida y HTTP: restringir acceso
LAN durante restauracion. Para volver a esta entrega con estado v1 conservado,
detener servicios y recuperar las copias `AFTER`; no mezclar tablas a mano.
Alternativa de restauracion de migracion fallida: con web detenida y respaldo
identificado, copiar el SQLite `before-auth-v1-...` al estado, luego repetir
bootstrap. Verificar integrity_check y contenido SINTETICO, no publicar datos.
Al volver de HTTPS a HTTP, borrar SOLO las cookies del sitio Jarvis en cada
navegador antes de acceder: una cookie Secure previa no debe usarse por HTTP y
el navegador puede impedir que HTTP la sustituya. El historial persistido no
esta en el navegador y no se borra con esta limpieza.

## Validacion y aceptacion fisica

Pruebas del agente: Windows Python3.13, 120 tests OK (57,431 s); navegador
Edge/Playwright 1280x900 y390x844: login, chat,
recarga, preferencias, admin/denegacion usuario, logout, cookie HttpOnly/Strict,
sin overflow ni localStorage. Capturas locales inspeccionadas, solo datos
sinteticos. TLS real local con certificado fixture confiado y workers cerrados.
Migracion conserva mensajes/resumenes/fuentes/defaults; fallo DDL revierte;
restauracion SQLite probada. Activacion/modelo esta simulada, no inferencia real.
Ubuntu24.04 WSL/Python3.12.3: dependencias instaladas con hashes y 111 pruebas
de aplicacion OK (54,938 s en la primera pasada sin Compose). Una pasada de
suite completa encontro seis fallos del cliente Docker de WSL no habilitado;
se separaron expresamente, sin considerarlos fallos de la aplicacion ni prueba
Docker/i7. Repeticion: 118 tests OK, seis Compose omitidos,112 ejecutados en
47,086 s. Dos tests adicionales comprueban bootstrap interactivo/repetible,
rechazo sin terminal y ausencia de contrasenas en salida. La repeticion Linux
final y SHA de publicacion se registran en el PR.

Compose config valida fake/local y HTTP/HTTPS, web/runtime sin puertos y red
interna; solo relay publica. Sin socket Docker ni privilegios. El cliente Docker
existe pero el daemon no esta disponible: build/up/healthcheck Docker PENDIENTES.
WSL Ubuntu24.04 local NO equivale al i7 ni prueba de imagen Debian.

Evidencia fisica HISTORICA aportada por usuario, no ejecucion del agente: HDD
ext4 rw453 GiB tras reiniciar; primera entrega arranca healthy loopback8080;
i7-3770 4c/8t, flags SSE4.1/SSE4.2/AVX/F16C, sinAVX2/FMA/BMI2/AVX512;
acceso jarvis.home confirmado en base. No valida esta autenticacion, el relay
TLS, nuevas dependencias nativas o rendimiento. WOL sigue no validado.

El operador debe registrar autor/fecha/SHA para los siguientes criterios:

1. Build y healthy en i7 con Argon2id real, memoria y latencia de login medidos;
   login generico/429, sin secretos en logs. No afirmar rendimiento por fake.
2. Dos cuentas en navegadores distintos: preferencias e historial propios;
   admin no puede leer el UUID ajeno. APIs GET/options/delete/stream/continue y
   cancel ID ajeno denegados; usuario no activa modelo ni modifica cuentas/defaults.
3. Logout, expiracion y revocacion por contrasena/rol/deshabilitado, incluyendo
   una generacion activa; CSRF/Origin rechazados; ultimo admin protegido.
4. Ambos perfiles reales: una carga, busy/cancel/timeout/recovery, cuentas,
   preferencias, mensajes, resumenes y fuentes intactos tras cambio de modelo.
5. HTTPS confiado sin excepciones en Windows y otro dispositivo, cookie Secure,
   chat/SSE/cancel y /ready correctos. HTTP queda solo transicion/diagnostico.
6. Recarga, reinicio contenedores e i7: estado, modelo, LAN y HTTPS correctos;
   restauracion del backup ensayada con datos sinteticos y servicios detenidos.

Probe de metricas actualizado usa login interactivo, cierra sesion al terminar,
no imprime respuesta/credenciales y conserva TTFT interfaz/latencia separadas:

```bash
# Tras instalar requisitos en venv y confiar CA en el cliente utilizado:
python scripts/probe_conversation.py --base https://jarvis.home --user USUARIO
# Solo muestra puntual de memoria/CPU, no pico ni benchmark:
sudo docker stats --no-stream $(dc ps -q)
```

No reemplaza TTFT del runtime ni los 20 casos/rubrica ya fijados. Conservar
tokens reales, truncamiento, latencia completa, pico RSS/cgroup/swap y fallos
por perfil en la matriz A-C. Siguiente tarea: validacion fisica multiusuario y
HTTPS de esta entrega en el i7 antes de aceptar el PR o retirar HTTP LAN.
