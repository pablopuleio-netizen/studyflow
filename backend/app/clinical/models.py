from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    event,
    inspect,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Centro(Base):
    __tablename__ = "centro"

    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(64), unique=True)
    nombre: Mapped[str] = mapped_column(String(200))
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    creado_por: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"), nullable=True)


class Protocolo(Base):
    """Estudio de un centro. El mismo código puede existir en otro centro sin compartirse."""

    __tablename__ = "protocolo"
    __table_args__ = (UniqueConstraint("centro_id", "codigo"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    codigo: Mapped[str] = mapped_column(String(64))
    titulo: Mapped[str] = mapped_column(String(300))
    titulo_completo: Mapped[str | None] = mapped_column(Text, nullable=True)
    fase: Mapped[str | None] = mapped_column(String(32), nullable=True)
    estado: Mapped[str] = mapped_column(String(32), default="borrador")
    referencia_origen: Mapped[str | None] = mapped_column(String(64), nullable=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    creado_por: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"), nullable=True)
    centros: Mapped[list["ProtocoloCentro"]] = relationship(back_populates="protocolo")
    matrices: Mapped[list["MatrizVisita"]] = relationship(back_populates="protocolo")
    centro: Mapped[Centro] = relationship()


class ProtocoloCentro(Base):
    __tablename__ = "protocolo_centro"
    __table_args__ = (UniqueConstraint("protocolo_id", "centro_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    protocolo_id: Mapped[int] = mapped_column(ForeignKey("protocolo.id"))
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    numero_de_centro: Mapped[str] = mapped_column(String(64))
    estado: Mapped[str] = mapped_column(String(32), default="activo")
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    creado_por: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"), nullable=True)
    protocolo: Mapped[Protocolo] = relationship(back_populates="centros")


class ConexionOrigen(Base):
    """Configuración del conector externo de un centro. No guarda secretos ni llama al origen."""

    __tablename__ = "conexion_origen"
    __table_args__ = (UniqueConstraint("centro_id", "sistema"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    sistema: Mapped[str] = mapped_column(String(32))
    url_base: Mapped[str] = mapped_column(String(300))
    secreto_ref: Mapped[str] = mapped_column(String(120))
    activa: Mapped[bool] = mapped_column(Boolean, default=False)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ReferenciaExterna(Base):
    __tablename__ = "referencia_externa"
    __table_args__ = (UniqueConstraint("centro_id", "protocolo_id", "sistema", "tipo", "id_externo", "alcance"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    protocolo_id: Mapped[int | None] = mapped_column(ForeignKey("protocolo.id"), nullable=True)
    sistema: Mapped[str] = mapped_column(String(32))
    tipo: Mapped[str] = mapped_column(String(64))
    id_externo: Mapped[str] = mapped_column(Text)
    alcance: Mapped[str] = mapped_column(String(64), default="")
    entidad: Mapped[str] = mapped_column(String(64))
    entidad_id: Mapped[int] = mapped_column(Integer)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class EvolucionOrigen(Base):
    """Autoría de una evolución que sigue en Alpha. No guarda el texto."""

    __tablename__ = "evolucion_origen"
    __table_args__ = (UniqueConstraint("centro_id", "sistema", "id_externo"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    protocolo_id: Mapped[int] = mapped_column(ForeignKey("protocolo.id"))
    participante_id: Mapped[int] = mapped_column(ForeignKey("participante.id"))
    sistema: Mapped[str] = mapped_column(String(32))
    id_externo: Mapped[str] = mapped_column(String(64))
    visita_externa: Mapped[str] = mapped_column(String(64))
    cruce: Mapped[str] = mapped_column(String(64), default="")
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    autor_origen: Mapped[str] = mapped_column(String(64))
    modificado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    modificado_por_origen: Mapped[str | None] = mapped_column(String(64), nullable=True)


class CorrespondenciaUsuario(Base):
    """Vínculo manual entre un usuario de Alpha y un médico de StudyFlow."""

    __tablename__ = "correspondencia_usuario"
    __table_args__ = (UniqueConstraint("centro_id", "sistema", "id_externo"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    sistema: Mapped[str] = mapped_column(String(32))
    id_externo: Mapped[str] = mapped_column(String(64))
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"), nullable=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    actualizado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class LecturaOperativa(Base):
    """Una pasada de metadatos. No guarda respuestas ni archivos."""

    __tablename__ = "lectura_operativa"

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    protocolo_id: Mapped[int] = mapped_column(ForeignKey("protocolo.id"))
    leido_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"), nullable=True)
    visitas: Mapped[int] = mapped_column(Integer)


class LaboratorioOrigen(Base):
    __tablename__ = "laboratorio_origen"
    __table_args__ = (UniqueConstraint("centro_id", "protocolo_id", "path", "visita_externa"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    protocolo_id: Mapped[int] = mapped_column(ForeignKey("protocolo.id"))
    visita_externa: Mapped[str] = mapped_column(String(64))
    path: Mapped[str] = mapped_column(Text)
    uploaded_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    validado: Mapped[bool] = mapped_column(Boolean)
    validado_por: Mapped[str | None] = mapped_column(String(64), nullable=True)


class CampoOperativo(Base):
    """Obligatorio vacío u horario. La hora es el único valor que se conserva."""

    __tablename__ = "campo_operativo"
    __table_args__ = (UniqueConstraint("centro_id", "protocolo_id", "visita_externa", "formulario", "clave", "clase"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    protocolo_id: Mapped[int] = mapped_column(ForeignKey("protocolo.id"))
    visita_externa: Mapped[str] = mapped_column(String(64))
    formulario: Mapped[str] = mapped_column(String(64))
    clave: Mapped[str] = mapped_column(String(64))
    clase: Mapped[str] = mapped_column(String(16))
    obligatorio: Mapped[bool] = mapped_column(Boolean, default=False)
    vacio: Mapped[bool] = mapped_column(Boolean, default=False)
    hora: Mapped[str | None] = mapped_column(String(16), nullable=True)
    visibilidad: Mapped[str | None] = mapped_column(String(16), nullable=True)
    dia: Mapped[date | None] = mapped_column(Date, nullable=True)


class VisitaOperativa(Base):
    __tablename__ = "visita_operativa"
    __table_args__ = (UniqueConstraint("centro_id", "protocolo_id", "visita_externa"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    protocolo_id: Mapped[int] = mapped_column(ForeignKey("protocolo.id"))
    participante_id: Mapped[int] = mapped_column(ForeignKey("participante.id"))
    visita_externa: Mapped[str] = mapped_column(String(64))
    cruce: Mapped[str] = mapped_column(String(64))
    fecha: Mapped[date | None] = mapped_column(Date, nullable=True)
    significado_fecha: Mapped[str] = mapped_column(String(32), default="no_confirmado")


class HallazgoOperativo(Base):
    """Hallazgo de metadatos. Corregido solo se cierra cuando una lectura ya no lo detecta."""

    __tablename__ = "hallazgo_operativo"
    __table_args__ = (UniqueConstraint("centro_id", "protocolo_id", "visita_externa", "control", "referencia"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    protocolo_id: Mapped[int] = mapped_column(ForeignKey("protocolo.id"))
    visita_externa: Mapped[str] = mapped_column(String(64))
    control: Mapped[str] = mapped_column(String(64))
    referencia: Mapped[str] = mapped_column(String(64), default="")
    certeza: Mapped[str] = mapped_column(String(32))
    evidencia: Mapped[dict] = mapped_column(JSON)
    estado: Mapped[str] = mapped_column(String(16), default="pendiente")
    revisado_por: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"), nullable=True)
    revisado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    observacion: Mapped[str] = mapped_column(String(300), default="")


class EvaluacionFicticia(Base):
    """Juicio del médico sobre un caso ficticio. No guarda la nota."""

    __tablename__ = "evaluacion_ficticia"
    __table_args__ = (UniqueConstraint("centro_id", "usuario_id", "caso_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    caso_id: Mapped[str] = mapped_column(String(16))
    juicio: Mapped[str] = mapped_column(String(32))
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Importacion(Base):
    __tablename__ = "importacion"

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    sistema: Mapped[str] = mapped_column(String(32))
    estado: Mapped[str] = mapped_column(String(32))
    iniciada_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finalizada_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resumen: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class Etapa(Base):
    __tablename__ = "etapa"

    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(64), unique=True)
    nombre: Mapped[str] = mapped_column(String(120))


class MatrizVisita(Base):
    """Hoja lógica. codigo_logico es el equivalente del crossVersionId."""

    __tablename__ = "matriz_visita"
    __table_args__ = (UniqueConstraint("protocolo_id", "codigo_logico"), UniqueConstraint("protocolo_id", "orden"))

    id: Mapped[int] = mapped_column(primary_key=True)
    protocolo_id: Mapped[int] = mapped_column(ForeignKey("protocolo.id"))
    codigo_logico: Mapped[int] = mapped_column(Integer)
    orden: Mapped[int] = mapped_column(Integer)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    creado_por: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"), nullable=True)
    protocolo: Mapped[Protocolo] = relationship(back_populates="matrices")
    versiones: Mapped[list["MatrizVersion"]] = relationship(back_populates="matriz")


class MatrizVersion(Base):
    __tablename__ = "matriz_version"
    __table_args__ = (UniqueConstraint("matriz_visita_id", "numero"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    matriz_visita_id: Mapped[int] = mapped_column(ForeignKey("matriz_visita.id"))
    numero: Mapped[int] = mapped_column(Integer)
    estado: Mapped[str] = mapped_column(String(32))
    titulo: Mapped[str] = mapped_column(String(200))
    etapa_id: Mapped[int] = mapped_column(ForeignKey("etapa.id"))
    orden: Mapped[int] = mapped_column(Integer)
    tipo_de_visita: Mapped[str] = mapped_column(String(32))
    es_basal: Mapped[bool] = mapped_column(Boolean, default=False)
    offset_cantidad: Mapped[int] = mapped_column(Integer)
    offset_unidad: Mapped[str] = mapped_column(String(16))
    offset_desde: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ventana_menos: Mapped[int] = mapped_column(Integer, default=0)
    ventana_mas: Mapped[int] = mapped_column(Integer, default=0)
    notas: Mapped[str] = mapped_column(Text, default="")
    referencia_origen: Mapped[str | None] = mapped_column(String(64), nullable=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    creado_por: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"), nullable=True)
    matriz: Mapped[MatrizVisita] = relationship(back_populates="versiones")


class Formulario(Base):
    """Formulario de una versión de matriz. No es una plantilla reutilizable."""

    __tablename__ = "formulario"
    __table_args__ = (UniqueConstraint("matriz_version_id", "orden"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    matriz_version_id: Mapped[int] = mapped_column(ForeignKey("matriz_version.id"))
    orden: Mapped[int] = mapped_column(Integer)
    titulo: Mapped[str] = mapped_column(String(300))
    tipo: Mapped[str] = mapped_column(String(64), default="")
    referencia_origen: Mapped[str | None] = mapped_column(String(64), nullable=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    matriz_version: Mapped[MatrizVersion] = relationship()
    campos: Mapped[list["Campo"]] = relationship(back_populates="formulario")


class Campo(Base):
    __tablename__ = "campo"
    __table_args__ = (UniqueConstraint("formulario_id", "clave_estable"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    formulario_id: Mapped[int] = mapped_column(ForeignKey("formulario.id"))
    campo_padre_id: Mapped[int | None] = mapped_column(ForeignKey("campo.id"), nullable=True)
    clave_estable: Mapped[str | None] = mapped_column(String(36), nullable=True)
    tipo: Mapped[str] = mapped_column(String(64))
    etiqueta: Mapped[str] = mapped_column(Text, default="")
    nombre: Mapped[str] = mapped_column(String(120), default="")
    orden: Mapped[int] = mapped_column(Integer)
    obligatorio: Mapped[bool] = mapped_column(Boolean, default=False)
    opciones: Mapped[str | None] = mapped_column(Text, nullable=True)
    placeholder: Mapped[str] = mapped_column(Text, default="")
    nota: Mapped[str] = mapped_column(Text, default="")
    sync_to: Mapped[str] = mapped_column(String(120), default="")
    components_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    snomed_expression: Mapped[str | None] = mapped_column(Text, nullable=True)
    catalogo_codigo: Mapped[str | None] = mapped_column(String(64), nullable=True)
    formulario: Mapped[Formulario] = relationship(back_populates="campos")


class CondicionGrupo(Base):
    __tablename__ = "condicion_grupo"

    id: Mapped[int] = mapped_column(primary_key=True)
    campo_origen_id: Mapped[int] = mapped_column(ForeignKey("campo.id"))
    combinador: Mapped[str] = mapped_column(String(8), default="and")
    efecto: Mapped[str] = mapped_column(String(16), default="ocultar")
    operador: Mapped[str] = mapped_column(String(16), default="es_no")


class CondicionDestino(Base):
    __tablename__ = "condicion_destino"

    id: Mapped[int] = mapped_column(primary_key=True)
    grupo_id: Mapped[int] = mapped_column(ForeignKey("condicion_grupo.id"))
    campo_destino_id: Mapped[int] = mapped_column(ForeignKey("campo.id"))


class CatalogoSelector(Base):
    __tablename__ = "catalogo_selector"

    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(64), unique=True)
    nombre: Mapped[str] = mapped_column(String(120))


class CatalogoItem(Base):
    __tablename__ = "catalogo_item"
    __table_args__ = (UniqueConstraint("catalogo_id", "codigo"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    catalogo_id: Mapped[int] = mapped_column(ForeignKey("catalogo_selector.id"))
    codigo: Mapped[str] = mapped_column(String(64))
    titulo: Mapped[str] = mapped_column(String(300))


class PlantillaReutilizable(Base):
    """Catálogo aparte. No se usa como formulario de una hoja."""

    __tablename__ = "plantilla_reutilizable"

    id: Mapped[int] = mapped_column(primary_key=True)
    protocolo_id: Mapped[int] = mapped_column(ForeignKey("protocolo.id"))
    titulo: Mapped[str] = mapped_column(String(300))
    tipo: Mapped[str] = mapped_column(String(64), default="")
    referencia_origen: Mapped[str | None] = mapped_column(String(64), nullable=True)


class Participante(Base):
    __tablename__ = "participante"
    __table_args__ = (UniqueConstraint("protocolo_id", "codigo"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    protocolo_id: Mapped[int] = mapped_column(ForeignKey("protocolo.id"))
    codigo: Mapped[str] = mapped_column(String(64))
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class VisitaEjecucion(Base):
    __tablename__ = "visita_ejecucion"

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    participante_id: Mapped[int] = mapped_column(ForeignKey("participante.id"))
    matriz_version_id: Mapped[int] = mapped_column(ForeignKey("matriz_version.id"))
    estado: Mapped[str] = mapped_column(String(32), default="borrador")
    definicion: Mapped[dict] = mapped_column(JSON)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    creado_por: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"), nullable=True)
    modificado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Respuesta(Base):
    __tablename__ = "respuesta"
    __table_args__ = (UniqueConstraint("visita_id", "clave_estable", "fila"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    visita_id: Mapped[int] = mapped_column(ForeignKey("visita_ejecucion.id"))
    clave_estable: Mapped[str] = mapped_column(String(64))
    fila: Mapped[int] = mapped_column(Integer, default=0)
    valor: Mapped[dict | list | str | int | float | bool | None] = mapped_column(JSON, nullable=True)
    modificado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    modificado_por: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"), nullable=True)


class FilaRepetible(Base):
    __tablename__ = "fila_repetible"
    __table_args__ = (UniqueConstraint("visita_id", "clave_arreglo", "orden"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    visita_id: Mapped[int] = mapped_column(ForeignKey("visita_ejecucion.id"))
    clave_arreglo: Mapped[str] = mapped_column(String(64))
    orden: Mapped[int] = mapped_column(Integer)


class Evolucion(Base):
    __tablename__ = "evolucion"

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    visita_id: Mapped[int] = mapped_column(ForeignKey("visita_ejecucion.id"))
    texto: Mapped[str] = mapped_column(Text)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    creado_por: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"), nullable=True)


class Adjunto(Base):
    __tablename__ = "adjunto"

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    visita_id: Mapped[int] = mapped_column(ForeignKey("visita_ejecucion.id"))
    nombre: Mapped[str] = mapped_column(String(300))
    extension: Mapped[str | None] = mapped_column(String(16), nullable=True)
    mime: Mapped[str | None] = mapped_column(String(80), nullable=True)
    tamano: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ubicacion: Mapped[str | None] = mapped_column(String(300), nullable=True)
    clave_campo: Mapped[str | None] = mapped_column(String(64), nullable=True)
    formulario_orden: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fila: Mapped[int] = mapped_column(Integer, default=0)
    participante_id: Mapped[int | None] = mapped_column(ForeignKey("participante.id"), nullable=True)
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    reemplaza_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    recibido: Mapped[bool] = mapped_column(Boolean, default=False)
    fecha_documento: Mapped[date | None] = mapped_column(Date, nullable=True)
    verificado: Mapped[bool] = mapped_column(Boolean, default=False)
    observaciones: Mapped[str | None] = mapped_column(Text, nullable=True)
    responsable_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"), nullable=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    creado_por: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"), nullable=True)


class VersionInmutable(RuntimeError):
    pass


_CONTENIDO_VERSION = (
    "titulo",
    "etapa_id",
    "orden",
    "tipo_de_visita",
    "es_basal",
    "offset_cantidad",
    "offset_unidad",
    "offset_desde",
    "ventana_menos",
    "ventana_mas",
    "notas",
    "referencia_origen",
    "numero",
    "matriz_visita_id",
)


@event.listens_for(MatrizVersion, "before_update", propagate=True)
def _proteger_version(mapper, connection, target) -> None:
    estado = inspect(target).attrs.estado.history
    anterior = estado.deleted[0] if estado.deleted else target.estado
    if anterior == "historica":
        raise VersionInmutable("una versión histórica no se modifica")
    if anterior != "borrador":
        for nombre in _CONTENIDO_VERSION:
            if inspect(target).attrs[nombre].history.has_changes():
                raise VersionInmutable("el contenido publicado no se sobrescribe")
        if target.estado not in {anterior, "historica"}:
            raise VersionInmutable("una versión vigente solo puede pasar a histórica")


@event.listens_for(MatrizVersion, "before_delete", propagate=True)
def _bloquear_baja_version(mapper, connection, target) -> None:
    if target.estado != "borrador":
        raise VersionInmutable("una versión publicada no se elimina")


def _matriz_publicada(connection, matriz_version_id: int) -> bool:
    from sqlalchemy import select as sa_select

    estado = connection.execute(sa_select(MatrizVersion.estado).where(MatrizVersion.id == matriz_version_id)).scalar_one_or_none()
    return estado not in (None, "borrador")


def _formulario_de(connection, formulario_id: int) -> int | None:
    from sqlalchemy import select as sa_select

    return connection.execute(sa_select(Formulario.matriz_version_id).where(Formulario.id == formulario_id)).scalar_one_or_none()


@event.listens_for(Formulario, "before_insert", propagate=True)
@event.listens_for(Formulario, "before_update", propagate=True)
@event.listens_for(Formulario, "before_delete", propagate=True)
def _proteger_formulario(mapper, connection, target) -> None:
    if _matriz_publicada(connection, target.matriz_version_id):
        raise VersionInmutable("la versión publicada no admite cambios de formularios")


@event.listens_for(Campo, "before_insert", propagate=True)
@event.listens_for(Campo, "before_update", propagate=True)
@event.listens_for(Campo, "before_delete", propagate=True)
def _proteger_campo(mapper, connection, target) -> None:
    matriz_id = _formulario_de(connection, target.formulario_id)
    if matriz_id and _matriz_publicada(connection, matriz_id):
        raise VersionInmutable("la versión publicada no admite cambios de campos")


class SeguimientoLaboratorio(Base):
    """Aviso de un resultado que sigue en Alpha. No guarda el informe."""

    __tablename__ = "seguimiento_laboratorio"
    __table_args__ = (UniqueConstraint("visita_id", "informe_ref"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    participante_id: Mapped[int] = mapped_column(ForeignKey("participante.id"))
    protocolo_id: Mapped[int] = mapped_column(ForeignKey("protocolo.id"))
    visita_id: Mapped[int] = mapped_column(ForeignKey("visita_ejecucion.id"))
    informe_ref: Mapped[str] = mapped_column(String(120))
    recibido_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    medico_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"), nullable=True)
    archivo_validado: Mapped[bool] = mapped_column(Boolean, default=False)
    significancia: Mapped[str | None] = mapped_column(Text, nullable=True)
    revisado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revisado_por: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"), nullable=True)


class AlertaLaboratorio(Base):
    __tablename__ = "alerta_laboratorio"
    __table_args__ = (UniqueConstraint("seguimiento_id", "destinatario_id", "motivo"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    seguimiento_id: Mapped[int] = mapped_column(ForeignKey("seguimiento_laboratorio.id"))
    destinatario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    motivo: Mapped[str] = mapped_column(String(32))
    activa: Mapped[bool] = mapped_column(Boolean, default=True)
    creada_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ConsultaConector(Base):
    """Estado de la última lectura del conector. No guarda tokens ni pacientes."""

    __tablename__ = "consulta_conector"
    __table_args__ = (UniqueConstraint("centro_id", "sistema"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    sistema: Mapped[str] = mapped_column(String(32))
    estado: Mapped[str] = mapped_column(String(32), default="sin_credencial")
    pagina: Mapped[int] = mapped_column(Integer, default=1)
    ultima_consulta: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ultimo_error: Mapped[str | None] = mapped_column(String(300), nullable=True)


class Usuario(Base):
    __tablename__ = "usuario"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre_para_mostrar: Mapped[str] = mapped_column(String(200))
    cuenta: Mapped[str | None] = mapped_column(String(80), unique=True, nullable=True)
    clave_hash: Mapped[str | None] = mapped_column(String(200), nullable=True)
    activo: Mapped[bool] = mapped_column(default=True)
    estado_cuenta: Mapped[str] = mapped_column(String(20), default="aprobado")
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Correo institucional CEMEDIC confirmado por el administrador (para OAuth Calendar).
    correo_institucional: Mapped[str] = mapped_column(String(200), default="")
    correo_institucional_confirmado: Mapped[bool] = mapped_column(default=False)
    # Cuenta Google que autorizó escritura Calendar para este SC (no se comparte).
    cuenta_google_calendar: Mapped[str] = mapped_column(String(200), default="")


class SesionAcceso(Base):
    """Sesión del piloto. El encabezado de desarrollo no la reemplaza."""

    __tablename__ = "sesion_acceso"

    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    vence_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    rol_codigo: Mapped[str | None] = mapped_column(String(64), nullable=True)


class Rol(Base):
    __tablename__ = "rol"

    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(64), unique=True)
    nombre: Mapped[str] = mapped_column(String(120))


class Permiso(Base):
    __tablename__ = "permiso"

    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(64), unique=True)
    descripcion: Mapped[str] = mapped_column(String(300))


class RolPermiso(Base):
    __tablename__ = "rol_permiso"
    __table_args__ = (UniqueConstraint("rol_id", "permiso_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    rol_id: Mapped[int] = mapped_column(ForeignKey("rol.id"))
    permiso_id: Mapped[int] = mapped_column(ForeignKey("permiso.id"))


class Asignacion(Base):
    __tablename__ = "asignacion"
    __table_args__ = (
        CheckConstraint(
            "(centro_id IS NOT NULL AND protocolo_centro_id IS NULL) OR "
            "(centro_id IS NULL AND protocolo_centro_id IS NOT NULL)",
            name="asignacion_un_alcance",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    rol_id: Mapped[int] = mapped_column(ForeignKey("rol.id"))
    centro_id: Mapped[int | None] = mapped_column(ForeignKey("centro.id"), nullable=True)
    protocolo_centro_id: Mapped[int | None] = mapped_column(ForeignKey("protocolo_centro.id"), nullable=True)
    desde: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    hasta: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CaratulaVinculo(Base):
    """Relación explícita entre el código de un calendario y un protocolo. No se infiere."""

    __tablename__ = "caratula_vinculo"
    __table_args__ = (UniqueConstraint("centro_id", "codigo_calendario"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    codigo_calendario: Mapped[str] = mapped_column(String(80))
    protocolo_id: Mapped[int] = mapped_column(ForeignKey("protocolo.id"))


class CaratulaConfig(Base):
    __tablename__ = "caratula_config"

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    protocolo_id: Mapped[int] = mapped_column(ForeignKey("protocolo.id"))
    matriz_version_id: Mapped[int] = mapped_column(ForeignKey("matriz_version.id"))
    alias: Mapped[str] = mapped_column(String(80))
    estado: Mapped[str] = mapped_column(String(32), default="borrador")
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    aprobada_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CaratulaProcedimiento(Base):
    __tablename__ = "caratula_procedimiento"

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    config_id: Mapped[int] = mapped_column(ForeignKey("caratula_config.id"))
    orden: Mapped[int] = mapped_column(Integer)
    formulario_id: Mapped[int | None] = mapped_column(ForeignKey("formulario.id"), nullable=True)
    campo_id: Mapped[int | None] = mapped_column(ForeignKey("campo.id"), nullable=True)
    nombre: Mapped[str] = mapped_column(String(300))
    fuente: Mapped[str] = mapped_column(String(16), default="alpha")
    categoria: Mapped[str] = mapped_column(String(16), default="coincide")
    condicion: Mapped[str] = mapped_column(String(32), default="")
    instrucciones: Mapped[str] = mapped_column(Text, default="")


class GuiaDrive(Base):
    """Sección leída de un documento de Drive. No aprueba la guía ni escribe en Drive."""

    __tablename__ = "guia_drive"
    __table_args__ = (UniqueConstraint("centro_id", "archivo_id", "seccion"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    archivo_id: Mapped[str] = mapped_column(String(120))
    codigo_protocolo: Mapped[str] = mapped_column(String(80))
    nombre: Mapped[str] = mapped_column(String(300))
    enlace: Mapped[str] = mapped_column(String(300))
    seccion: Mapped[str] = mapped_column(String(120))
    alias_visita: Mapped[str] = mapped_column(String(80))
    visita_desde: Mapped[int | None] = mapped_column(nullable=True)
    visita_hasta: Mapped[int | None] = mapped_column(nullable=True)
    modificado: Mapped[str] = mapped_column(String(40))
    version_declarada: Mapped[str] = mapped_column(String(80), default="")
    estado: Mapped[str] = mapped_column(String(32), default="borrador")
    operativa: Mapped[bool] = mapped_column(default=False)
    procedimientos: Mapped[list] = mapped_column(JSON)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class GuiaCobertura(Base):
    """Elección de la SC: alias de Calendar y guía de Drive. No aprueba la carátula."""

    __tablename__ = "guia_cobertura"
    __table_args__ = (UniqueConstraint("centro_id", "codigo_calendario", "alias_visita"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    codigo_calendario: Mapped[str] = mapped_column(String(80))
    alias_visita: Mapped[str] = mapped_column(String(80))
    config_id: Mapped[int | None] = mapped_column(ForeignKey("caratula_config.id"), nullable=True)
    guia_drive_id: Mapped[int | None] = mapped_column(ForeignKey("guia_drive.id"), nullable=True)
    protocolo_id: Mapped[int | None] = mapped_column(ForeignKey("protocolo.id"), nullable=True)
    documento: Mapped[str] = mapped_column(String(200))
    version_etiqueta: Mapped[str] = mapped_column(String(200))
    seccion: Mapped[str] = mapped_column(String(80))
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    registrada_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AsignacionProtocoloCita(Base):
    """Protocolo elegido por la SC para una cita concreta. No modifica Calendar."""

    __tablename__ = "asignacion_protocolo_cita"
    __table_args__ = (UniqueConstraint("centro_id", "cita_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    cita_id: Mapped[str] = mapped_column(String(120))
    fecha: Mapped[str] = mapped_column(String(32))
    protocolo_id: Mapped[int | None] = mapped_column(ForeignKey("protocolo.id"), nullable=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    registrada_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cambios: Mapped[list] = mapped_column(JSON)
    codigo_operativo: Mapped[str] = mapped_column(String(80), default="")
    visita_asignada: Mapped[str] = mapped_column(String(80), default="")


class JornadaVinculo(Base):
    """W72 cierre + Extensión V1 en la misma jornada. El ID de extensión puede quedar pendiente."""

    __tablename__ = "jornada_vinculo"
    __table_args__ = (UniqueConstraint("centro_id", "jornada_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    jornada_id: Mapped[str] = mapped_column(String(240))
    fecha: Mapped[str] = mapped_column(String(32))
    cita_cierre_id: Mapped[str] = mapped_column(String(240), default="")
    cita_inicio_id: Mapped[str] = mapped_column(String(240), default="")
    participante_cierre: Mapped[str] = mapped_column(String(80), default="")
    participante_extension: Mapped[str] = mapped_column(String(80), default="")
    confirmada: Mapped[bool] = mapped_column(Boolean, default=True)
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"), nullable=True)
    registrada_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    actualizada_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CaratulaEmitida(Base):
    """Copia congelada. Una matriz posterior no la reescribe."""

    __tablename__ = "caratula_emitida"

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    config_id: Mapped[int] = mapped_column(ForeignKey("caratula_config.id"))
    matriz_version_id: Mapped[int] = mapped_column(Integer)
    version_etiqueta: Mapped[str] = mapped_column(String(200))
    alias: Mapped[str] = mapped_column(String(80))
    participante_codigo: Mapped[str] = mapped_column(String(80))
    fecha: Mapped[str] = mapped_column(String(32))
    modalidad: Mapped[str] = mapped_column(String(32))
    medico: Mapped[str] = mapped_column(String(120), default="")
    lineas: Mapped[list] = mapped_column(JSON)
    emitida_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PruebaDocumentacion(Base):
    """Copia de una prueba ficticia. No aprueba ni se reescribe si el borrador cambia."""

    __tablename__ = "prueba_documentacion"

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    config_id: Mapped[int] = mapped_column(ForeignKey("caratula_config.id"))
    matriz_version_id: Mapped[int] = mapped_column(Integer)
    version_etiqueta: Mapped[str] = mapped_column(String(200))
    participante: Mapped[str] = mapped_column(String(80))
    protocolo: Mapped[str] = mapped_column(String(80))
    visita: Mapped[str] = mapped_column(String(80))
    fecha: Mapped[str] = mapped_column(String(32))
    medico: Mapped[str] = mapped_column(String(120))
    caratula: Mapped[list] = mapped_column(JSON)
    hoja: Mapped[list] = mapped_column(JSON)
    estado: Mapped[str] = mapped_column(String(32), default="prueba")
    creada_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ValidacionObservacion(Base):
    """Juicio de revisión. No aprueba la plantilla."""

    __tablename__ = "validacion_observacion"

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    config_id: Mapped[int] = mapped_column(ForeignKey("caratula_config.id"))
    codigo: Mapped[str] = mapped_column(String(40))
    diseno: Mapped[str] = mapped_column(String(32), default="una-pagina")
    grupo: Mapped[str] = mapped_column(String(32))
    texto: Mapped[str] = mapped_column(String(300))
    detalle: Mapped[str] = mapped_column(Text, default="")
    estado: Mapped[str] = mapped_column(String(16), default="pendiente")
    revisor_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"), nullable=True)
    revisado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EventoAuditoria(Base):
    __tablename__ = "evento_auditoria"

    id: Mapped[int] = mapped_column(primary_key=True)
    entidad: Mapped[str] = mapped_column(String(80))
    entidad_id: Mapped[str] = mapped_column(String(64))
    accion: Mapped[str] = mapped_column(String(32))
    ocurrido_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"), nullable=True)
    centro_id: Mapped[int | None] = mapped_column(ForeignKey("centro.id"), nullable=True)
    antes: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    despues: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class ReglaAuditoriaClinica(Base):
    """Catálogo estable de reglas de auditoría clínica (Etapa 3)."""

    __tablename__ = "regla_auditoria_clinica"

    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(80), unique=True)
    categoria: Mapped[str] = mapped_column(String(40))
    descripcion: Mapped[str] = mapped_column(String(400))
    familia: Mapped[str] = mapped_column(String(24), default="general")
    alcance: Mapped[str] = mapped_column(String(24), default="serie_visitas")
    activa: Mapped[bool] = mapped_column(Boolean, default=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ReglaAuditoriaVersion(Base):
    """Parámetros versionados (globales o por centro/protocolo)."""

    __tablename__ = "regla_auditoria_version"
    __table_args__ = (UniqueConstraint("regla_id", "centro_id", "protocolo", "version", name="uq_regla_version_alcance"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    regla_id: Mapped[int] = mapped_column(ForeignKey("regla_auditoria_clinica.id"))
    centro_id: Mapped[int | None] = mapped_column(ForeignKey("centro.id"), nullable=True)
    protocolo: Mapped[str | None] = mapped_column(String(80), nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    parametros: Mapped[dict] = mapped_column(JSON)
    etiqueta: Mapped[str] = mapped_column(String(200), default="umbrales orientativos QA")
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class HallazgoClinico(Base):
    """Hallazgo clínico persistido (independiente de HallazgoOperativo)."""

    __tablename__ = "hallazgo_clinico"
    __table_args__ = (UniqueConstraint("centro_id", "identidad", name="uq_hallazgo_clinico_identidad"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    identidad: Mapped[str] = mapped_column(String(120))
    regla_codigo: Mapped[str] = mapped_column(String(80))
    regla_version: Mapped[int] = mapped_column(Integer)
    categoria: Mapped[str] = mapped_column(String(40))
    protocolo: Mapped[str] = mapped_column(String(80))
    participante: Mapped[str] = mapped_column(String(64))
    visita: Mapped[str] = mapped_column(String(40))
    visita_origen: Mapped[str] = mapped_column(String(64))
    fecha_clinica: Mapped[date | None] = mapped_column(Date, nullable=True)
    huella_evidencia: Mapped[str] = mapped_column(String(64))
    motivo: Mapped[str] = mapped_column(String(400))
    valores: Mapped[dict] = mapped_column(JSON)
    evidencia: Mapped[dict] = mapped_column(JSON)
    vigencia: Mapped[str] = mapped_column(String(24), default="vigente")
    estado_revision: Mapped[str] = mapped_column(String(32), default="pendiente")
    responsable_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"), nullable=True)
    observaciones: Mapped[str] = mapped_column(String(500), default="")
    detectado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    evaluado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    fuente_datos: Mapped[str] = mapped_column(String(16), default="demo")


class HallazgoClinicoEvento(Base):
    """Historial append-only de detección/revisión de hallazgos clínicos."""

    __tablename__ = "hallazgo_clinico_evento"

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    hallazgo_id: Mapped[int] = mapped_column(ForeignKey("hallazgo_clinico.id", ondelete="CASCADE"))
    accion: Mapped[str] = mapped_column(String(40))
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"), nullable=True)
    ocurrido_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    antes: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    despues: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class ResultadoLaboratorio(Base):
    """Determinación de laboratorio vigente (Etapa 4A). Sin inferencias clínicas."""

    __tablename__ = "resultado_laboratorio"
    __table_args__ = (
        UniqueConstraint("centro_id", "origen_id", name="uq_resultado_lab_origen"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    protocolo: Mapped[str] = mapped_column(String(80))
    participante: Mapped[str] = mapped_column(String(64))
    visita: Mapped[str] = mapped_column(String(40))
    visita_origen: Mapped[str] = mapped_column(String(64))
    parametro_original: Mapped[str] = mapped_column(String(120))
    parametro_codigo: Mapped[str] = mapped_column(String(64))
    tipo_resultado: Mapped[str] = mapped_column(String(16), default="numerico")
    valor: Mapped[str] = mapped_column(String(80))
    valor_numerico: Mapped[float | None] = mapped_column(Float, nullable=True)
    operador: Mapped[str | None] = mapped_column(String(8), nullable=True)
    unidad_original: Mapped[str | None] = mapped_column(String(40), nullable=True)
    unidad_normalizada: Mapped[str | None] = mapped_column(String(40), nullable=True)
    ref_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    ref_max: Mapped[float | None] = mapped_column(Float, nullable=True)
    ref_texto: Mapped[str | None] = mapped_column(String(120), nullable=True)
    laboratorio_origen: Mapped[str | None] = mapped_column(String(16), nullable=True)
    tipo_muestra: Mapped[str | None] = mapped_column(String(40), nullable=True)
    extraccion_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resultado_en: Mapped[date | None] = mapped_column(Date, nullable=True)
    anormal_informado: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    cs_ncs: Mapped[str | None] = mapped_column(String(8), nullable=True)
    es_basal: Mapped[bool] = mapped_column(Boolean, default=False)
    identidad: Mapped[str] = mapped_column(String(120))
    origen_id: Mapped[str] = mapped_column(String(200))
    fuente: Mapped[str] = mapped_column(String(16), default="demo")
    disponibilidad: Mapped[str] = mapped_column(String(8), default="si")
    referencia_origen: Mapped[str | None] = mapped_column(String(120), nullable=True)
    importado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ResultadoLaboratorioRevision(Base):
    """Snapshot append-only antes de reemplazar un resultado de laboratorio."""

    __tablename__ = "resultado_laboratorio_revision"

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    resultado_id: Mapped[int] = mapped_column(ForeignKey("resultado_laboratorio.id", ondelete="CASCADE"))
    origen_id: Mapped[str] = mapped_column(String(200))
    snapshot: Mapped[dict] = mapped_column(JSON)
    importado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reemplazado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reemplazado_por: Mapped[int | None] = mapped_column(Integer, nullable=True)


class MedicionHistorica(Base):
    """Valor vigente importado desde Alpha. La evolución en texto no entra acá."""

    __tablename__ = "medicion_historica"
    __table_args__ = (UniqueConstraint("centro_id", "origen_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    protocolo: Mapped[str] = mapped_column(String(80))
    protocolo_etiqueta_alpha: Mapped[str | None] = mapped_column(String(80), nullable=True)
    protocolo_id: Mapped[int | None] = mapped_column(ForeignKey("protocolo.id"), nullable=True)
    participante: Mapped[str] = mapped_column(String(64))
    visita: Mapped[str] = mapped_column(String(40))
    visita_origen: Mapped[str] = mapped_column(String(64))
    fecha: Mapped[date | None] = mapped_column(Date, nullable=True)
    fecha_clinica: Mapped[date | None] = mapped_column(Date, nullable=True)
    registrado_en_alpha: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    es_basal: Mapped[bool] = mapped_column(Boolean, default=False)
    rol_visita: Mapped[str] = mapped_column(String(16), default="desconocido")
    variable: Mapped[str] = mapped_column(String(40))
    toma: Mapped[int | None] = mapped_column(Integer, nullable=True)
    valor: Mapped[str] = mapped_column(String(40))
    valor_original: Mapped[str | None] = mapped_column(String(80), nullable=True)
    unidad: Mapped[str | None] = mapped_column(String(24), nullable=True)
    unidad_original: Mapped[str | None] = mapped_column(String(24), nullable=True)
    unidad_canonica: Mapped[str | None] = mapped_column(String(24), nullable=True)
    hora: Mapped[str | None] = mapped_column(String(8), nullable=True)
    posicion: Mapped[str | None] = mapped_column(String(40), nullable=True)
    disponibilidad: Mapped[str] = mapped_column(String(8), default="si")
    referencia_alpha: Mapped[str] = mapped_column(String(80))
    formulario_alpha_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    origen_id: Mapped[str] = mapped_column(String(200))
    fuente: Mapped[str] = mapped_column(String(16), default="desconocido")
    seccion: Mapped[str | None] = mapped_column(String(80), nullable=True)
    capturado_por: Mapped[int | None] = mapped_column(Integer, nullable=True)
    observado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    importado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class MedicionHistoricaRevision(Base):
    """Snapshot append-only del valor vigente antes de una corrección."""

    __tablename__ = "medicion_historica_revision"

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    medicion_id: Mapped[int] = mapped_column(ForeignKey("medicion_historica.id", ondelete="CASCADE"))
    origen_id: Mapped[str] = mapped_column(String(200))
    protocolo: Mapped[str] = mapped_column(String(80))
    participante: Mapped[str] = mapped_column(String(64))
    visita: Mapped[str] = mapped_column(String(40))
    visita_origen: Mapped[str] = mapped_column(String(64))
    variable: Mapped[str] = mapped_column(String(40))
    toma: Mapped[int | None] = mapped_column(Integer, nullable=True)
    valor: Mapped[str] = mapped_column(String(40))
    valor_original: Mapped[str | None] = mapped_column(String(80), nullable=True)
    unidad: Mapped[str | None] = mapped_column(String(24), nullable=True)
    unidad_original: Mapped[str | None] = mapped_column(String(24), nullable=True)
    unidad_canonica: Mapped[str | None] = mapped_column(String(24), nullable=True)
    hora: Mapped[str | None] = mapped_column(String(8), nullable=True)
    posicion: Mapped[str | None] = mapped_column(String(40), nullable=True)
    disponibilidad: Mapped[str] = mapped_column(String(8))
    referencia_alpha: Mapped[str] = mapped_column(String(80))
    formulario_alpha_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    seccion: Mapped[str | None] = mapped_column(String(80), nullable=True)
    fecha_clinica: Mapped[date | None] = mapped_column(Date, nullable=True)
    registrado_en_alpha: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    observado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    importado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    capturado_por: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reemplazado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reemplazado_por: Mapped[int | None] = mapped_column(Integer, nullable=True)


class PasoCita(Base):
    """Un paso de una cita. No reemplaza la llegada del paciente."""

    __tablename__ = "paso_cita"
    __table_args__ = (UniqueConstraint("centro_id", "fecha", "cita_id", "paso"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    fecha: Mapped[date] = mapped_column(Date)
    cita_id: Mapped[str] = mapped_column(String(180))
    paso: Mapped[str] = mapped_column(String(20))
    nombre: Mapped[str] = mapped_column(String(160))
    etiqueta: Mapped[str] = mapped_column(String(80))
    hora: Mapped[str] = mapped_column(String(5))
    usuario_id: Mapped[int] = mapped_column(Integer)
    registrada_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class HorarioVisita(Base):
    """Hora de un procedimiento. origen: paso | manual | NULL (legado/desconocido)."""

    __tablename__ = "horario_visita"
    __table_args__ = (UniqueConstraint("centro_id", "fecha", "cita_id", "procedimiento"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    fecha: Mapped[date] = mapped_column(Date)
    cita_id: Mapped[str] = mapped_column(String(180))
    procedimiento: Mapped[str] = mapped_column(String(160))
    hora: Mapped[str] = mapped_column(String(5))
    usuario_id: Mapped[int] = mapped_column(Integer)
    actualizado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    origen: Mapped[str | None] = mapped_column(String(16), nullable=True)
    paso_cita_id: Mapped[int | None] = mapped_column(ForeignKey("paso_cita.id", ondelete="SET NULL"), nullable=True)


class AtencionMedicion(Base):
    """Signos vitales y antropometría de Atención médica. Una fila por variable/toma."""

    __tablename__ = "atencion_medicion"
    __table_args__ = (UniqueConstraint("centro_id", "fecha", "cita_id", "variable", "toma"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    fecha: Mapped[date] = mapped_column(Date)
    cita_id: Mapped[str] = mapped_column(String(180))
    participante: Mapped[str] = mapped_column(String(64), default="")
    protocolo: Mapped[str] = mapped_column(String(80), default="")
    visita: Mapped[str] = mapped_column(String(40), default="")
    variable: Mapped[str] = mapped_column(String(40))
    toma: Mapped[int] = mapped_column(Integer, default=0)
    valor: Mapped[str] = mapped_column(String(40))
    unidad: Mapped[str | None] = mapped_column(String(24), nullable=True)
    hora: Mapped[str | None] = mapped_column(String(8), nullable=True)
    usuario_id: Mapped[int] = mapped_column(Integer)
    actualizado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AtencionNota(Base):
    """Nota de Atención médica (coord + EA / med concomitante). Por cita y día."""

    __tablename__ = "atencion_nota"
    __table_args__ = (UniqueConstraint("centro_id", "fecha", "cita_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    fecha: Mapped[date] = mapped_column(Date)
    cita_id: Mapped[str] = mapped_column(String(180))
    participante: Mapped[str] = mapped_column(String(64), default="")
    protocolo: Mapped[str] = mapped_column(String(80), default="")
    visita: Mapped[str] = mapped_column(String(40), default="")
    texto: Mapped[str] = mapped_column(Text, default="")
    eventos_adversos: Mapped[str] = mapped_column(String(8), default="")
    med_concomitante: Mapped[str] = mapped_column(String(8), default="")
    detalle: Mapped[str] = mapped_column(Text, default="")
    usuario_id: Mapped[int] = mapped_column(Integer)
    actualizado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class HorarioCambio(Base):
    """Cada corrección de una hora de procedimiento."""

    __tablename__ = "horario_cambio"

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    fecha: Mapped[date] = mapped_column(Date)
    cita_id: Mapped[str] = mapped_column(String(180))
    procedimiento: Mapped[str] = mapped_column(String(160))
    hora: Mapped[str] = mapped_column(String(5))
    usuario_id: Mapped[int] = mapped_column(Integer)
    cambiado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AvisoCircuito(Base):
    """Aviso operativo del circuito de visita. Una fila por destinatario e hito."""

    __tablename__ = "aviso_circuito"
    __table_args__ = (UniqueConstraint("centro_id", "clave"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    fecha: Mapped[date] = mapped_column(Date)
    cita_id: Mapped[str] = mapped_column(String(180), default="")
    paciente: Mapped[str] = mapped_column(String(80), default="")
    nombre: Mapped[str] = mapped_column(String(160), default="")
    protocolo: Mapped[str] = mapped_column(String(80), default="")
    visita: Mapped[str] = mapped_column(String(40), default="")
    destinatario: Mapped[str] = mapped_column(String(40))
    texto: Mapped[str] = mapped_column(String(160))
    clave: Mapped[str] = mapped_column(String(220))
    accion: Mapped[str] = mapped_column(String(40))
    usuario_id: Mapped[int] = mapped_column(Integer)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Llegada(Base):
    """Una llegada por paciente y día. No representa un procedimiento realizado."""

    __tablename__ = "llegada"
    __table_args__ = (UniqueConstraint("centro_id", "fecha", "paciente"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    fecha: Mapped[date] = mapped_column(Date)
    paciente: Mapped[str] = mapped_column(String(160))
    nombre: Mapped[str] = mapped_column(String(160))
    hora: Mapped[str] = mapped_column(String(5))
    registrada_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    usuario_id: Mapped[int | None] = mapped_column(Integer, nullable=True)


class LlegadaHistorial(Base):
    """Quién marcó o deshizo la llegada. No borra los pasos de la cita."""

    __tablename__ = "llegada_historial"

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    fecha: Mapped[date] = mapped_column(Date)
    paciente: Mapped[str] = mapped_column(String(160))
    nombre: Mapped[str] = mapped_column(String(160))
    accion: Mapped[str] = mapped_column(String(16))
    hora: Mapped[str] = mapped_column(String(5))
    usuario_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ocurrido_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ColaCaptura(Base):
    """Cola compartida de visitas a capturar. Dos usuarios del mismo participante reutilizan la misma fila."""

    __tablename__ = "cola_captura"
    __table_args__ = (UniqueConstraint("centro_id", "protocolo", "participante", "visita_origen"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    protocolo: Mapped[str] = mapped_column(String(80))
    participante: Mapped[str] = mapped_column(String(64))
    visita: Mapped[str] = mapped_column(String(40))
    visita_origen: Mapped[str] = mapped_column(String(64))
    fecha: Mapped[date | None] = mapped_column(Date, nullable=True)
    modificado: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    estado: Mapped[str] = mapped_column(String(16), default="pendiente")
    ultimo_error: Mapped[str | None] = mapped_column(String(200), nullable=True)
    actualizado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class InventarioAlphaConsulta(Base):
    """Consulta fechada del inventario autorizado leído por la extensión (solo lectura Alpha)."""

    __tablename__ = "inventario_alpha_consulta"

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    protocolo: Mapped[str] = mapped_column(String(80))
    protocolo_alpha_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    participante: Mapped[str | None] = mapped_column(String(64), nullable=True)
    alcance: Mapped[str] = mapped_column(String(16), default="protocolo")
    consultado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    procedencia: Mapped[str] = mapped_column(String(32), default="extension_alpha")
    paginas_leidas: Mapped[int] = mapped_column(Integer, default=0)
    page_size: Mapped[int] = mapped_column(Integer, default=5)
    corte: Mapped[str] = mapped_column(String(32), default="desconocido")
    total_alpha: Mapped[int | None] = mapped_column(Integer, nullable=True)
    filas_leidas: Mapped[int] = mapped_column(Integer, default=0)
    denominador_confiable: Mapped[bool] = mapped_column(Boolean, default=False)
    participantes: Mapped[int] = mapped_column(Integer, default=0)
    visitas: Mapped[int] = mapped_column(Integer, default=0)
    futuras: Mapped[int] = mapped_column(Integer, default=0)
    registradas: Mapped[int] = mapped_column(Integer, default=0)
    capturadas: Mapped[int] = mapped_column(Integer, default=0)
    parciales: Mapped[int] = mapped_column(Integer, default=0)
    sin_mediciones_aplicables: Mapped[int] = mapped_column(Integer, default=0)
    desconocidas: Mapped[int] = mapped_column(Integer, default=0)
    detalle: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    usuario_id: Mapped[int | None] = mapped_column(Integer, nullable=True)


class CatalogoAlphaProtocolo(Base):
    """Protocolo ya visto en Alpha. La búsqueda y la próxima descarga usan esta fila, no el listado completo."""

    __tablename__ = "catalogo_alpha_protocolo"
    __table_args__ = (
        UniqueConstraint("centro_id", "codigo", name="uq_catalogo_alpha_codigo"),
        UniqueConstraint("centro_id", "alpha_id", name="uq_catalogo_alpha_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    codigo: Mapped[str] = mapped_column(String(80))
    alpha_id: Mapped[str] = mapped_column(String(64))
    etiqueta: Mapped[str] = mapped_column(String(120), default="")
    participantes: Mapped[int] = mapped_column(Integer, default=0)
    visitas: Mapped[int] = mapped_column(Integer, default=0)
    actualizado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SincronizacionHistorica(Base):
    """Trabajo de sincronización histórica impulsado por la extensión (Alpha solo lectura)."""

    __tablename__ = "sincronizacion_historica"

    id: Mapped[int] = mapped_column(primary_key=True)
    centro_id: Mapped[int] = mapped_column(ForeignKey("centro.id"))
    alcance: Mapped[str] = mapped_column(String(16))
    protocolo: Mapped[str | None] = mapped_column(String(80), nullable=True)
    participante: Mapped[str | None] = mapped_column(String(64), nullable=True)
    estado: Mapped[str] = mapped_column(String(24), default="pendiente")
    motivo_bloqueo: Mapped[str | None] = mapped_column(String(200), nullable=True)
    extension_heartbeat: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    iniciado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    actualizado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finalizado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ultima_exitosa_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cursor_participante: Mapped[str | None] = mapped_column(String(64), nullable=True)
    cursor_visita: Mapped[str | None] = mapped_column(String(64), nullable=True)
    participantes_procesados: Mapped[int] = mapped_column(Integer, default=0)
    visitas_procesadas: Mapped[int] = mapped_column(Integer, default=0)
    capturas_nuevas: Mapped[int] = mapped_column(Integer, default=0)
    capturas_actualizadas: Mapped[int] = mapped_column(Integer, default=0)
    capturas_sin_cambio: Mapped[int] = mapped_column(Integer, default=0)
    errores: Mapped[int] = mapped_column(Integer, default=0)
    total_estimado: Mapped[int | None] = mapped_column(Integer, nullable=True)
    progreso_pct: Mapped[int] = mapped_column(Integer, default=0)
    cancelar: Mapped[bool] = mapped_column(Boolean, default=False)
    detalle: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    usuario_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    inventario_consulta_id: Mapped[int | None] = mapped_column(
        ForeignKey("inventario_alpha_consulta.id"), nullable=True
    )


class AuditoriaInmutable(RuntimeError):
    pass


@event.listens_for(EventoAuditoria, "before_update", propagate=True)
def _bloquear_cambio(mapper, connection, target) -> None:
    raise AuditoriaInmutable("evento_auditoria no admite modificaciones")


@event.listens_for(EventoAuditoria, "before_delete", propagate=True)
def _bloquear_baja(mapper, connection, target) -> None:
    raise AuditoriaInmutable("evento_auditoria no admite bajas")
