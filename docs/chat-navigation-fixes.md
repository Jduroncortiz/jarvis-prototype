# Chat y estados de navegacion

Base verificada: #29, rama codex/multiuser-auth, HEAD y SHA publicado
cf3cb930f929929717dcc0f4ce4234fb06951ffd; base #28
d97f9688823ba072f729b31fc99cedccc536d816. #29 abierto/en borrador, sin integrar.
Arbol local limpio antes de comenzar. Esta rama codex/chat-navigation-fixes
depende de #29; no repite autenticacion ni sobrescribe cambios locales.

## Correcciones

Sin min-height35vh en history. El envio crea visualmente dos turnos inmediatos,
usuario y respuesta pendiente, DENTRO del historial. start confirma IDs de ambos
registros creados atomicamente; deltas se guardan antes de enviarse y actualizan
el mismo nodo. Reconciliacion por ID, sin reinsertar todos los turnos ni mover
la respuesta a otra zona al finalizar. Si no se confirma envio, se conserva el
mensaje en el editor; no se reenvia automaticamente tras recargar.
Antes de confirmacion start, el turno visual es provisional: se advierte al
intentar salir mientras sigue sin confirmar. No se guarda historial en navegador.
Titulo y boton de seleccion se actualizan al enviar para evitar reflow tardio de
titulos largos en movil; la aceptacion sustituye IDs, no recrea el turno.

Cancelacion/desconexion conservan texto parcial y estado cancelled; reinicio
mantiene la politica interrupted de #29. Recarga consulta estado de la operacion
SOLO del propietario y recupera el historial persistido, con polling mientras
siga activa; permite cancelar esa peticion sin duplicarla. No resume inferencia
ni crea otra peticion. No existe nueva API de operaciones ajenas.

Modo efectivo combina conversacion > usuario > global como antes. Casilla
deshabilitada en disabled o sin servicio/motor reconocido, con explicacion de
activacion. Motor configurado no es prueba de conexion: lo aclara la interfaz.
No hay health externo ni busqueda real inventados por mostrar un motor instalado.

Coordinador persiste eventos navigation: no_query, querying, sources_read,
failed. Enlaces sin texto/status de lectura no se clasifican como fuentes
leidas y no habilitan inferencia basada en fuentes. Mensajes del modelo no
determinan esos estados. sources legacy se conserva para clientes existentes.
Cada request actualiza su registro web_runs sin duplicarlo. No cambia esquema
de cuentas ni requiere otra migracion. Registros antiguos sin assistant se
muestran junto a su turno user correspondiente, no se pierden las fuentes.

Fuentes encontradas y contenido leido se separan dentro del turno de respuesta,
ligados por request_id y protegidos por propiedad como el resto del historial.
Leer no certifica precios ni conclusiones. Jarvis no lee el historial del
navegador: solo usa la consulta actual y datos propios de conversaciones.
Fetcher, pinning DNS/TLS/SSRF, secretos y redes no cambian.

Propuesta (NO implementada) en [busqueda general](general-search-proposal.md):
SearXNG privado, requisitos/Valkey/egress, limites y presupuesto por medir;
busqueda, lectura y precios dinamicos son capacidades diferentes. No hay
fuente de tarifas de vuelos verificada ni promesa de precios actualizados.

## Pruebas reproducibles

```bash
PYTHONPATH=src python -m unittest discover -s tests
docker compose -f docker-compose.yml -f docker-compose.local.yml \
  -f docker-compose.app.yml -f docker-compose.tools.yml \
  -f docker-compose.home-reset.yml -f docker-compose.home.yml \
  -f docker-compose.https.yml config --quiet
git diff --check
```

Runner de navegador con cuentas, respuesta lenta y fuentes SINTETICAS, sin
red externa y sin acceso al estado del i7. Usar solo como fixture de prueba,
nunca como despliegue/credenciales de produccion. Playwright1.62.1 y Edge
instalado; dependencia SOLO de QA, no de imagen Docker:

```bash
# Terminal1, entorno con requirements.auth.txt instalado:
PYTHONPATH=src python tests/browser/serve_chat_navigation.py
# Terminal2, Node moderno (validado24.19.0) y Edge disponible:
npm ci --prefix tests/browser --ignore-scripts
node tests/browser/chat_navigation.cjs
# Ctrl+C en terminal1 al finalizar. Capturas en .validation/, ignoradas.
```

En Windows establecer PYTHONPATH=src con $env:PYTHONPATH='src'. El runner usa
solo127.0.0.1:8093 y directorio temporal. Valida1280x900 y390x844, envio inmediato,
primer delta antes del fin, misma identidad/posicion documental al cancelar,
sin duplicados, parcial conservado al recargar durante/despues de streaming,
modo/casilla, querying/fallo/fuentes en su turno y cuenta diferente sin historial.
El scroll de Playwright al pulsar un boton NO se cuenta como desplazamiento
del nodo: la comprobacion usa coordenadas del documento, no del viewport.

Regresiones Python nuevas: IDs/pending antes de start, estado antes de tools,
fallo sin contenido, timeout/desconexion no quedan querying, fuentes por request
y persistencia. Suite completa conserva pruebas multiusuario y controles SSRF.
Resultados exactos y SHA final se registran en el PR.

Validacion del agente: Windows/Python3.13,127 tests OK (55,229 s);
Ubuntu24.04 WSL/Python3.12.3,127 tests,121 ejecutados OK y seis Compose
omitidos (49,133 s). Esas seis comprobaciones se ejecutan con cliente Windows.
Compose base y completo app/tools/home/HTTPS config correctos; diff --check
correcto. Edge/Playwright1.62.1 (Node24.19.0) pasa ambas resoluciones, incluyendo
titulos Unicode largos, fuentes historicas sin assistant y una barrera que
demuestra mensaje visible ANTES de aceptar el servidor. Capturas sinteticas
inspeccionadas localmente. No se realizaron consultas externas reales en QA.

## Actualizacion fisica pendiente

Ningun comando remoto ejecutado por el agente. Conservar .env.local, estado y
overlays externos; seguir [guia multiusuario](multiuser-auth.md) para backup,
actualizacion/rollback y configuracion real, usando SHA de ESTE PR. Si #29 aun
no esta instalado, aplicar su bootstrap interactivo y migracion respaldada antes
de arrancar. No volver a asignar historial si ya esta en version1.

```bash
git status --short
git fetch origin codex/chat-navigation-fixes
git switch --detach origin/codex/chat-navigation-fixes
git rev-parse HEAD
# dc/dctls es la funcion del operador, con TODOS sus overlays originales:
dc config --quiet
dc build jarvis-web
dc up -d jarvis-web
curl -fsS http://127.0.0.1:8080/health
# Si HTTPS ya fue validado, usar dctls en vez de dc y probar URL HTTPS confiada.
```

Probar escritorio y movil LAN con dos cuentas, ambos perfiles reales: enviar
respuesta larga, cancelar y recargar durante respuesta; un user y un assistant
por peticion, texto parcial intacto y fuentes solo junto al turno correcto.
Cambiar preferencias/modo, comprobar casilla y modo efectivo; consultar con
motor instalado y provocar fallo sin inventar fuentes. Reiniciar contenedores
e i7; comprobar estado/interrupted, acceso y aislamiento sin cambiar modelo.
Registrar autor/fecha/SHA y resultados; no publicar mensajes o credenciales.

Docker build/up/healthy e i7/HTTPS/modelos quedan pendientes si daemon no esta
disponible localmente. SearXNG no instalado ni validado; sus presupuestos son
propuestos. Sin merge, cierres de issues/hitos o aceptacion nueva de M0/WOL.
