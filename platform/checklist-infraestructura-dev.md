# Checklist de infraestructura DEV

Revisión previa. Ningún ítem se ejecuta hasta una autorización aparte.

- [ ] El proyecto de DEV es distinto de TEST y de PROD.
- [ ] Región `southamerica-east1`. El documento `centros/cemedic` se completa con merge y no se duplica.
- [ ] La función usa la cuenta de ejecución del proyecto, sin clave descargada.
- [ ] Esa cuenta no es owner ni editor y no alcanza a los otros proyectos.
- [ ] Secret Manager guarda el valor. Firestore guarda solo la ruta.
- [ ] El frontend no recibe credenciales de administrador.
- [ ] Reglas de Firestore y Storage publicadas son las del repositorio.
- [ ] Índices de `screening-filas` e `historico` publicados.
- [ ] Datos clínicos deshabilitados.
- [ ] La prueba de humo de `pruebas-post-despliegue.md` pasa con dos centros ficticios.
- [ ] La copia con retención y la restauración en un proyecto vacío quedan fuera de este paso.
