# Extracción administrativa de Alpha (base paralela)

StudyFlow guarda capturas de **estructura de protocolo** en PostgreSQL `studyflow_alpha`, no en `studyflow_clinical`.

## Qué entra

- Protocolo, hojas (`visitsTemplates`), formularios con definición de campos y catálogos de selectores.
- Origen típico: extensión Chrome, botón **Exportar estructura del protocolo**, con la ficha `/admin/protocols/{id}` abierta.

## Qué no entra

- `visitTracking`, pacientes, respuestas, evoluciones ni credenciales.
- No se importa automáticamente al módulo clínico (`POST /api/clinical/import/alpha/estructura` sigue siendo un paso aparte).

## API

- `POST /api/alpha-raw/estructura` — guarda el paquete `{ "documentos": [...] }`.
- `GET /api/alpha-raw/corridas?protocolo=` — lista capturas.
- `GET /api/alpha-raw/corridas/{id}` — metadata y tipos de documento.
- `GET /api/alpha-raw/corridas/{id}/paquete` — JSON completo.
- `GET /api/alpha-raw/mapa-claves?protocolo=` — mapa de PA/FC/hora, peso/talla/cintura, inicio FCI y EA por protocolo (última corrida).
- `GET /api/alpha-raw/mapa-claves/corridas/{id}` — mapa de una corrida.

Al importar capturas al histórico clínico, StudyFlow resuelve ese mapa por protocolo y prioriza `campo_id`; si falta cobertura, completa con la heurística por etiqueta.

La extensión vuelve a leer toda la estructura en Alpha (no hay delta). Al guardar, si el contenido es idéntico a la última corrida del mismo protocolo, se **reutiliza** esa corrida (`reutilizada: true`) y no se duplica en `studyflow_alpha`. Si cambió algún formulario o hoja, se crea una corrida nueva; el mapa usa siempre la más reciente.

Solo roles **administrador** o **coordinador**. La identidad se resuelve como el resto del piloto; el servidor no llama a Alpha.

## Migraciones

```bash
alembic -c alembic_alpha.ini upgrade head
```

Variables: `ALPHA_DATABASE_URL`, `ALPHA_MIGRATION_URL` (ver `.env.example`).
