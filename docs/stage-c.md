# C: consulta web e integracion

Documento historico de C. La rama multiusuario sustituye la clave del navegador
por sesiones: seguir [la nueva guia](multiuser-auth.md). Probe ahora usa --user
y contrasena interactiva, no --token-file.

Rama codex/web-tools; base #27/B 8f33fc51c1a92206d708ed68c04cb1ef45082682.
Depende de #26/A y #25; PR separado/en borrador. Sin merge ni cierres.
Plan previo next-stage-plan.md. Base LAN jarvis.home confirmada por usuario;
esta etapa completa no esta validada fisicamente en el i7.

## Busqueda sin pagos

Default explicito: Wikipedia en espanol, API publica gratuita, sin clave.
Busqueda ENCICLOPEDICA, no buscador general ni fuente adecuada para cotizaciones,
noticias instantaneas o compras. Search + TextExtracts, hasta tres resultados y
dos introducciones leidas; enlaces a los articulos, metodo de lectura registrado.
APIs documentadas: [Search](https://www.mediawiki.org/wiki/API:Search/en) y
[TextExtracts](https://www.mediawiki.org/wiki/Extension:TextExtracts).
No proveedor de IA externo: inference sigue local por CPU; la herramienta envia
solo la consulta actual a un sitio publico, no el historial al buscador.

Alternativa optativa: JARVIS_SEARCH_BACKEND=duckduckgo-html (operador, reinicio
web/tools). [DuckDuckGo ofrece HTML sin JavaScript](https://safe.duckduckgo.com/duckduckgo-help-pages/features/non-javascript),
pero parsear result__a/uddg es SCRAPING FRAGIL, no API estable ni SLA: bloqueos,
CAPTCHA y cambios de HTML producen fallo visible. No evadirlos ni inventar links.
No fallback automatico entre motores. SearXNG se investigo: su
[API JSON](https://docs.searxng.org/dev/search_api.html) depende de formatos
habilitados por cada operador y puede devolver403; no se escoge instancia publica
arbitraria ni se anade una instalacion extra sin evaluacion.

## Arquitectura y limites

jarvis-tools ejecuta HTTP/DNS/parseo y tiene tools-egress; web y runtime conservan
SOLO local-only internal:true, sin puertos. Tools no publica puerto y usa secreto
distinto, que no se monta en runtime. Solo el coordinador tiene el cliente/key.
Sin privilegios, socket Docker, host network, comandos generados por modelo ni
tool calling nativo obligatorio. El relay existente conserva bridge de entrada
para publicar LAN; no es la herramienta de internet y solo conecta al destino
fijado. Esa ruta de bridge no equivale a aislamiento de un relay comprometido:
el aislamiento fisico y firewall del host siguen siendo validacion del operador.

Plan determinista: disabled nunca consulta; requested exige checkbox; automatic
consulta con palabras clave/URL de la peticion actual. No decision autonoma
ilimitada ni solicitudes producidas por el modelo. Quita prefijo simple Busca/
Consulta, limita query240 caracteres, lectura directa admite URL HTTP(S) publica.
No soporta buscadores complejos, sitios con login, JS, descargas PDF o imagenes.
No seguir subrecursos. Cada operacion: una busqueda + maximo dos lecturas,
maximo seis HTTP contando redirects, dos saltos/fetch, 20 s total, DNS2 s,
socket<=3 s/restante, 512 KiB por documento, extracto2400 caracteres/pagina
(1200 por fuente enviados al modelo). Content-Encoding comprimido rechazado.
JSON solo se admite para API enciclopedica fijada, no para lectura arbitraria.

Correccion posterior en la MISMA rama #28: [plazo absoluto HTTP/TLS](web-deadline-fix.md)
interrumpe tambien connect/handshake/cabeceras y metadatos chunked lentos;
no basta el timeout por lectura. Cierra recursos/join del vigilante y libera
slot antes de escribir al cliente. Regresiones locales y Docker/i7 pendientes
se distinguen en esa guia; el SHA inicial no contenia esta correccion.

SSRF: esquema/puerto/credenciales/control chars validados; TODAS las direcciones
DNS deben ser globales. Bloquear privados/loopback/link-local/metadatos, Azure
168.63.129.16, IPv4-mapped privado, 6to4/Teredo, multicast/reservados. Resolver
mediante helper Python FIJO sin shell, matable tras2 s, sin comandos del usuario.
Conexion fijada a IP comprobada, peer revisado, HTTPS CA/SNI para hostname original.
Revalidar cada redirect y cada nueva lectura, sin proxy de entorno, cookies o
credenciales. La pagina no ejecuta JS/imagenes ni puede generar una segunda
consulta del coordinador. Este control no es sandbox de un tools comprometido.

Contenido como JSON de datos en rol user, nunca system; instrucciones del sistema
permanecen constantes. Resultados encontrados, texto leido y respuesta/conclusion
generada se separan en interfaz. Fuentes verificadas por el componente se persisten
en web_runs y sobreviven recarga/reinicio; no instrucciones del modelo ni logs.
Si no se lee ninguna fuente: error determinista, SIN inferencia que invente fuentes.
Datos externos deben caber junto con la ultima solicitud; si no, context_exceeded,
no omitir silenciosamente las fuentes y presentar respuesta como basada en ellas.
No afirmar inmunidad semantica del LLM a prompt injection: se protege el control
y la red, pero correccion de conclusiones/obediencia textual requiere evaluar.
Las citas del listado se basan en fuentes reales; el texto generado puede errar.

Muestreo/longitud/timeout siguen genericos y contextuales. Config muestra backend
instalado y enciclopedico, distingue valores propios/globales y permite volver
a herencia global. Activacion rechaza tambien preparacion de conversacion activa;
el proveedor mantiene su propio gate para /api/chat antiguo. Shutdown se vuelve
a comprobar tras crear descriptor de hijo, sin lanzar tras cierre del supervisor.
Hardening de transporte: resumir antes de enviar historiales >48 KiB o >64 turnos
al contador, y contar SIEMPRE el candidato definitivo con tokenizador real.
Limites actuales: 100 conversaciones, 1000 mensajes/conversacion, usuario4 KiB y
respuesta16 KiB. No sustituyen presupuesto de tokens ni el limite de memoria;
errores/limites son explicitos y conservan texto parcial, sin historial inventado.

## Comprobaciones del agente

Windows/Python3.13, Compose2.23.3: 88 tests OK (19,194 s), config Compose
basico/local/app/tools/LAN y diff --check correctos, incluidos ajustes JSON.
Docker daemon sigue no disponible (pipe docker_engine).
Regresiones nuevas de SSRF/DNS mixto/rebinding/redireccion antes de conectar,
pinning, deadline, tamano/tipo/compresion/incompleto, scripts sin ejecucion,
plan y privacidad, Wikipedia vs alternativa SIN fallback, fallo sin fuentes/
sin inferencia, datos externos en roles bajos, URLs del modelo SIN ejecucion,
fuentes persistentes, key/longitudes rechazadas SIN lectura, aislamiento Compose.
Tambien transporte de historial, entrada/salida acotada y limpieza del slot.

Prueba REAL en este Windows (no i7): Wikipedia query sintetica Intel Core i7
devolvio Intel Core i7, Intel Core i7 (Nehalem), Sandy Bridge; lectura real por API
de introducciones de 1903 y 984 caracteres. Lectura HTTPS real de example.com
correcta (HTML577 caracteres). Intento DuckDuckGo fallo por HTTP, no se declara
validado. No son datos personales ni inferencia por nube.
Playwright/Edge headless: busqueda/lectura REAL via servicio HTTP en loopback,
inferencia fake-test, fuentes encontradas/leidas visibles y persistentes al recargar,
1280x900 y390x844, sin erroresJS ni overflow. Capturas inspeccionadas, .validation
local ignorado. No Docker ni red/container/i7 real en estas pruebas.

## Arranque fisico integrado

En i7 usar SHA completo del PR, mantener todos los overlays locales, .env.local
y modelos. No cambiar flags AVX conservadores, runtime fijado ni imagen por digest.
No considerar esta etapa compatible/rapida por flags de CPU o pruebas Windows.

```bash
cd ~/proyectos/jarvis-prototype
git status --short
git fetch origin codex/web-tools
git switch --detach origin/codex/web-tools
git rev-parse HEAD
findmnt /srv/data
sudo python3 scripts/init_state.py /srv/data/jarvis/state
sudo chown 10001:10001 /srv/data/jarvis/state/web /srv/data/jarvis/state/runtime /srv/data/jarvis/state/admin-token /srv/data/jarvis/state/tools-token
sudo chmod 700 /srv/data/jarvis/state/web /srv/data/jarvis/state/runtime
sudo chmod 400 /srv/data/jarvis/state/admin-token /srv/data/jarvis/state/tools-token
CFG="$HOME/.config/jarvis"
dc() {
  sudo env -u JARVIS_MODEL_PROFILE -u JARVIS_RUNTIME_MEMORY_MIB \
    JARVIS_MODEL_TIMEOUT="${JARVIS_MODEL_TIMEOUT:-120}" LLAMA_THREADS="${LLAMA_THREADS:-4}" \
    JARVIS_MODELS_DIR=/srv/data/jarvis/models \
    docker compose --env-file .env.local -f docker-compose.yml \
    -f docker-compose.local.yml -f docker-compose.app.yml -f docker-compose.tools.yml \
    -f "$CFG/compose.lan.yml" -f "$CFG/compose.home-reset.yml" -f "$CFG/compose.home.yml" "$@"
}
dc config
# Inspeccionar: solo ingress publica, backend wikipedia, runtime6144m,
# web/runtime SOLO internal, tools sin puertos y SIN secreto admin.
dc build jarvis-web llama-runtime jarvis-tools
dc up -d
dc ps
curl -i http://jarvis.home/ready
sudo cat /srv/data/jarvis/state/admin-token
```

Si los overlays reales son diferentes, no sustituirlos: revisar y preservar su
lista, anadir app/tools ANTES de publicacion. Verificar config final y proyecto
correcto; si unidad systemd recrea Compose, conservar parametros y anadir ambos.
Docker autoarranque/montaje /srv/data ya confirmado por usuario en BASE; verificar
de nuevo esta etapa sin atribuir la nueva prueba al agente.

Abrir http://jarvis.home: clave, nueva conversacion, modo requested, checkbox
Consultar internet, mensaje Intel Core i7. Exigir resultados reales, introducciones
leidas/enlaces y conclusion coherente con esas fuentes. En automatic usar Busca
Intel Core i7; disabled debe dar CERO consultas incluso con checkbox. URL directa
https://example.com debe leerse sin JS. URL http://10.42.0.11, loopback, metadatos
y redirects a privado: bloquear antes de conectar, sin fuentes ni inferencia.
Pagina con instrucciones maliciosas no puede cambiar ajustes/ejecutar URLs: comprobar
key/Origin, roles y numero de consultas, ademas de evaluar el comportamiento textual.

Fallo de red reproducible por operador (no cambia la red del runtime):

```bash
dc stop jarvis-tools
# En interfaz requested + checkbox: error visible, sin fuentes inventadas.
dc start jarvis-tools
# Repetir consulta real correctamente.
dc exec -T jarvis-web python -c 'import socket; socket.create_connection(("1.1.1.1",443),timeout=3)'
dc exec -T llama-runtime python -c 'import socket; socket.create_connection(("1.1.1.1",443),timeout=3)'
```

Las ultimas dos deben FALLAR; registrar error real, no inferir aislamiento por DNS.
No solicitar red externa desde inferencia. Tools si puede HTTPS publicos y no leer
LAN via su API. Cancelacion durante inferencia llega al hijo; durante consulta HTTP
no se inicia inferencia tras cancelar, pero la consulta ya iniciada puede agotar
su presupuesto<=20 s: cancelacion inmediata de fetch remoto queda como limitacion.

Repetir toda matriz B (recuerdo A/B, contexto, manual/auto, continuar, streaming,
timeout/cancel/recuperacion, reinicio, configuracion y estado) con LOS DOS perfiles.
Probar activacion fallida/rollback de A sin corromper modelos reales. Los artefactos
faltantes siguen unavailable/503 y no se sustituyen por fake o nube.

## Medicion y aceptacion

Prueba sintetica con metricas de /api/conversations/.../stream sin guardar respuesta
ni clave en salida; crea una conversacion de validacion que puede eliminarse luego:

```bash
sudo python3 scripts/probe_conversation.py --base http://jarvis.home --token-file /srv/data/jarvis/state/admin-token
# JSON: headers NO es TTFT, chat_first_content_seconds SI; chat_complete separado.
# Con runtime idle y perfil ACTIVO indicado por /health, medir TTFT del hijo aparte:
PROFILE=$(curl -fsS http://127.0.0.1:8080/health | python3 -c 'import json,sys; print(json.load(sys.stdin)["profile"]["id"])')
SHA=$(git rev-parse HEAD)
dc exec -T llama-runtime python /app/scripts/evaluate.py --target runtime --suite performance --profile "$PROFILE" --jarvis-sha "$SHA"
sudo docker stats --no-stream $(dc ps -q)
# Esto ultimo es SOLO muestra puntual; usar sample_memory/stats continuos de guia B para pico.
```

Probe registra uso real, finish_reason, truncamiento y latencias de contenido/API,
no promete >128: EXIGIRLO en una respuesta desarrollada real y anotar si falla.
No confundir TTFT runtime con headers/primer evento start de Jarvis. Registrar
20 casos/rubrica inalterados, autor/fecha/SHA, politica nueva y series historicas
separadas, pico RSS/cgroup/swap/OOM y tiempo de carga/activacion/recovery por perfil.

| Criterio | Implementacion/comprobacion | Validacion fisica pendiente |
|---|---|---|
| Recuerdo y conversaciones aisladas | Roles y SQLite probados | Recuerdo semantico con ambos modelos |
| Recarga/reinicio conserva estado | Repositorio y navegador probados | Reinicio Docker/i7 completo |
| Cambio de dos perfiles | Integridad/serializacion/rollback simulados | Binario y GGUF reales, RAM, tiempos |
| Salida >128 y streaming/cancel | Presupuesto y HTTP progresivo probados | Tokens/latencias/cancel/recuperacion reales |
| Saturacion y fallos explicitos | Resumen extractivo/traza/fallo probados | Calidad y detalles conservados en modelo |
| Busqueda con fuentes/fallo | REAL Windows Wikipedia, fallo sin inferencia | Servicio Docker i7 y conclusiones del modelo |
| Web no controla sistema ni LAN | Roles/SSRF/plan/pruebas negativos | Aislamiento real y prueba adversarial textual |

## Restauracion y riesgos

Volver a B: detener tools y retirar overlay tools, conservar app/LAN, reconstruir
web/runtime de SHA de B y up; no eliminar SQLite ni modelos/secretos. Respaldar
SQLite con web detenida y secretos aparte antes de cualquier restauracion.
No borrar conversaciones/estado al cambiar modelo. Sin merge ni issues/M0 cerrados.

Riesgos pendientes: HTTP compartido LAN sin TLS, operador unico; resumen con
perdida; razonamiento/citas del LLM no garantizados; Wikipedia no busqueda general;
DDG fragil/no validado; cancelacion de consulta hasta20 s; memoria/rendimiento real
sin aceptar; sin cuotas de disco por usuario ni aislamiento multiusuario.
No voces, agentes, herramientas de comandos ni descarga/ejecucion arbitraria.
Siguiente tarea: matriz fisica A/B/C en i7 para ambos perfiles, con SHA y metricas,
antes de evaluar mejora del motor general (p.ej. SearXNG autohospedado).
