# CEMEDIC StudyFlow

MVP local para consolidar agendas de investigación clínica desde varios Google Calendars, normalizar visitas y generar carátulas A4 adaptadas al protocolo y visita real.

## Principios

- Calendar aporta fecha y datos operativos, no define procedimientos protocolares.
- La hora del evento de Calendar se ignora para agenda y ordenamiento.
- Los procedimientos provienen de matrices validadas y versionadas.
- Toda discrepancia queda visible y requiere revisión humana.
- No se imprimen teléfonos, credenciales ni datos personales innecesarios.

## Ejecutar en Cursor

Requiere Docker Desktop.

```bash
docker compose up --build
```

- Aplicación: http://localhost:5173
- API: http://localhost:8000/docs

También puede ejecutarse sin Docker:

```bash
cd backend
python -m venv .venv
.venv/Scripts/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

En otra terminal:

```bash
cd frontend
npm install
npm run dev
```

## Estado del MVP

- Agenda diaria sin usar horarios de Calendar.
- Agrupación y filtros por médico/protocolo.
- Alertas operativas y protocolares.
- Carátula A4 dinámica.
- Datos ficticios para desarrollo seguro.
- Adaptador de Google Calendar preparado como próxima etapa.

## Módulo clínico

La agenda y Google Calendar siguen igual. El esquema clínico vive en PostgreSQL (`studyflow_clinical`) y se versiona con Alembic (`backend/alembic`). La extracción administrativa de Alpha usa una base paralela `studyflow_alpha` (`backend/alembic_alpha`, `POST /api/alpha-raw/estructura`) y no escribe en el esquema clínico. Cada protocolo pertenece a un centro. Las decisiones del modelo multi-centro están en `docs/arquitectura-multicentro.md`. La identificación local y lo que se reemplaza al autenticar están en `docs/autenticacion.md`. Cómo importar una exportación de Alpha al clínico está en `docs/importacion-alpha.md`. No hay conector automático con Alpha.

`GET /api/clinical/status` informa si PostgreSQL responde. Si el servicio no está levantado, `connected` queda en false.

Con Docker en marcha:

```bash
docker compose up --build
docker compose exec backend alembic upgrade head
```

## Google Calendar (escritura por SC)

Los Study Coordinators de CEMEDIC conectan su cuenta Google desde Coordinación. Guía de OAuth y redirect URI: `docs/calendar-escritura-oauth.md`. Drive y Screening siguen en solo lectura.

## Próximos pasos

1. Registro controlado protocolo -> Calendar -> Screening -> matriz vigente.
2. Importación de matrices validadas.
3. Cruce con Screening y cálculo de ventanas.
4. Generación semanal DOCX/PDF.

