# C: biblioteca local, límites de confianza

Base B/#49 `ec2fce7c00f7338c67e164784261a186c952b4c3` (A/#48 y #47).
Inspeccionados perfiles, supervisor/activación, cliente local, almacenamiento,
autorización de navegador y transporte público con DNS pinning/deadline.

Diseño previo a la implementación:

* Un gestor no privilegiado es el único escritor de GGUF/registro. Web y
  runtime leen el mismo registro atómico, no mantienen catálogos independientes.
  El registro está separado de SQLite de cuentas/historial. Perfiles existentes
  se conservan; instalación no activa ni cambia preferencias personales.
* Solo Hugging Face público: repositorio/nombre validados, revisión de 40 hex,
  tamaño y SHA-256 obtenidos de metadatos de esa revisión y verificados en
  descarga. TLS, resolución pública fijada y destinos de redirección autorizados;
  sin tokens HF, scripts remotos, proxy de entorno, URL arbitraria o socket Docker.
* La compatibilidad inicial se limita a familias/plantillas ya admitidas por el
  runtime fijado y cuantización CPU admitida. Inspector GGUF acotado, sin ejecutar
  plantillas nuevas: arquitectura, plantilla, contexto y tipo. Un binario/modelo
  nuevo no se declara compatible físicamente con Ivy Bridge sin ensayarlo allí.
* Operaciones persistentes e idempotentes, un escritor/proceso y una mutación
  global; descarga cancelable, progreso y reconciliación. Reinicio limpia solo
  parciales propios, no reanuda bytes sin validarlos. Publicación atómica sin
  sobrescribir. Montaje + identidad del almacén + reserva de espacio obligatorios.
* Activación pasa por el gestor, con una credencial adicional que web no posee,
  conservando disponibilidad confirmada y rollback del supervisor. No se cancela
  inferencia de otra cuenta para activar. Fallos de control impiden eliminar.
* Eliminación confirma nombre/bytes, protege activo/configurado/en carga y
  rollback pendiente, respeta artefactos compartidos y procedencia histórica.
  Cancelar una operación requiere su propietario incluso entre administradores.

Compromiso CPU/HDD: streaming de descarga con buffers pequeños, comprobación
completa de hash y un límite de metadatos GGUF, no carga del modelo en el gestor.
Estimación RAM se etiqueta como tal, sin convertirla en medición del i7.
Se añade Qwen2.5 0.5B Instruct Q4_K_M, Apache-2.0, revisión
`9217f5db79a29953eb74d5343926648285ec7e67`, 491400032 bytes, SHA-256
`74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db`.
Estos metadatos se comprobaron en la API primaria de Hugging Face. La descarga,
instalación, activación, generación, restauración, eliminación y reinstalación
se ensayaron con artefactos reales en WSL/i9, no en Docker ni en el i7.
Resultados y procedimiento físico en [la guía integrada](model-library.md).
