# Remediación de dependencias

Fecha: 01/12/2026. No se desplegó y `.firebaserc` no cambió.

## Antes

33 avisos: 1 crítico, 11 altos, 21 moderados.

La crítica era `tar` 6.2.1, dependencia directa de `firebase-tools` 14.27.0. Otra copia, `tar` 7.5.24, ya venía por `superstatic`. El aviso alto de `@grpc/grpc-js` cubre las versiones anteriores a 1.13.6. El cliente `firebase` 11 dejaba la 1.9.16. `firebase-admin` ya usaba la 1.14.7.

## Después

0 críticas y 0 altas. Quedan 20 moderadas, en la cadena de `firebase-admin` y `firebase-tools` (`glob`, `uuid`, `archiver`, `gaxios` y otras). No tienen corrección compatible sin cambiar de línea mayor. No se usó `npm audit fix --force`.

| Paquete | Antes | Después |
|---|---|---|
| firebase-tools | 14.27.0 | 15.37.0 |
| firebase | 11.10.0 | 13.4.0 |
| @firebase/rules-unit-testing | 4.0.1 | 6.0.0 |
| firebase-admin | 13.4.0 | 13.10.0 |
| firebase-functions | 6.4.0 | 6.4.0 |
| tar | 6.2.1 y 7.5.24 | 7.5.24 |
| @grpc/grpc-js | 1.9.16 y 1.14.7 | 1.14.7 |

`firebase-functions` 6 sigue aceptando `firebase-admin` 13. Las reglas de prueba pasaron a la versión 6, que pide el cliente Firebase 13. El override de `@grpc/grpc-js` unifica la 1.14.7, que ya estaba en el árbol y queda fuera del rango vulnerable.

## Pruebas

La sintaxis de `functions/http.js` y `functions/api.js` cierra. La matriz volvió a pasar: 20 archivos, 38 pruebas, 0 fallos, incluida la API HTTP.

## Incompatibilidad

Firebase CLI 15 no arranca los emuladores con Java 17. Para correr las pruebas se instaló JDK 21 en el perfil del usuario (`jdk-21.0.13.1+2`). El JDK 17 sigue instalado. Los emuladores de esta máquina tienen que usar el 21.
