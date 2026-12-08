from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import JSON


class Base(DeclarativeBase):
    pass


JsonTipo = JSON().with_variant(JSONB(), "postgresql")


class ExtraccionCorrida(Base):
    __tablename__ = "extraccion_corrida"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    protocolo_alpha_id: Mapped[int] = mapped_column(Integer, nullable=False)
    codigo_protocolo: Mapped[str] = mapped_column(String(120), nullable=False)
    centro_alpha: Mapped[str | None] = mapped_column(String(64), nullable=True)
    origen: Mapped[str] = mapped_column(String(32), default="extension")
    capturado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    usuario_studyflow_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    estado: Mapped[str] = mapped_column(String(32), default="ok")
    resumen: Mapped[dict] = mapped_column(JsonTipo, default=dict)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)

    documentos: Mapped[list["ExtraccionDocumento"]] = relationship(back_populates="corrida", cascade="all, delete-orphan")

    __table_args__ = (Index("ix_extraccion_corrida_protocolo_fecha", "protocolo_alpha_id", "capturado_en"),)


class ExtraccionDocumento(Base):
    __tablename__ = "extraccion_documento"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    corrida_id: Mapped[int] = mapped_column(ForeignKey("extraccion_corrida.id", ondelete="CASCADE"), nullable=False)
    tipo: Mapped[str] = mapped_column(String(32), nullable=False)
    clave_externa: Mapped[str | None] = mapped_column(String(120), nullable=True)
    payload: Mapped[dict] = mapped_column(JsonTipo, nullable=False)

    corrida: Mapped[ExtraccionCorrida] = relationship(back_populates="documentos")
