# Etapa 4 — Diseño técnico: variables clínicas longitudinales

**Estado:** diseño aprobado. **4A Laboratorio implementada** (ver `docs/etapa4a-laboratorio.md`). 4B–4F pendientes de validación/implementación.  
**Punto de restauración Etapa 3:** commit `9131d35` · tag `etapa3-qa-estable`.  
**Restricciones de esta etapa de diseño:** no consultar Alpha, no reanudar sincronizaciones, no usar datos clínicos reales en QA, no modificar módulos operativos (Agenda, Recepción, Coordinación, Atención, carátulas), no decisiones clínicas automáticas.

---

## 1. Objetivo y principios

Ampliar el histórico longitudinal más allá de antropometría / signos vitales / banderas actuales, hacia siete familias prioritarias, reutilizando lo existente y separando claramente:

| Tipo de dato | Naturaleza | Encaje principal propuesto |
|--------------|------------|----------------------------|
| **Numérico** | Serie por visita/analito | Extensión de `medicion_historica` (+ metadatos de rango) o tabla hija de resultado de laboratorio |
| **Categórico** | Resultado ordinal/nominal | `medicion_historica` con `valor` categórico + catálogo, o campo tipado en tabla de dominio |
| **Evento longitudinal** | Inicio/fin, estado, seguimiento | Tabla de eventos (no forzar en `medicion_historica`) |
| **Tratamiento / exposición** | Producto, dosis, vía, intervalo | Tabla de exposiciones (IP / concomitante) |

### Principios
1. **Reutilizar** identidad de protocolo (`protocolo_identidad`), `fuente` (`alpha`/`demo`/`test`), revisiones append-only, hallazgos (`hallazgo_clinico`), Paciente 360°.
2. **No sobredimensionar** `medicion_historica`: su `valor` es `String(40)` y el modelo asume una medición escalar por (participante, visita_origen, variable, toma).
3. **No inferir** cierres, causalidades ni “normalidad clínica” si el origen no lo declara.
4. **QA solo sintético** (`demo`/`test`), semillas reproducibles, casos ± conocidos (patrón Etapa 3 / QA-AUDIT-V2).
5. **Cegamiento y confidencialidad** por familia (ver §9).

---

## 2. Inventario de lo ya disponible (local)

### 2.1 Histórico clínico (`medicion_historica` + revisión)
Variables ya materializadas vía captura/mapa:
- Antropometría: `peso`, `talla`, `cintura`
- Signos vitales: `pa_sistolica`, `pa_diastolica`, `fc` (+ toma, posición, hora)
- `consentimiento_inicio` — **solo hora de inicio FCI**
- `eventos_adversos` — **solo bandera Sí / No / ND** por visita (formulario de EA), sin fechas ni intensidad

Campos útiles ya presentes: `fecha_clinica`, `unidad` / `unidad_canonica`, `disponibilidad`, `referencia_alpha`, `formulario_alpha_id`, `fuente`, `seccion`, `es_basal`, `rol_visita`, versionado en `medicion_historica_revision`.

### 2.2 Paciente 360° / Estadísticas
Tarjetas: peso, PAS, PAD, FC, cintura, IMC (derivado).  
Bloque EA: lista visitas con bandera afirmativa + nota de que no hay cierre.  
Hallazgos de Auditoría Clínica Etapa 3 enlazables.

### 2.3 Operativo (no es histórico longitudinal de resultados)
- Pasos de llegada: `laboratorio`, `ecg` (hecho / hora operativa del día).
- `laboratorio_origen`, `seguimiento_laboratorio`, `alerta_laboratorio`: **metadatos de archivo** en Alpha (path/validado), **no** analitos ni rangos.
- `atencion_nota`: flags del día `eventos_adversos` / `med_concomitante` + texto corto de jornada — **no** sustituye registro longitudinal de EA/medicación.
- Auditoría operativa ficticia (`frontend/src/auditor/*`): casos de texto sobre ECG/lab/EA — útil como referencia de reglas narrativas, no como modelo de datos.

### 2.4 Estructura Alpha en paralelo (`studyflow_alpha` / mapa de claves)
Mapa actual: PA/FC/hora, peso/talla/cintura, inicio FCI, EA bandera.  
**Etapa 4 no consulta Alpha**; el diseño asume que, cuando se autorice ampliación de captura, el mapa se extenderá por familia. Hasta entonces, el diseño se valida solo con seeds sintéticos.

---

## 3. Arquitectura propuesta (alto nivel)

```mermaid
flowchart TB
  subgraph reuso [Reutilizar]
    MH[medicion_historica + revision]
    HC[hallazgo_clinico]
    P360[Paciente 360]
    FD[fuente_datos demo/test/alpha]
  end
  subgraph nuevo [Nuevo dominio Etapa 4]
    LAB[resultado_laboratorio / panel]
    EVT[evento_adverso]
    EXP[exposicion_tratamiento]
    ECG[resultado_ecg]
    CON[consentimiento_registro]
    CUE[cuestionario_respuesta]
  end
  FD --> MH
  FD --> LAB & EVT & EXP & ECG & CON & CUE
  MH --> P360
  LAB & EVT & EXP & ECG & CON & CUE --> P360
  MH & LAB & EVT & EXP & ECG --> HC
```

**Regla de modelado:**
- Si cabe en “un valor + unidad + fecha clínica + identidad de visita” → preferir **ampliar variables** en `medicion_historica` (o fila por analito).
- Si hay ciclo de vida (inicio/fin), múltiples atributos clínicos o listas → **tabla de dominio** con FK lógica a centro/protocolo/participante/visita_origen y `origen_id` estable.

Identidad lógica común sugerida:
`centro | protocolo_canonico | participante | dominio | clave_negocio | visita_origen?`

Versionado: snapshot append-only (patrón `medicion_historica_revision`) por dominio, sin borrar el vigente.

---

## 4. Familias (prioridad)

Para cada familia: disponible hoy · faltante · modelo · identidad · unidades · fechas · versionado · 360° · reglas futuras · cegamiento · QA sintético.

### 4.1 Laboratorio (prioridad 1) — **numérico (+ categórico ocasional)**

| Aspecto | Propuesta |
|---------|-----------|
| **Disponible** | Paso operativo “laboratorio realizado”; seguimiento de **archivo** (`laboratorio_origen` / `seguimiento_laboratorio`); carátula menciona panel sin campo propio. **No hay analitos numéricos** en histórico. |
| **Faltante** | Analito, valor, unidad, rango ref. inferior/superior, laboratorio emisor, fecha de muestra/resultado, flag fuera de rango **declarado**, panel/visita, estado de validación del resultado (distinto del archivo). |
| **Modelo** | Opción A (recomendada): `resultado_laboratorio` (vigente) + `resultado_laboratorio_revision`. Campos: identidad visita, `analito_codigo`, `analito_etiqueta`, `valor`, `valor_original`, `unidad`/`unidad_canonica`, `ref_min`/`ref_max`, `ref_texto`, `laboratorio_nombre`, `fecha_muestra`, `fecha_resultado`, `fuera_de_rango` (solo si origen lo indica), `disponibilidad`, `fuente`, `origen_id`, refs Alpha. Opción B: una fila `medicion_historica` por analito (`variable=lab.<analito>`) + JSON de rango en evidencia — más simple, peor para rangos/laboratorio. |
| **Identidad** | `(centro, protocolo, participante, visita_origen, analito_codigo, toma?, origen_id)`. |
| **Unidades** | Normalización canónica por analito (catálogo QA + mapa); conservar unidad original; no convertir si el factor es ambiguo. |
| **Fechas** | `fecha_muestra` y `fecha_resultado` distintas de `importado_en`; `fecha_clinica` = muestra cuando exista, si no resultado. |
| **Versionado** | Append-only al corregir valor/unidad/rango. |
| **360°** | Sección “Laboratorio”: últimos valores clave del protocolo, spark de 3–5 analitos configurables, tabla por visita, indicador “fuera de rango **según lab**” sin juicio clínico StudyFlow. |
| **Reglas futuras (diseño)** | Cambio longitudinal > umbral por analito; unidad inconsistente; valor sin rango cuando el panel sí trae rangos; repetición exacta multi-analito (calidad de datos). **No** “alerta clínica de gravedad”. |
| **Cegamiento** | Algunos analitos pueden ser cegados (p. ej. farmacodinamia): catálogo `visibilidad` por rol/protocolo; no mostrar a roles cegados. |
| **QA sintético** | Seed `QA-E4-LAB`: paneles normales, fuera de rango declarado, cambio brusco, unidad errónea, mismos valores repetidos; sin PDF reales. |

### 4.2 Eventos adversos (prioridad 2) — **evento longitudinal**

| Aspecto | Propuesta |
|---------|-----------|
| **Disponible** | Bandera `eventos_adversos` Sí/No/ND en histórico; flags de jornada en `atencion_nota`; **sin** fechas, intensidad, causalidad, acciones ni seguimiento. |
| **Faltante** | Identificador de evento, término/descripción corta estructurada, fecha inicio, fecha fin (o abierto), estado (en curso/resuelto/… **solo si consta**), intensidad/gravedad, causalidad, acciones, desenlace, vínculo a visita de detección. |
| **Modelo** | `evento_adverso` + `evento_adverso_evento` (historial de cambios de estado) o revisión append-only. **No** reutilizar solo la bandera: la bandera por visita puede coexistir como señal de cobertura (“hubo declaración en visita”), distinta del registro del EA. |
| **Identidad** | `(centro, protocolo, participante, id_evento_origen)` estable; visitas de mención como N:M opcional. |
| **Unidades** | N/A (categóricos + fechas). |
| **Fechas** | `fecha_inicio`, `fecha_fin` nullable; no inventar fin. |
| **Versionado** | Cada cambio de estado/campos → revisión; conservar valores previos. |
| **360°** | Timeline de EA abiertos/cerrados **según datos**; enlace a detalle; **no** semáforo clínico. Mantener bandera por visita como cobertura. |
| **Reglas futuras** | EA afirmativo en visita sin ningún `evento_adverso` enlazable (cobertura); fecha fin &lt; inicio; intensidad ausente cuando el formulario la exige (si mapa lo declara). **Retirado y no reintroducir:** inferir “EA sin cierre” sin modelo de cierre. |
| **Cegamiento** | Detalle de EA puede ser sensible; restringir a roles clínicos autorizados; no mezclar con vistas operativas de recepción. |
| **QA sintético** | EA abierto, resuelto con fechas, bandera Sí sin detalle (cobertura), fechas incoherentes, cambio de intensidad versionado. |

### 4.3 Producto de investigación (prioridad 3) — **tratamiento / exposición**

| Aspecto | Propuesta |
|---------|-----------|
| **Disponible** | Nada estructurado en histórico longitudinal. Operativa/IWRS en carátula como procedimiento, no dosis. |
| **Faltante** | Identificador de producto/kit (sin romper cegamiento), fecha/hora administración, visita, dosis, vía, cumplimiento, lote/kit si está permitido mostrar. |
| **Modelo** | `exposicion_tratamiento` con `tipo='ip'`. Campos mínimos: fechas, visita_origen, `producto_codigo` (puede ser cegado), `dosis`, `unidad`, `via`, `cumplimiento`, `kit_ref` opcional, fuente, origen_id. |
| **Identidad** | `(centro, protocolo, participante, visita_origen, administracion_id_origen)`. |
| **Unidades** | Dosis + unidad canónica; no convertir entre presentaciones sin catálogo. |
| **Fechas** | `fecha_administracion` / hora; distinta de importación. |
| **Versionado** | Revisión si se corrige dosis/fecha. |
| **360°** | Línea de exposiciones IP por visita; ocultar códigos de desenlace a roles cegados. |
| **Reglas futuras** | Administración fuera de ventana de visita (si hay ventana declarada en esquema); dosis duplicada mismo día; unidad inconsistente. Sin juicio de eficacia. |
| **Cegamiento** | **Crítico:** no exponer brazo/tratamientos que rompan ciego; usar etiquetas neutrales; matriz de visibilidad por rol. |
| **QA sintético** | Administraciones dentro/fuera de ventana, dosis repetida, kit visible vs oculto según rol de prueba. |

### 4.4 Medicación concomitante (prioridad 4) — **tratamiento**

| Aspecto | Propuesta |
|---------|-----------|
| **Disponible** | Flag de jornada `med_concomitante` en `atencion_nota`. Sin listado de fármacos. |
| **Faltante** | Principias activas/nombre, dosis, vía, frecuencia, fecha inicio/fin, indicación (si existe sin narrativa libre excesiva), en curso/suspendida. |
| **Modelo** | Misma familia `exposicion_tratamiento` con `tipo='concomitante'` **o** tabla `medicacion_concomitante` si el ciclo de vida difiere mucho del IP. Preferible unificar exposiciones con discriminador `tipo`. |
| **Identidad** | `(centro, protocolo, participante, farmaco_codigo, fecha_inicio, origen_id)`. |
| **Unidades** | Dosis + frecuencia normalizada (catálogo). |
| **Fechas** | Inicio obligatorio si consta; fin nullable. |
| **Versionado** | Revisiones de dosis/estado. |
| **360°** | Listado “en curso” / históricas; no mezclar con IP cegado. |
| **Reglas futuras** | Solapamientos exactos duplicados; fin &lt; inicio; medicamento sin fecha inicio cuando el formulario la exige. |
| **Cegamiento** | Menor que IP, pero puede revelar indicaciones; limitar texto libre; roles clínicos. |
| **QA sintético** | Concomitantes estables, suspensión, duplicado, fechas inválidas. |

### 4.5 ECG (prioridad 5) — **categórico (+ opcional numérico)**

| Aspecto | Propuesta |
|---------|-----------|
| **Disponible** | Paso operativo “ECG realizado”; heurísticas ficticias de auditoría de texto (`resultado` normal/anormal). **No** resultado estructurado en histórico. |
| **Faltante** | Resultado categórico (normal/anormal/no evaluable), fecha/hora del trazado, opcionales: FC ECG, intervalo PR/QRS/QTc si existen como campos estructurados. |
| **Modelo** | Corto plazo: `medicion_historica` variables `ecg_resultado` (categórico), opc. `ecg_qtc` numérico. Si crece: `resultado_ecg` con revisión. |
| **Identidad** | `(centro, protocolo, participante, visita_origen, origen_id)`. |
| **Unidades** | ms para intervalos; categórico sin unidad. |
| **Fechas** | Fecha/hora del ECG como `fecha_clinica` / `hora`. |
| **Versionado** | Revisión si cambia el resultado categórico. |
| **360°** | Chip por visita (Normal / Anormal / ND); serie QTc si hay datos. |
| **Reglas futuras** | Cambio de normal→anormal entre visitas (calidad/cobertura, no diagnóstico); QTc delta orientativo; ECG antes de FCI si ambas horas constan (extensión de horario). |
| **Cegamiento** | Habitualmente visible a roles clínicos; sin interpretación automática. |
| **QA sintético** | Normal estable, cambio a anormal, QTc extremo sintético, sin trazado binario. |

### 4.6 Consentimientos (prioridad 6) — **evento / registro categórico-temporal**

| Aspecto | Propuesta |
|---------|-----------|
| **Disponible** | Solo `consentimiento_inicio` (hora FCI). Fin y reconsentimiento **explícitamente fuera** del extracto actual. |
| **Faltante** | Tipo (inicial, reconsentimiento, adenda), versión de documento, fecha/hora inicio y fin si existen, resultado (firmado/no), visita. |
| **Modelo** | `consentimiento_registro` (no sobrecargar la variable hora). Mantener `consentimiento_inicio` en `medicion_historica` por compatibilidad con reglas Etapa 3 de horarios. |
| **Identidad** | `(centro, protocolo, participante, tipo, version_doc, visita_origen?, origen_id)`. |
| **Unidades** | N/A. |
| **Fechas** | Fecha/hora de firma; no inventar fin. |
| **Versionado** | Revisión si corrigen hora/versión. |
| **360°** | Línea temporal de consentimientos; hora FCI ya usable vs vitales. |
| **Reglas futuras** | Vitales antes de FCI (ya existe); reconsentimiento sin FCI inicial; versión de documento faltante si el formulario la exige. |
| **Cegamiento** | Metadatos de consentimiento suelen ser operativos/clínicos; evitar texto de discusión. |
| **QA sintético** | FCI + vitales previos; reconsentimiento; versión omitida. |

### 4.7 Cuestionarios (prioridad 7) — **categórico / numérico de score**

| Aspecto | Propuesta |
|---------|-----------|
| **Disponible** | Nada en histórico estructurado; solo mención operativa/procedimientos. |
| **Faltante** | Instrumento (código), ítem o score total, valor, visita, fecha, completitud. |
| **Modelo** | `cuestionario_respuesta` (instrumento, item_codigo nullable, score_total nullable, valor, visita_origen, fecha_clinica, completitud). Evitar guardar narrativas libres de ítems abiertos en v1. |
| **Identidad** | `(centro, protocolo, participante, instrumento, item_codigo|TOTAL, visita_origen, origen_id)`. |
| **Unidades** | Scores adimensionales o según instrumento. |
| **Fechas** | Fecha de administración del cuestionario. |
| **Versionado** | Revisión de scores corregidos. |
| **360°** | Serie de scores totales por instrumento autorizado; no mostrar ítems sensibles. |
| **Reglas futuras** | Score faltante con expectativa; salto imposible entre visitas (calidad de captura); cuestionario incompleto declarado. |
| **Cegamiento / privacidad** | Alto: muchos ítems son sensibles; v1 solo scores agregados autorizados por protocolo; roles restringidos. |
| **QA sintético** | Scores estables, salto absurdo, incompleto, instrumento desconocido. |

---

## 5. Integración con Paciente 360°

Extender por secciones colapsables (sin romper tarjetas actuales):

1. Vitales / antropometría (actual)  
2. Laboratorio (analitos configurables)  
3. ECG  
4. Eventos adversos (timeline)  
5. Tratamientos (IP cegado + concomitante)  
6. Consentimientos  
7. Cuestionarios (scores)  
8. Hallazgos de auditoría (Etapa 3 + futuras Etapa 4)

Navegación desde Auditoría Clínica: mismo evento `studyflow-abrir-360` con protocolo/participante.

---

## 6. Auditoría Clínica (futuro, sin implementar ahora)

- Nuevas reglas **solo de calidad de datos / coherencia**, versionadas como Etapa 3.  
- Umbrales por protocolo vía `regla_auditoria_version`.  
- Sin diagnósticos, sin “gravedad clínica” automática, sin cierre inferido de EA.  
- Evaluación inicial solo sobre `fuente ∈ {demo, test}`.

---

## 7. Datos sintéticos QA (obligatorio antes de captura real)

| Conjunto | Contenido |
|----------|-----------|
| `QA-E4-LAB` | Paneles, rangos, unidades, deltas |
| `QA-E4-EA` | Eventos abiertos/cerrados, banderas de cobertura |
| `QA-E4-TX` | IP + concomitante, ventanas, cegamiento por rol |
| `QA-E4-ECG` | Resultados categóricos ± QTc |
| `QA-E4-CON` | FCI / reconsentimiento / horarios |
| `QA-E4-CUE` | Scores e incompletitud |

Patrón: semilla fija, JSON de esperados, script de sensibilidad/FP/FN (como `eval_auditoria_qa_v2.py`).  
**Prohibido** usar mediciones `fuente=alpha` en pruebas de Etapa 4.

---

## 8. Orden de implementación sugerido (post-aprobación)

1. Contrato de dominio + migraciones (lab + EA primero).  
2. Seeds QA y pruebas de motor/API sin tocar Agenda/Recepción/etc.  
3. Extensión Paciente 360° (secciones).  
4. Reglas de auditoría opt-in por familia.  
5. Ampliación de mapa/captura (solo cuando se autorice; fuera de este diseño de aprobación).  
6. IP / concomitante / ECG / consentimientos / cuestionarios en oleadas.

---

## 9. Restricciones transversales

| Tema | Norma |
|------|--------|
| Alpha | No consultar en diseño ni en QA de esta etapa |
| Sync | No reanudar |
| Datos reales | Excluidos de pruebas |
| Módulos operativos | Sin cambios de comportamiento |
| Narrativas | No persistir evoluciones en texto libre |
| Decisiones clínicas | Prohibidas en motor y UI |
| Cegamiento | Matrices de visibilidad por familia/rol/protocolo |

---

## 10. Decisiones que pedimos aprobar

1. **Laboratorio y EA** como primeras implementaciones; ¿acuerdo con tablas de dominio propias (no solo `medicion_historica`)?  
2. **Unificar IP + concomitante** en `exposicion_tratamiento` con discriminador `tipo`.  
3. **ECG y scores** pueden empezar en `medicion_historica` / tabla ligera; lab/EA/tratamientos en tablas propias.  
4. **Mantener** la bandera `eventos_adversos` por visita además del registro de evento.  
5. **Mantener** `consentimiento_inicio` en histórico y añadir `consentimiento_registro` para el resto.  
6. **QA 100 % sintético** antes de cualquier ampliación de captura.  
7. **Sin reglas clínicas automáticas**; solo calidad de datos, con umbrales aprobados aparte.

---

*Documento de diseño únicamente. No implementa código ni altera el punto de restauración Etapa 3.*
