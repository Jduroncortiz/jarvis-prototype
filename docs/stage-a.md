# A: configuracion y activacion

Documento historico de A. En la rama multiusuario, la clave ya NO autentica al
navegador; seguir [actualizacion, HTTPS y restauracion](multiuser-auth.md).

Base #25 ff222e1b2d08788fc399031efa89060a8978421e; rama
codex/persistent-settings, PR separado contra codex/lan-dns-access.
Plan previo en next-stage-plan.md. Sin merge ni cierre de issues/hitos.

## Implementado

Contratos Turn/ModelRequest/ModelResponse/ProviderCapabilities separan interfaz,
coordinador y proveedor. Capacidades anuncian contexto, maximo de salida,
streaming, muestreo y herramientas nativas; fake-test se conserva explicitamente.
En esta fase las preferencias de longitud/muestreo/web se guardan; su uso por
conversaciones/streaming/herramientas corresponde a B/C, no se declara completo.

StateStore SQLite persiste opciones globales en /state/jarvis.sqlite3, fuera de
imagen. Pagina /settings distingue perfil, presencia/tamano (no checksum
confirmado), operaciones/fallos y limites de despliegue que requieren reinicio.
No acepta URLs/archivos/flags arbitrarios. Descarga y eliminacion son operaciones
separadas SOLO del operador con scripts/download_model.py y revision manual;
no se habilitan botones que puedan escribir o ejecutar artefactos arbitrarios.

Activacion asincrona de perfil registrado por supervisor sin Docker: ocupado
devuelve 429, verification -> loading -> ready/rejected/rolled_back/unavailable.
No hay porcentaje inventado. SHA/tamano antes de tocar el modelo anterior y
antes de cada Popen. Se detiene el anterior, carga uno solo y valida alias,
contexto y plantilla en /props. Si falla, detiene el nuevo y vuelve al anterior
solo si vuelve a verificar/cargar; doble fallo deja unavailable. Si el proceso
anterior no termina, no lanza otro. Perfil activo se persiste solo tras readiness.
Reinicio usa ese perfil; artefacto invalido al reiniciar no dispara fallback.
El limite global runtime es 6144 MiB para admitir los dos perfiles sin cambiar
Docker desde Jarvis; no es consumo medido ni garantia de compatibilidad del i7.

Proteccion LAN sencilla: clave aleatoria compartida, X-Jarvis-Key, comparacion
constante, Origin exacto para mutaciones, sin cookies ni CORS. No se guarda clave
en URLs/localStorage. Administracion falla cerrada si no hay secreto/estado.
No sustituye TLS ni identidades personales: cualquiera con la clave es operador,
HTTP es visible en LAN y no debe exponerse fuera de dispositivos de confianza.
No registrar prompts/respuestas/claves en diagnosticos. Los parametros quedan
limitados a timeout 1..120, salida manual 1..1536 y muestreo validado.

## Pruebas del agente

Windows: 63 tests OK (16,360 s). Regresiones de persistencia, opciones invalidas,
clave/Origin, artefacto corrupto sin lanzamiento, ocupado/memoria, activacion
persistente, rollback y doble fallo, anterior que no muere sin segundo hijo.
Compose base/local/app/home-reset/home config correcto; diff --check correcto.
Sin daemon Docker ni acceso SSH util en la sesion anterior: build, arranque,
memoria, activacion real y reinicio requieren equipo fisico. Acceso jarvis.home
confirmado por usuario para base, no ejecucion del agente de esta entrega.

## Prueba fisica en i7

Conservar .env.local, ~/.config/jarvis/compose.lan.yml y los overlays de home
existentes. Revisar git status antes de cambiar; usar SHA completo del PR, nunca
reset de cambios locales. Preparar permisos para UID 10001:

```bash
cd ~/proyectos/jarvis-prototype
git status --short
git fetch origin codex/persistent-settings
git switch --detach origin/codex/persistent-settings
git rev-parse HEAD
findmnt /srv/data
sudo python3 scripts/init_state.py /srv/data/jarvis/state
sudo chown 10001:10001 /srv/data/jarvis/state/web /srv/data/jarvis/state/runtime /srv/data/jarvis/state/admin-token
sudo chmod 700 /srv/data/jarvis/state/web /srv/data/jarvis/state/runtime
sudo chmod 400 /srv/data/jarvis/state/admin-token
CFG="$HOME/.config/jarvis"
dc() {
  sudo env -u JARVIS_MODEL_PROFILE -u JARVIS_RUNTIME_MEMORY_MIB \
    JARVIS_MODEL_TIMEOUT="${JARVIS_MODEL_TIMEOUT:-120}" \
    LLAMA_THREADS="${LLAMA_THREADS:-4}" \
    JARVIS_MODELS_DIR=/srv/data/jarvis/models \
    docker compose --env-file .env.local -f docker-compose.yml \
    -f docker-compose.local.yml -f docker-compose.app.yml \
    -f "$CFG/compose.lan.yml" -f "$CFG/compose.home-reset.yml" \
    -f "$CFG/compose.home.yml" "$@"
}
dc config
# Verificar limite 6144 MiB, solo relay publica, web/runtime solo internal.
dc build jarvis-web llama-runtime
dc up -d
dc ps
curl -i http://jarvis.home/ready
# Leer clave solo en terminal propia, no adjuntarla al PR ni a logs:
sudo cat /srv/data/jarvis/state/admin-token
```

Si los overlays fisicos tienen otros nombres/contenido, conservarlos y adaptar
esa lista tras revisar config; no reemplazarlos por archivos del repo. Verificar
que no sobrescriben el nuevo presupuesto de memoria/estado. Jarvis no cambia
Docker/systemd desde la pagina. Si hay unidad que recrea Compose al iniciar,
anadir el overlay app conservando orden/opciones de publicacion.

Abrir http://jarvis.home/settings, introducir clave, guardar opciones, recargar
y volver a acceder: opciones identicas. Activar cada perfil YA instalado y
verificar SHA/alias/contexto, ready y chat despues; anotar duracion y memoria.
Si falta alguno, descargar explicitamente por operador antes de la prueba:
python3 scripts/download_model.py --profile ID /srv/data/jarvis/models.
Sin dos modelos cargados. Probar activacion con peticion activa (429), artefacto
no instalado (rejected sin detener anterior) y fallo de carga/rollback en entorno
de prueba, sin corromper el GGUF real. No modificar casos de evaluacion previos.
Reiniciar contenedores y i7: perfil/opciones persistentes, healthy y LAN correcta.

Sin clave/Origin erroneo, POST de ajustes/activacion debe devolver 403 antes de
leer cuerpo; con perfil desconocido no hay ejecucion. Las opciones web guardadas
no habilitan red de runtime. No aceptar rendimiento sin medir CPU/RSS/cgroup,
swap/OOM, TTFT y latencia completa en i7 con autor/fecha/SHA.

## Restauracion y pendientes

Respaldar estado con contenedores detenidos (SQLite) y secreto aparte, acceso
restringido. Para volver a #25, retirar app de Compose y reconstruir web/runtime
del SHA anterior, conservando overlays LAN, modelos y estado externo; no borrar
SQLite ni secreto. Antes de eliminar un GGUF, verificar que no es activo ni
necesario para rollback y detener runtime: eliminacion no implica seleccion.
Conversaciones, uso de preferencias, streaming y consulta web son B/C.
