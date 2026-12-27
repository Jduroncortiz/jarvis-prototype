# Despliegue

La preparación optativa de la API de voz M2M para HomeVoice se registra en
[HV-AI-03](voice-api-release.md). Su overlay y autorización son independientes
del navegador.

Esta rama contiene las entregas A-C y autenticacion multiusuario basada en #28.
La guia vigente es [multiusuario, HTTPS y restauracion](multiuser-auth.md).
La cadena Internet agrega [meteorologia, SearXNG y guia conservando overlays](internet-delivery.md).
No se han cerrado T05/T19/T21, issues, hitos o M0. No hay merge.

## Equipo y evidencia

Inventario aportado por el usuario: Ubuntu Server24.04.5 LTS,
kernel6.8.0-146-generic, amd64; Docker29.9.0, Compose5.6.0; i7-3770 4c/8t,
16 GiB RAM. SSD Samsung128 GB nominales y HDD Seagate500 GB ext4 en /srv/data.
El usuario confirma ext4 rw,453 GiB libres y montaje automatico tras reinicio,
ademas de arranque healthy de la primera entrega y acceso jarvis.home en base.
WOL no validado. Esta evidencia no es ejecucion remota del agente ni acepta la
autenticacion, Argon2id, TLS o ambos perfiles reales de esta nueva entrega.

Flags fisicos SSE4.1/SSE4.2/AVX/F16C presentes; AVX2/FMA/BMI2/AVX512 ausentes.
No confundirlos con validacion del binario/modelo. Se conservan compilacion
conservadora, commits, digest y hashes de las entregas CPU. Sin GPU, nube o pagos.

## Topologia actual

`jarvis-ingress` publica solo127.0.0.1:8080 por defecto y reenvia a `jarvis-web`;
web/runtime permanecen exclusivamente en red interna. Overlays LAN del operador
pueden publicar relay en10.42.0.127:80. HTTP LAN transmite contrasenas y sesiones
sin cifrar; el overlay optativo HTTPS usa CA local de confianza y443 en esa IP,
sin ACME ni apertura del router. Mantener overlays/acceso hasta validar cambio.
Python directo escucha en127.0.0.1 por defecto y requiere estado y origen exacto.

Base fake-test tiene la misma autenticacion y volumen persistente. App sustituye
el volumen por bind externo /srv/data/jarvis/state/web; runtime tiene estado
independiente y control secreto, tools otra clave separada. Ninguna clave interna
autentica al navegador. Una sola carga/operacion de modelo GLOBAL; datos de
cuentas y conversaciones no dependen del perfil elegido.

## Prueba nueva aislada

```bash
export JARVIS_PUBLIC_ORIGIN=http://127.0.0.1:8080
docker compose build jarvis-web jarvis-ingress
docker compose run --rm --no-deps jarvis-web python -m jarvis.bootstrap
docker compose up -d
curl -fsS http://127.0.0.1:8080/health
# Abrir http://127.0.0.1:8080/login con la cuenta creada, sin clave compartida.
```

Sin contrasena por defecto ni en argumentos. El comando requiere terminal
interactiva. `/api/chat` exige sesion/CSRF/Origin igual que las otras APIs.
Antes de actualizar un estado existente: detener web, respaldo, migracion
confirmada al primer admin, revisar config y reconstruir segun la guia vigente.
No usar `down -v`, sobrescribir overlays ni arrancar #28 sobre esquema v1.

## Validacion

Checks locales y simulados se registran en [la entrega](multiuser-auth.md) y PR.
Docker daemon local no disponible: build, healthy, reinicio y HTTPS confiado en
LAN quedan para el operador en i7. WSL no es ese equipo. Antes de aceptar,
ensayar restauracion con datos sinteticos y validar perfiles, cuentas, aislamiento
API/SSE/cancel, revocacion, memoria, latencias y persistencia tras reiniciar.
Compatibilidad ARM/RPi tampoco esta confirmada por existencia de Compose.

Evidencia historica de la primera entrega: [registro](first-executable-delivery.md).
No sustituye criterios completos ni benchmark de inferencia. Dependencias y
modelos requieren conexion de instalacion; inferencia es exclusivamente local.
