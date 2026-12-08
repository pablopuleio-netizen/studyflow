# Cuenta Google y escritura Calendar

StudyFlow mantiene **login local** y **aprobación manual** del administrador. Cada usuario aprobado vincula su cuenta Google desde **Mi cuenta**.

## Flujo general (todos los roles)

1. El administrador confirma el **correo institucional** (Usuarios → usuarios aprobados).
2. La persona ingresa con cuenta+clave StudyFlow.
3. Si falta el vínculo Google, la app abre **Mi cuenta**.
4. «Conectar cuenta Google» abre la pantalla de Google (el método de autenticación lo define esa cuenta).
5. El backend verifica que el correo Google coincida con el institucional confirmado y guarda el token **por usuario** en el servidor (`secrets/google_user_tokens/{usuario_id}.json`).
6. Si elige otra cuenta: mensaje claro y la conexión previa queda intacta.

Redirect URI de cuenta:

`http://localhost:8000/api/cuenta/google/callback`

En local, preferí abrir StudyFlow como `http://localhost:5173` (no `127.0.0.1`) para que la cookie y el callback compartan host. Si igual falta la cookie en el callback, el `state` OAuth one-time alcanza para completar el vínculo.

Permisos de **lectura** según rol (identidad + funciones habilitadas). Drive y Screening se piden en solo lectura. La **importación central de Agenda** del centro sigue siendo una integración separada (token del centro), no el token personal.

## Agendar / Reprogramar (solo SC)

1. El SC primero conecta su cuenta en Mi cuenta.
2. Luego «Habilitar Agendar y Reprogramar» pide `calendar.events`.
3. Redirect de escritura:

   `http://localhost:8000/api/clinical/calendar/callback`

4. Cada agendar/reprogramar usa el token del SC en sesión. Si el calendario solo le da lectura, recibe un aviso claro.
5. Médico y otros roles conectan Google pero registran atención u otras acciones en StudyFlow con su rol habitual (sin escritura Calendar).

## Configuración OAuth a cargar

1. `backend/secrets/google_credentials.json`
2. En Google Cloud Console, URIs de redirección:
   - `http://localhost:8000/api/cuenta/google/callback`
   - `http://localhost:8000/api/clinical/calendar/callback`
3. `STUDYFLOW_IDENTIDAD=sesion` y `VITE_IDENTIDAD=sesion`
4. Calendario de prueba: SC editor con permiso de edición; SC lector solo ver.

## Prueba esperada

| Rol | Conectar Google | Agendar |
| --- | --- | --- |
| Médico | Sí (Mi cuenta) | No (atención en SF) |
| SC lector | Sí | Aviso de solo lectura / sin edición |
| SC editor | Sí + habilitar escritura | Sí; reprogramar conserva `event_id` y `cita_id` |
