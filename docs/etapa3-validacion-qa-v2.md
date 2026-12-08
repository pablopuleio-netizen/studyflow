# Etapa 3 — Validación QA-AUDIT-V2

Protocolo aislado `QA-AUDIT-V2`, fuente `test`, semilla reproducible `20261208`.  
No modifica reglas ni umbrales. No consulta Alpha. No borra el legado `QA-AUDIT` (demo).

## A. Casos controlados (± por regla)

Registro: `backend/scripts/qa_auditoria_v2_esperado.json`  
Evaluación: `backend/scripts/eval_auditoria_qa_v2.py`

| Métrica | Resultado |
|---------|-----------|
| Casos en métrica | 27 (14 positivos + 13 negativos) |
| TP / FN / TN / FP | 14 / 0 / 13 / 0 |
| Sensibilidad | 1.000 |
| Especificidad | 1.000 |
| Fallos | ninguno |
| Rendimiento evaluar V2 | ≈ 0,3 s |

Las 13 reglas activas tienen al menos un caso positivo y uno negativo conocidos.  
Hallazgos vigentes V2 totales: **32** (no confundir con los 14 TP: un paciente puede generar varias filas/reglas/visitas).

Desglose de los 32:
- **26** en participantes de casos conocidos (`SYN-V2-POS-*` / `SYN-V2-NEG-*`)
- **6** en la cohorte limpia (ver sección B)

### Verificaciones de cierre (solo lectura / sin Alpha)
Script `verify_etapa3_cierre.py`:
- Idempotencia: segunda evaluación V2 → `creados = 0`
- Persistencia de revisión tras reevaluación
- Paciente 360° accesible para participante V2
- Hallazgos QA sin `fuente_datos=alpha`; stock Alpha intacto y excluido de evaluación

## B. Cohorte limpia (80 pacientes)

Participantes `SYN-V2-OK-000` … `SYN-V2-OK-079` con trayectorias fisiológicas (estable, aumento/descenso gradual, oscilante), sin inconsistencias intencionales.

| Indicador | Valor |
|-----------|-------|
| Pacientes limpios | 80 |
| Pacientes con hallazgo | 6 |
| Hallazgos | 6 |
| Regla | solo `clin.repeticion_multiparametro` |

### Evidencia (coincidencias exactas ≥4 parámetros entre visitas consecutivas)

| Participante | Visita | vs | Parámetros idénticos (n) |
|--------------|--------|----|--------------------------|
| SYN-V2-OK-002 | V3 | V2 | cintura, FC, PAD, PAS, talla (**5**) — peso distinto |
| SYN-V2-OK-012 | V2 | V1 | cintura, PAD, peso, talla (**4**) |
| SYN-V2-OK-027 | V5 | V4 | cintura, FC, PAD, PAS (**4**) |
| SYN-V2-OK-040 | V4 | V3 | cintura, PAD, peso, talla (**4**) |
| SYN-V2-OK-041 | V3 | V2 | FC, PAD, PAS, talla (**4**) |
| SYN-V2-OK-072 | V5 | V4 | FC, PAD, PAS, talla (**4**) |

Ejemplo verificado en mediciones (`SYN-V2-OK-002`, V2→V3):  
cintura 60=60, FC 67=67, PAD 72=72, PAS 123=123, talla 165.6=165.6; peso 64.1≠63.6.  
Cumple el umbral vigente `min_parametros = 4` sin ser un caso de error intencional del seed.

Los otros **74** pacientes limpios no generaron hallazgos.

## C. Relación 14 TP vs 32 hallazgos

Los 14 TP miden “¿se detectó el caso positivo esperado?”.  
Los 32 son filas vigentes tras materializar todas las reglas sobre todo el protocolo V2 (efectos colaterales en POS/NEG + 6 repeticiones de la cohorte limpia).
