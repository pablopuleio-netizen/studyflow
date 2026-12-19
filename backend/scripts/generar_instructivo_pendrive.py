"""Genera el PDF de instructivo para el pendrive del laburo."""

from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, Preformatted, SimpleDocTemplate, Spacer


def main(out: Path) -> None:
    doc = SimpleDocTemplate(
        str(out),
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title="Instructivo StudyFlow laburo",
        author="CEMEDIC",
    )

    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="TitleES", parent=styles["Title"], fontSize=16, spaceAfter=6, leading=20))
    styles.add(ParagraphStyle(name="SubES", parent=styles["Normal"], fontSize=10, textColor="#333333", spaceAfter=10, leading=14))
    styles.add(ParagraphStyle(name="HES", parent=styles["Heading2"], fontSize=12, spaceBefore=10, spaceAfter=6, leading=15))
    styles.add(ParagraphStyle(name="BodyES", parent=styles["Normal"], fontSize=10, leading=14, spaceAfter=6))
    styles.add(ParagraphStyle(name="WarnES", parent=styles["Normal"], fontSize=10, leading=14, spaceAfter=8, textColor="#7a3b00"))
    styles.add(ParagraphStyle(
        name="CodeES",
        parent=styles["Code"],
        fontSize=9,
        leading=12,
        spaceBefore=2,
        spaceAfter=8,
        backColor="#f4f4f4",
        leftIndent=4,
        rightIndent=4,
    ))
    styles.add(ParagraphStyle(name="SmallES", parent=styles["Normal"], fontSize=9, leading=12, textColor="#444444"))

    def body(text: str, style: str = "BodyES"):
        return Paragraph(text.replace("\n", "<br/>"), styles[style])

    def code(text: str):
        return Preformatted(text, styles["CodeES"])

    story = [
        body("CEMEDIC StudyFlow", "TitleES"),
        body(
            "Instructivo para instalar y levantar en la PC del laburo<br/>"
            "Pendrive · Docker · pasos para copiar y pegar",
            "SubES",
        ),
        body("Qué hay en la carpeta Descargar (pendrive)", "HES"),
        body(
            "1) <b>Docker Desktop Installer.exe</b> — instalador de Docker<br/>"
            "2) <b>studyflow</b> — proyecto actual (incluye backend/secrets para Google)<br/>"
            "3) <b>Este PDF</b> — instructivo actualizado"
        ),
        body(
            "En la PC del laburo lo principal a instalar es Docker Desktop. "
            "No hace falta instalar Python ni Node por separado si usás Docker."
        ),
        body(
            "<b>Importante:</b> no subas la carpeta <b>backend/secrets</b> a internet. "
            "En el pendrive sí va, porque es uso interno del centro.",
            "WarnES",
        ),
        body("PASO 1 — Copiar desde el pendrive", "HES"),
        body(
            "Insertá el pendrive. Copiá la carpeta <b>studyflow</b> al Escritorio (o Documentos). "
            "También podés copiar el instalador de Docker al Escritorio."
        ),
        body("PASO 2 — Instalar Docker Desktop", "HES"),
        body(
            "1. Doble clic en <b>Docker Desktop Installer.exe</b><br/>"
            "2. Seguí Next / Install<br/>"
            "3. Si pide reiniciar Windows, reiniciá<br/>"
            "4. Abrí Docker Desktop y esperá a que quede en marcha (ícono de ballena sin error)<br/>"
            "Si pide WSL2 / virtualización, aceptá y reiniciá de nuevo."
        ),
        body("PASO 3 — Abrir PowerShell en la carpeta del proyecto", "HES"),
        body("Abrí Windows PowerShell y pegá (ajustá si no está en el Escritorio):"),
        code("cd $env:USERPROFILE\\Desktop\\studyflow"),
        body("Si tu Escritorio se llama Escritorio:"),
        code("cd $env:USERPROFILE\\Escritorio\\studyflow"),
        body("Comprobá con:"),
        code("dir"),
        body("Tenés que ver carpetas como <b>backend</b>, <b>frontend</b> y el archivo <b>docker-compose.yml</b>."),
        body("PASO 4 — Verificar secrets", "HES"),
        code("dir backend\\secrets"),
        body(
            "Tiene que aparecer al menos: <b>google_credentials.json</b>, <b>google_token.json</b> "
            "y normalmente <b>google_drive_token.json</b>. Si faltan, volvé a copiar studyflow desde el pendrive."
        ),
        body("PASO 5 — Levantar StudyFlow con Docker", "HES"),
        body("La primera vez demora varios minutos. Pegá:"),
        code("docker compose up --build -d"),
        body("Cuando termine sin error en rojo, aplicá las bases de datos (clínica y Alpha):"),
        code(
            "docker compose exec backend alembic upgrade head\n"
            "docker compose exec backend alembic -c alembic_alpha.ini upgrade head"
        ),
        body("Verificá contenedores:"),
        code("docker compose ps"),
        body("Deberías ver <b>clinical-db</b>, <b>backend</b> y <b>frontend</b> en estado Up / running."),
        body("PASO 6 — Abrir la aplicación", "HES"),
        body("En Chrome:"),
        code("http://localhost:5173"),
        body("API / documentación (opcional):"),
        code("http://localhost:8000/docs"),
        body(
            "Esta versión usa login por <b>sesión</b> (registro + aprobación de administrador). "
            "No alcanza con solo abrir el navegador sin usuario aprobado."
        ),
        body("PASO 7 — Primer uso", "HES"),
        body(
            "1. Registrate con tu usuario/rol<br/>"
            "2. Un administrador aprueba la cuenta en Usuarios<br/>"
            "3. En Agenda / Coordinación usá Sincronizar cuando haga falta<br/>"
            "4. Lista de trabajo del día, carátulas, Paciente 360° y auditoría están en el menú según tu rol<br/>"
            "Recepción marca llegada. FCI y horarios definitivos se ven/editan en Coordinación (Editar visita) y Agenda."
        ),
        body("Comandos útiles (día a día)", "HES"),
        code(
            "cd $env:USERPROFILE\\Escritorio\\studyflow\n"
            "docker compose up -d\n"
            "docker compose stop\n"
            "docker compose logs backend --tail 50\n"
            "docker compose up --build -d"
        ),
        body("Si algo no arranca", "HES"),
        body(
            "• Docker Desktop tiene que estar abierto y ready<br/>"
            "• Si 5173 o 8000 están ocupados, cerrá la otra app o reiniciá Docker<br/>"
            "• Si falla Calendar/Drive: revisá <b>backend\\secrets</b><br/>"
            "• Si la base falla: repetí los dos comandos alembic del PASO 5<br/>"
            "• Si cambió el código en el pendrive: volvé a copiar studyflow y hacé rebuild"
        ),
        body("Checklist rápido", "HES"),
        body(
            "□ Pendrive con Docker installer + carpeta studyflow + este PDF<br/>"
            "□ Docker Desktop instalado y abierto<br/>"
            "□ studyflow copiado al Escritorio<br/>"
            "□ backend\\secrets presente<br/>"
            "□ docker compose up --build -d<br/>"
            "□ alembic upgrade head + alembic_alpha upgrade head<br/>"
            "□ Abrir http://localhost:5173<br/>"
            "□ Registrar / aprobar usuarios"
        ),
        Spacer(1, 8),
        body(
            "CEMEDIC StudyFlow · uso interno · no compartir secrets fuera del centro · instructivo actualizado dic-2026",
            "SmallES",
        ),
    ]

    doc.build(story)
    print(f"WROTE {out} size={out.stat().st_size}")


if __name__ == "__main__":
    main(Path(r"E:\Descargar\INSTRUCTIVO_StudyFlow_laburo.pdf"))
