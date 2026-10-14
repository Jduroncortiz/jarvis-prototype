# Correccion de continuidad (#37 -> #38)

Base integrada ab416a209f6365b3a3756069e73d877703ba965d. La correccion de nucleo
se propaga por cherry-pick, conservando ambas ramas y los PR en borrador.
Voz se entrega en otra rama dependiente. No merge ni cierres.

## Implementado

Tarea privada persistente, separada de herramientas/resultados: necesidad,
hipotesis revisable, entidades, restricciones, argumentos y aclaracion pendiente.
Caduca en 30 minutos o cuatro turnos sin renovar. No importa tareas de otras
conversaciones ni busca indefinidamente un resultado meteorologico anterior.
JSON portable para continuidad/correccion/cambio de tema/referencia ambigua;
inferencias, herramientas y respuesta comparten presupuesto/cancelacion.
La clasificacion general puede cambiar a prevision; fallo meteorologico entra
en revision sin sustituir prevision por una pagina. Cuota/cancelacion/prohibicion
terminales. El proveedor ficticio aclara, no simula comprension semantica real.

Dos tablas aditivas versionadas/transaccionales: conversation_tasks (v1) y
turn_submissions (clave unica conversacion/envio). La propiedad se comprueba
antes de consultar cualquiera, tambien para administradores. No cambia auth v1
ni las opciones originales. Historial, resumenes, fuentes y modelos conservados.

Clave UUID por envio: ambos mensajes y clave se guardan atomicamente. Repetir
clave/cuerpo devuelve el turno existente sin volver a inferir/consultar; otra
clave permite repetir texto. Otra cuenta no puede reutilizarla en conversacion
ajena. La interfaz limita doble clic y conserva solo UUID pendiente en
sessionStorage; ninguna credencial/historial. Si se pierde el ACK se recupera
por historial o la misma clave; cambiar contenido con clave pendiente devuelve
error controlado. Un replay durante operacion activa devuelve snapshot; polling
recupera avances, no crea una segunda operacion. API antigua conserva auth.

Aclaraciones con opciones cuando existen; fuentes compactas sin duplicar URL,
codigos y tiempos en diagnostico del turno. Prevision breve sin coordenadas ni
timestamp tecnico en texto; siguen disponibles en datos/fuentes/diagnostico.
No se ha inspeccionado la captura: estos controles no prueban su causa original.

## Comprobaciones locales

- Nucleo final validado aisladamente: 203 tests OK (83,873 s), mas19 regresiones
  focalizadas OK. Integracion final sin voz:218 tests OK (90,794 s), instantanea
  independiente del codigo b375073; HTTP real local y datos ficticios. Incluye
  reclasificacion tras paginas irrelevantes y controles terminales de cuota/red.
- Edge/Playwright: adaptive.cjs OK 1280x900 y390x844, recarga, traza, sin overflow
  ni errores JS. Capturas locales .validation/adaptive-{1280,390}.png.
- Compose fake/tools/search y CPU/app/tools/search/LAN/HTTPS: config --quiet OK.
- git diff --check OK. No Docker daemon local: NO build/arranque/healthy del
  contenedor nuevo. No consultas externas de herramientas en estas pruebas.
- Continuidad y planes semanticos simulados no aceptan ambos GGUF reales.

Ampliacion de navegador: chat_navigation.cjs e idempotency.cjs OK en escritorio
1280x900 y movil390x844. Conserva posicion/identidad/parcial al cancelar y
recargar; doble submit y respuesta perdida no crean otro turno, replay conserva
UUID y repetir texto con UUID nuevo crea turno valido. Etiqueta de fallo corregida:
configuracion resolution.enabled=false no se confunde con traza de ciclo ejecutado.
Prueba API adicional: desconexion antes de ACK recupera par cancelado, sin generar.

## Actualizar y restaurar en el i7

Ejecutar literalmente el bloque de [actualizacion](adaptive-delivery.md#actualizacion-ubuntu-operador-no-ejecutada-por-el-agente),
que descubre proyecto, directorio y lista real de overlays del contenedor.
Usar la misma rama codex/adaptive-tool-integration y verificar nuevo SHA del PR
antes de build. Detiene servicios, respalda estado completo, .env y overlays;
no volver a bootstrap, no down -v, no tocar secretos ni GGUF. Las tablas nuevas
se crean al arrancar web sobre auth existente.

Restauracion: el bloque de [restauracion](adaptive-delivery.md) conserva primero
el estado posterior, detiene escritores y repone backup consistente + previous-sha.
No arrancar codigo viejo sobre copia parcial o SQLite copiado en caliente.

## Aceptacion fisica pendiente

Activar resolucion en Modelo global (admin), inicialmente3/3/3. Navegacion
automatica o requested+casilla; disabled prohibe red tambien en revisiones.
Con cada perfil, repetir en una misma conversacion privada:

1. Que tiempo hara manana en Bruselas?
2. Y en Lovaina?
3. Que tiempo hara en Lovaina?
4. Lovaina, Belgica. (tambien seleccionar opcion si se ofrece)
5. Me refiero al tiempo.
6. Que tiempo hara manana en Lovaina, Belgica?
7. Y pasado manana?
8. Cambiar a una pregunta general; despues una referencia ambigua.
9. Prevision para fecha ISO explicita; recargar y repetir seguimiento.
10. Cual es el clima de hoy en Lovaina? con casilla marcada.

La misma secuencia tras reiniciar web, con dos usuarios; comprobar historias y
preferencias distintas, admin sin acceso ajeno. Doble clic, reintento de misma
clave, perdida de respuesta y reconexion: un solo par de mensajes, incluso si
cancelado/parcial. Otro UUID con mismo texto debe crear turno nuevo.
Registrar fecha/lugar reales, aclaraciones, fallos/CAPTCHA sin evasion, cambios
de estrategia, pasos/consultas/inferencias/tokens reales/cortes, latencia tools y
total por separado. Usar corpus/rubrica de adaptive-cases.json sin sustituir
evaluacion humana; comparar #38 anterior. docker stats --no-stream es muestra
puntual, no pico ni benchmark de fake-test. No declarar correctas todas las
respuestas ni aceptacion fisica/naturalidad/rendimiento sin estas comprobaciones.
