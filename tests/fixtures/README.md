# Certificado exclusivo de prueba

web-deadline-cert.pem y web-deadline-key.pem son fixtures PUBLICOS y locales
para example.test. La clave no es un secreto ni sirve para produccion. No se
instalan en imagenes, servidor i7, trust store global ni configuracion de Jarvis.
Solo la regresion HTTPS inyecta un contexto que confia en este certificado;
otra regresion comprueba el rechazo con el contexto TLS de produccion.
Generados con OpenSSL, RSA2048 y SAN example.test; los tests no necesitan OpenSSL.
