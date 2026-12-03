"""Catálogo de roles y funciones. No incluye personas ni protocolos reales."""

ROLES = (
    ("investigador", "Investigador"),
    ("subinvestigador", "Sub-investigador"),
    ("coordinador", "Coordinador"),
    ("farmaceutico", "Farmacéutico"),
    ("laboratorio", "Laboratorio"),
    ("administrador", "Administrador"),
)

TIPOS_DE_CAMPO = (
    "TextField",
    "SingleLineField",
    "MultiLineField",
    "BooleanField",
    "YesNoField",
    "IntegerField",
    "DecimalField",
    "DateField",
    "TimeField",
    "RadioField",
    "SelectField",
    "SelectAsyncField",
    "MultiCheckBoxField",
    "FileUploadField",
    "SnomedField",
    "ArrayField",
    "DividerField",
    "BMIField",
    "PersonalHistoryOpenItemsField",
    "DrugsOpenItemsField",
    "AdverseEventsOpenItemsField",
    "AdverseEventsAsyncField",
)

CATALOGOS_SELECTOR = (
    "RoutesOfAdministration",
    "Units",
    "Frequencies",
    "Intensity",
    "Actions",
    "RelationWithDrugs",
)

PERMISOS = (
    ("protocolo.ver", "Ver protocolos del alcance"),
    ("matriz.editar", "Editar borradores de matriz y formulario"),
    ("matriz.publicar", "Publicar una versión"),
    ("visita.ejecutar", "Abrir una visita ejecutada"),
    ("respuesta.cargar", "Cargar respuestas clínicas"),
    ("evolucion.firmar", "Firmar una evolución"),
    ("adjunto.validar", "Validar un adjunto"),
    ("identidad.ver", "Ver la identidad personal"),
    ("coordinacion.ver", "Ver la coordinación operativa"),
)
