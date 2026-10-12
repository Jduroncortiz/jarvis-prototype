# Propuesta: conversacion con modelo local por CPU

Fecha: 12 de octubre de 2026. Propuesta de referencia autorizada para implementar;
seguimiento, ajustes y pruebas en [la entrega CPU](local-cpu-delivery.md).
La evidencia funcional previa corresponde al proveedor ficticio y al SHA
`f45c0a2af551dfd06a384955895b0c3cfdcb7957`; no valida esta propuesta.

## Runtime y modelo propuestos

Usar `llama.cpp`, compilado desde fuentes para CPU, con `llama-server` en un
servicio separado. Permite controlar las instrucciones del binario y mantener
Python sin dependencias de inferencia. Fijar un commit completo de llama.cpp,
imagen base por digest, compilador y opciones en la entrega de implementacion;
no usar `latest` ni `master` como dependencia reproducible. Las fuentes aqui
consultadas son documentacion actual, no un binario validado en el i7.

Modelo candidato: `Qwen/Qwen2.5-1.5B-Instruct-GGUF`, archivo
`qwen2.5-1.5b-instruct-q4_k_m.gguf`. La ficha oficial declara 1,54 mil millones
de parametros, soporte de espanol y licencia Apache-2.0; el archivo Q4_K_M
figura con unos 1,12 GB. Eso es tamano de pesos, no memoria total del proceso.
La calidad cuantizada en este equipo se debe medir, no se deduce de la ficha.
[Ficha oficial](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF),
[archivo y tamano](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/tree/main).

Descarga explicita durante instalacion, solo del archivo elegido. Registrar
revision exacta del repositorio, SHA-256, licencia y tamano; verificar checksum
antes de cargar. Montar `/srv/data/jarvis/models` en solo lectura, nunca todo
`/srv/data`. No descargar automaticamente al arrancar ni ante un fallo.
Comprobar `findmnt /srv/data`, espacio con `df -h` y montaje tras reinicio antes
de depender del HDD. Si falta el montaje o el archivo, fallar de forma clara.

## Compatibilidad de CPU

Intel documenta SSE4.1, SSE4.2 y AVX para el i7-3770; no AVX2.
Es Ivy Bridge: no asumir FMA, BMI2, AVX512 ni extensiones VNNI/AMX.
Confirmar `lscpu` y `grep -m1 '^flags' /proc/cpuinfo` en el servidor y conservar
esa salida como evidencia antes de elegir el binario.
[Especificacion Intel](https://www.intel.com/content/www/us/en/products/sku/65719/intel-core-i73770-processor-8m-cache-up-to-3-90-ghz/specifications.html).

llama.cpp ofrece flags independientes para estas instrucciones. Proponer
compilacion conservadora sin optimizacion nativa del host de build:

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release \
  -DGGML_NATIVE=OFF -DGGML_CPU_ALL_VARIANTS=OFF \
  -DGGML_SSE42=ON -DGGML_AVX=ON -DGGML_F16C=OFF \
  -DGGML_AVX2=OFF -DGGML_FMA=OFF -DGGML_BMI2=OFF \
  -DGGML_AVX_VNNI=OFF -DGGML_AVX512=OFF \
  -DGGML_AVX512_VBMI=OFF -DGGML_AVX512_VNNI=OFF \
  -DGGML_AVX512_BF16=OFF -DGGML_AMX_TILE=OFF \
  -DGGML_AMX_INT8=OFF -DGGML_AMX_BF16=OFF \
  -DGGML_CUDA=OFF -DGGML_VULKAN=OFF -DGGML_BLAS=OFF \
  -DGGML_LLAMAFILE=OFF
cmake --build build --target llama-server llama-bench -j 4
```

Revisar CMakeCache y comandos reales de compilacion en el commit fijado:
ninguna opcion ignorada, ni `-march=native`, `-mavx2`, `-mfma` o equivalente
introducido por dependencias. F16C se desactiva para reducir supuestos, aunque
pueda estar presente. GPU y backends adicionales no se habilitan.
La compatibilidad documental es plausible; su confirmacion requiere cargar y
generar en el i7 sin `Illegal instruction`.
[Opciones oficiales](https://github.com/ggml-org/llama.cpp/blob/master/ggml/CMakeLists.txt),
[compilacion CPU](https://github.com/ggml-org/llama.cpp/blob/master/ggml/src/ggml-cpu/CMakeLists.txt).

## Integracion y alcance

Mantener interfaz HTTP -> coordinador -> `ModelProvider.generate(ModelRequest)`
-> `ModelResponse`. El registro actual solo construye `fake-test`; anadir luego
un proveedor `llama-cpp-local`, sin sustituir el ficticio ni cambiarlo ante fallos.
El adaptador usa HTTP hacia `llama-server` exclusivamente en la red privada de
Compose, con `/v1/chat/completions` y plantilla de chat del GGUF. El formato
compatible no implica usar servicios OpenAI ni una API externa.

El runtime no publica puertos al host. Red Compose interna sin salida a internet
durante uso; interfaz publicada solo en `127.0.0.1:8080` y acceso por SSH.
Validar aislamiento y trafico en la prueba fisica. No aceptar una URL de
proveedor suministrada por el navegador; endpoint interno fijo, sin redirects
ni proxies de entorno. Sin fallback, pagos, voz, herramientas o agentes.

Configuracion inicial: una solicitud activa, 4 hilos, contexto de 2048 tokens,
salida maxima de 128 tokens, temperatura 0 y semilla fija para evaluacion;
`--n-gpu-layers 0`. Comparar 4 y 8 hilos en el mismo equipo antes de cambiar
el valor por defecto. No prometer reproduccion bit a bit entre builds.

Primera entrega real: mensaje y respuesta independiente por solicitud, con
instruccion de sistema en espanol; no persistencia ni historial de varios turnos.
La interfaz debe comunicar este limite y el proveedor/modelo activo. No ampliar
`ModelRequest` con sesiones en esta entrega; el contexto de conversacion
persistente queda para una propuesta posterior.

## Errores y limites propuestos

- Archivo ausente, checksum incorrecto, runtime caido o modelo cargando:
  `ModelUnavailable`, HTTP 503 y mensaje legible, sin respuesta inventada.
- Timeout: conexion de hasta 2 s y plazo total de generacion de 120 s,
  medido con reloj monotono (no solo timeout entre lecturas). Traducir
  `ModelTimeout` a HTTP 504 y cerrar la solicitud al runtime; comprobar que
  se libera el slot, o reiniciar de forma controlada el runtime si no se libera.
- Una solicitud activa; rechazar exceso con 429 sin cola ilimitada.
- Entrada que excede el presupuesto tokenizado del contexto: 400 explicito;
  no truncar silenciosamente. Reservar espacio para sistema y salida.
- Respuesta upstream malformada: error controlado 502. Sin reintentos automaticos
  de generacion, sin cambiar a fake-test, sin registrar prompts ni respuestas.
- `/health` mantiene liveness de Jarvis y anade estado explicito del proveedor;
  la disponibilidad del modelo usa readiness separada y devuelve 503 si no listo.
  El healthcheck del runtime consulta su `/health` con timeout corto.

El servidor oficial documenta salud 503 mientras carga y 200 cuando esta listo.
[Contrato del servidor](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md).

## Protocolo de medida fisica

Registrar SHA Jarvis/runtime/modelo, flags CPU, build, parametros, kernel,
versiones Docker/Compose, espacio libre y carga ajena. Datos exclusivamente
sinteticos; no documentos personales. Resultados con fecha y responsable.

Calidad: fijar antes de probar 20 casos en espanol: 5 de instrucciones/formato,
5 de resumen de texto sintetico, 5 de explicacion o razonamiento sencillo con
respuesta conocida y 5 de incertidumbre/limites (informacion ausente y peticiones
de acciones que no puede realizar). Valorar por caso 0, 1 o 2 en correccion,
cumplimiento y claridad del espanol con rubrica escrita; total maximo 120.
Guardar prompt sintetico, salida y puntuacion humana. Ejemplos: resumir un texto
en tres frases, resolver 17+28, explicar una receta ficticia, reconocer que no
conoce un dato privado y no afirmar que ha guardado una nota. Repetir al menos
dos veces los casos fallidos y documentar variacion; no ocultar errores.

Rendimiento: una carga en frio sin eliminar caches del sistema, anotando que
es frio de proceso; medir tiempo hasta readiness. Luego 3 calentamientos y
20 solicitudes medidas con entradas de aproximadamente 128 y 512 tokens
(10 de cada), salida limitada a 128. Usar `llama-bench` para prefill/decode y
un cliente de medida local con streaming solo para capturar primer token;
la interfaz propuesta sigue entregando respuesta completa. Medir TTFT,
tiempo total y tokens/s, distinguir cold/warm y publicar mediana/p95/maximo
con numero de muestras. Repetir comparativa 4/8 hilos con el mismo conjunto.

Memoria: muestrear cada segundo RSS del runtime y contabilidad del contenedor,
CPU, memoria disponible y swap antes/durante/despues; informar ambos valores
porque mmap/cache afectan la comparacion. Guardar maximo, idle y disco ocupado
por modelo/imagen. La lectura previa de 16,1 MiB y 0,01 % con fake-test no es
una referencia de inferencia. No transformar estas cifras en una estimacion.

## Criterios de aceptacion propuestos

1. Build reproducible CPU, artefactos fijados, arranque y generacion en el i7;
   cero instrucciones incompatibles y cero dependencia de GPU.
2. Funcionamiento con salida a internet bloqueada despues de instalar;
   puerto web solo loopback y runtime solo interno; sin inferencia externa.
3. Chat web devuelve respuesta real en espanol, identificando modelo y limite
   de solicitud independiente. `fake-test` sigue seleccionable explicitamente.
4. Regresiones HTTP actuales correctas; tests de contrato con runtime simulado
   para 503, timeout total, 502, exceso de contexto y concurrencia; integracion
   real separada, nunca descargando modelos durante tests unitarios.
5. Recuperacion demostrada tras archivo ausente/runtime caido/timeout, con slot
   liberado y solicitud posterior correcta; ninguna respuesta fake silenciosa.
6. Calidad: al menos 96/120 y ningun caso que afirme haber ejecutado acciones.
   Umbral propuesto de revision humana, no garantia del candidato.
7. Objetivos propuestos para 128 tokens de salida: p95 TTFT <= 15 s, p95 total
   <= 90 s, pico de memoria del conjunto Jarvis/runtime <= 4 GiB, sin OOM ni
   incremento de swap. Medir primero; si falla, informar y revisar parametros
   o candidato antes de declarar aceptacion, nunca relajar umbrales en silencio.
8. Informe fisico y automatizado separado, con comandos y resultados medidos.
   Montaje HDD tras reinicio y WOL conservan su estado propio; esta entrega
   no cierra automaticamente issues ni M0.

## Siguiente tarea

Revisar esta propuesta y sus umbrales. Tras aprobacion, fijar commit del runtime
y revision/checksum del modelo, comprobar flags y montaje del i7 e implementar
el proveedor local con los tests de errores. No se ha descargado ni ejecutado
un modelo para preparar este documento.
