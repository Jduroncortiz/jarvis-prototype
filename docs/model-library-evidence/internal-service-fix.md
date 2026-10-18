# Corrección del destino interno de la biblioteca

Base exacta `cef40ce7d9b674fbd97e5091bbbe4ad116166318`, mismo PR #50 y rama
`codex/model-library`. No se modifican las ramas #48/#49 ni se despliega.

## Reproducción y cambio

Antes de corregir producción se añadió y ejecutó
`test_service_name_real_http_state_create_cancel_and_authentication`:
**falló**, HTTP 503, `library_unavailable`, frente a 200 esperado, 0,988 s.
El código de esa base permitía `model-manager` en `fixed_addresses`, pero no
en `InternalConnection.__init__`; esta última rechazaba el destino con
`invalid_internal_service` y el cliente lo convertía en indisponibilidad.

Ahora ambas rutas comparten `INTERNAL_SERVICES`: exactamente `searxng`,
`jarvis-tools`, `llama-runtime`, `model-manager`. Se conserva la excepción
preexistente `127.0.0.1` solo para conexión directa local, no para el resolvedor
de servicios. No se admiten nombres arbitrarios, sufijos, alias o URLs.
No cambian validación de IP privada, peer, deadline, TLS público, SSRF,
credenciales, autorización de propietario, Origin o CSRF.

## Alcance real de las pruebas

El nuevo caso usa `LibraryClient` con su host predeterminado `model-manager`
y el puerto efímero del servidor de prueba. Solo se sustituye DNS por
`127.0.0.1`: el cliente RPC, `InternalConnection`, sockets, HTTP, servidor del
gestor y autenticación son reales. La prueba pasa también por el servidor web
con sesión/Origin/CSRF reales de cuentas sintéticas. HF y runtime del gestor
son fixtures controlados; no se descargan pesos para esta regresión.

Se comprueban estado, registro, instalación cancelada, cancelación ajena
rechazada, operaciones privadas, parciales limpios y clave de servicio
incorrecta rechazada con 403. Otra regresión rechaza destinos no autorizados
antes de invocar DNS o abrir un socket, tanto en cliente como en las dos
primitivas de transporte. Los tests anteriores con host `127.0.0.1` no cubrían
el incidente; ni los ciclos GGUF directos ni un gestor healthy probaban esta
ruta web por el nombre de Compose.

```bash
PYTHONPATH=src:tests python -m unittest test_library_api
PYTHONPATH=src:tests python -m unittest test_library_api test_model_library test_general_search
PYTHONPATH=src python -m unittest discover -s tests
git diff --check
```

Primera repetición focalizada Windows: 33 pruebas en 14,819 s, correctas con
una omitida (symlink sin privilegios). Compose básico, integrado y LAN/HTTPS:
`config --quiet` 0/0/0 en Windows; **no ejecución de contenedores**.

Suite completa posterior al arreglo:

* Windows Python 3.13: **406 pruebas en 203,875 s, correctas con una omitida**;
  [salida completa](internal-service-windows.txt).
* WSL Linux Python 3.12: **406 en 211,805 s, nueve fallos**, todos al invocar
  Compose mediante el stub de Docker Desktop sin integración WSL. Incluye los
  dos subcasos del test de biblioteca. No hay otros fallos; no se declara
  verde la suite Linux. [Salida completa](internal-service-linux.txt).
* Linux aislado, gestor/API: **22 correctas en 11,528 s**, incluidas la ruta
  `model-manager`, autenticación/cancelación y protección de symlinks.

## Guía y validación pendiente

La [guía integrada](../model-library.md) usa `sudo docker` y explícitamente
`--env-file "$WORK/.env.local"`; respalda ese archivo, no lo deduce de etiquetas.
Comprueba variables/rutas contra los contenedores antes de detenerlos y
compara la configuración siguiente con la anterior antes de construir.
No exporta un perfil ni reemplaza `JARVIS_MODELS_DIR`; preserva todas las
claves existentes y añade solo cuatro claves nuevas en primera instalación.
Si C ya existe conserva sus rutas, registro y secretos sin repetir preparación.
Restaurar imágenes incluye el dotenv anterior. Se conservan overlays reales,
Recognition, LAN/HTTPS, voz, cuentas y certificados; sin bootstrap.

Se validó sintaxis de ocho bloques Bash y compilación de Python embebido.
Ensayo con JSON/dotenv **sintéticos**: detecta deriva de perfil y rutas antes y
después, conserva contenido original y no sobrescribe claves ya existentes.
No se ejecutaron esos comandos en el servidor ni se leyeron secretos del usuario.

`docker info` local sigue fallando al conectar a `docker_engine`: no hay daemon
disponible. **Web → model-manager por DNS real de Compose sigue pendiente**;
la guía contiene un `exec` desde web que utiliza `LibraryClient` con su host
y puerto predeterminados y la credencial interna montada, sin imprimirla.
Después requiere comprobar la UI autenticada y operaciones propias.

Los resultados previos de GGUF/voz permanecen históricos, no se atribuyen a
esta revisión ni sustituyen la aceptación física del i7. Se mantienen los
fallos WSL/Compose, transferencia HF sin causa confirmada, Windows HTTP 10053
y Whisper small -9 ya documentados. No se declara aceptación de rendimiento,
calidad o naturalidad por resolver este bloqueo de transporte.
