# Coordinacion adaptativa: diseno previo a implementacion

Base #36 `aff5795f781af8198992c140f996dd8293560046`.
Dos PR encadenados en borrador: nucleo/contratos; integracion/UI/aceptacion.
Sin merge, cierres ni M0 terminado. Diseno registrado antes del codigo.

## Eleccion

Reutilizar ModelProvider.generate, no tool calling nativo ni otro modelo cargado.
Un adaptador portable solicita JSON pequeno: intencion, herramienta y argumentos;
para evaluar pide veredicto, motivo enumerado y citas literales con id de fuente.
El coordinador valida todo, incluidas capacidades, autorizacion de navegacion,
destinos publicos ya solicitados/encontrados y compatibilidad de herramienta con
intencion. Paginas y propuestas no conceden permisos. No hay comandos, secretos,
destinos internos editables ni un agente por pregunta.

Reloj y meteorologia clara siguen caminos deterministas de coste cero inferencias.
Las reglas existentes sirven como atajo, no como unico planificador. En modo
automatico una solicitud no reconocida puede obtener plan del proveedor; bajo
peticion requiere la casilla. Desactivado nunca habilita red por propuesta.
Un plan conversation devuelve al chat ordinario, sin fingir consulta.

## Ciclo y presupuesto CPU

Un ciclo secuencial en el slot existente, con un deadline absoluto compartido.
Defaults: 3 pasos de herramientas, 3 consultas y 3 inferencias (incluida respuesta
ordinaria cuando corresponda); maximos administrativos 6/6/6. Cada busqueda lee
como maximo dos paginas como en #36. No paralelizar inferencias en el i7.
Salida JSON <=384 tokens; entrada acotada y conteo real del adaptador. Contexto
minimo privado, no todo el historial. Presupuesto temporal total conserva <=120 s.
No crear procesos de planificacion nuevos; cancelacion usa los mecanismos del
proveedor/tools existentes. Cada intento cuenta aunque falle; acciones equivalentes
normalizadas y contenido duplicado no se vuelven a ejecutar. Ciclo/presupuesto
terminan con motivo explicito y conservan resultados parciales.

Evaluacion determinista: contrato, fechas locales/unidades/ubicacion de API,
contenido vs snippets, edad/caducidad, citas que existen en texto leido. El filtro
lexico no acredita verdad. Evaluacion semantica solo para paginas o una revision
util; su juicio es opinion del modelo, no prueba. Conflicto detectado queda visible
aunque otra fuente coincida. Informacion sin fecha se marca no verificada para
actualidad. Meteorologia no puede sustituirse por Wikipedia. CAPTCHA no se evita;
puede elegirse Bing o DuckDuckGo autorizado, nunca una instancia arbitraria.

Respuesta web acotada: extractos atribuidos y citas comprobadas por substring;
inferencias etiquetadas aparte y aspectos no verificados explicitos. No afirmamos
que un extracto verdadero, HTTP 200 o un score garantice calidad. Modelo malformado,
truncado o sin citas validas => revision acotada o explicacion, no ejecucion libre.

## Persistencia e interfaz

Traza estructurada privada en evidencia del turno existente: planes validados,
acciones, resumen de resultados, motivo de revision/finalizacion, tiempos y usage
real por inferencia. No cadena interna de pensamiento, texto bruto de propuestas
rechazadas ni contenido en logs. Los mismos permisos de conversacion protegen
trazas, streaming y cancelacion. UI: progreso breve y detalle en diagnostico.
Configuracion de limites global solo administrador, aditiva y repetible. Activacion
optativa inicial permite comparar #36 y restaurar sin cambiar GGUF ni overlays.

## Compromisos y aceptacion

JSON sin gramatica nativa favorece portabilidad pero modelos pequenos pueden
fallar; mediremos tasa de planes validos y tokens/truncamientos, sin prometer NLU
universal. Sintesis con citas literales sacrifica fluidez para limitar afirmaciones
sin soporte. 3 inferencias extra pueden ser lentas en i7: opt-in, sin promesa de
rendimiento. Cache existente por propietario/TTL conservada; no cachear juicios
de modelo ni errores entre usuarios. No nuevas dependencias de inferencia/red.

Tests controlados: revision pertinente, alternativa autorizada, contradicciones,
ambiguedad, inyeccion, insuficiencia, cancelacion, cuotas/ciclos, aislamiento y ambos
perfiles LocalProvider. Simulaciones no son prueba de ambos GGUF reales.
Antes de aceptar: Lovaina/manana y seguimiento, actualidad, general y URL con ambos
modelos, comparar #36 con corpus/rubrica fijados, pasos/consultas/inferencias,
latencia y RAM. Docker/i7/recursos/calidad quedan pendientes hasta ejecutar alli.

## Validacion del nucleo (agente, 2026-10-14)

Windows Python 3.13: 195 tests OK, 73.767 s. Incluye 11 casos nuevos del
ciclo/contrato y selector de motores sobre HTTP controlado. Los dos perfiles
LocalProvider se probaron con respuestas JSON y usage de un runtime simulado,
sin tool calling nativo. No se ejecutaron ambos GGUF ni motores externos.
Compose fake+tools/search y CPU+app/tools/search/LAN/HTTPS config --quiet OK;
git diff --check OK. El nucleo se integra/activa en el segundo PR.
