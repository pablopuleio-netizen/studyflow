# Auditoría integral

Fecha: 30/11/2026. Entorno: emuladores locales. Sin fuentes reales, sin pacientes reales y sin cambios en CEMEDIC.

## Resultado

El circuito Agenda → Coordinación → Screening → Cobertura de Drive → Lista diaria → Carátula → Hoja de trabajo → Alpha → Histórico **pasó** con dos centros ficticios. 1 prueba, 0 fallos.

El coordinador de A no opera el centro B. La consulta no recibe teléfono ni histórico. La cita de Calendar conserva el protocolo después de guardar la logística. La guía ambigua de B no se emite. La auditoría del centro A no contiene teléfono ni nacimiento.

## Integración

Los diez módulos entran por `atender`. No hay un segundo backend. La lista diaria usa la guía resuelta y el cruce de Screening. La carátula usa la misma guía. La hoja de trabajo es otra colección. Alpha y el histórico leen el mismo adaptador, y cada uno guarda lo suyo: la extracción y las mediciones.

## Duplicaciones y desconexiones

- La lista, al armarse, vuelve a resolver la guía y deja otro evento de auditoría. No duplica la cita.
- Alpha y el histórico leen dos veces la misma fuente. No es una copia de más de Calendar ni de Drive.
- Llegada, laboratorio como circuito y pasos de la visita no están conectados. Siguen solo en CEMEDIC.
- FSH, embarazo y las cuatro opciones de ECG se guardan en la hoja y no pasan al histórico.

## Riesgos

- La auditoría rechaza cambios desde las reglas y desde la función, pero el Admin SDK de un operador de plataforma todavía puede borrar documentos. Falta la copia con retención bloqueada.
- `screening.cruzar` lee todas las filas del centro. Alcanza para el piloto. Con miles de filas hay que filtrar por protocolo e identificador.
- Armar la lista escribe vínculos. Una consulta de lectura no debería modificar.
- El estado `en_curso` de la cola de Alpha no se usa, así que dos importaciones simultáneas no se frenan.
- Nada de esto está desplegado. Los proyectos DEV, TEST y PROD no existen.

## Recomendación

No conectar Calendar, Drive ni Alpha reales en el próximo paso. Primero decidir las funciones pendientes y corregir los tres efectos de la lista, el cruce de Screening y la cola. Después, una ventana de DEV vacía.
