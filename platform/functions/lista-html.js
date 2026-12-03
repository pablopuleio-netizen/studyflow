function escapar(valor) {
  return String(valor ?? "").replace(/[&<>"]/g, caracter => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[caracter])
}

function lineaProcedimiento(item) {
  const nombre = typeof item === "string" ? item : item.procedimiento
  const hora = typeof item === "string" || !item.hora ? "Pendiente" : item.hora
  return `${escapar(nombre)} · ${escapar(hora)}`
}

function procedimientosDe(fila) {
  const items = fila.horarios?.length ? fila.horarios : fila.procedimientos
  return items?.length
    ? items.map(item => `<div>${lineaProcedimiento(item)}</div>`).join("")
    : "<div>Procedimientos de Drive sin cargar</div>"
}

function filaDe(fila) {
  const telefono = fila.telefono === undefined ? "" : fila.telefono || "No informado"
  const procedimientos = procedimientosDe(fila)
  const alertas = (fila.alertas || []).map(alerta => `<div class="alerta">${escapar(alerta)}</div>`).join("")
  return `<tr>
    <td>${escapar(fila.hora || "______")}</td>
    <td>${escapar(fila.participanteId)}</td>
    <td>${escapar(fila.protocolo)}</td>
    <td>${escapar(fila.visita)}</td>
    <td>${escapar(fila.modalidad || "Sin definir")}</td>
    <td>${escapar(telefono)}</td>
    <td>${escapar(fila.remis || "No informado")}</td>
    <td class="procedimientos">${procedimientos}</td>
    <td class="alertas">${alertas}</td>
  </tr>`
}

const TABLA = `<table><colgroup><col><col><col><col><col><col><col><col><col></colgroup><thead><tr><th>Hora</th><th>Participante</th><th>Protocolo</th><th>Visita</th><th>Modalidad</th><th>Teléfono</th><th>Remís</th><th>Procedimientos</th><th>Alertas</th></tr></thead><tbody>`

export function htmlLista(lista) {
  const bloques = []
  let anterior = null
  let filas = []
  let telefonicasAbiertas = false
  function cerrar() {
    if (!anterior) return
    const etiqueta = anterior.telefonica ? "h3" : "h2"
    bloques.push(`<${etiqueta}>${escapar(anterior.medico)}</${etiqueta}>${TABLA}${filas.join("")}</tbody></table>`)
    filas = []
  }
  for (const fila of lista.filas) {
    const medico = fila.medico || "Médico sin definir"
    if (fila.telefonica && !telefonicasAbiertas) {
      cerrar()
      bloques.push("<h2>Telefónicas</h2>")
      telefonicasAbiertas = true
      anterior = null
    }
    if (anterior && anterior.medico !== medico) cerrar()
    filas.push(filaDe(fila))
    anterior = { ...fila, medico }
  }
  cerrar()
  return `<!doctype html><html lang="es"><head><meta charset="utf-8"><title>Lista ${escapar(lista.fecha)}</title>
    <style>
      @page { size: A4; margin: 12mm; }
      body { margin: 0; color: #000; background: #fff; font: 10pt Arial, sans-serif; }
      h1 { font-size: 16pt; margin: 0 0 2mm; break-after: avoid; }
      h2, h3 { font-size: 13pt; margin: 6mm 0 2mm; border-bottom: 1px solid #000; break-after: avoid; }
      h3 { font-size: 11pt; }
      table { width: 100%; border-collapse: collapse; table-layout: fixed; }
      col:nth-child(1) { width: 6%; } col:nth-child(2) { width: 9%; } col:nth-child(3) { width: 18%; }
      col:nth-child(4) { width: 7%; } col:nth-child(5) { width: 11%; } col:nth-child(6) { width: 12%; }
      col:nth-child(7) { width: 10%; } col:nth-child(8) { width: 15%; } col:nth-child(9) { width: 12%; }
      th, td { box-sizing: border-box; border: 1px solid #000; padding: 1mm; vertical-align: top; text-align: left; hyphens: none; word-break: normal; overflow-wrap: normal; }
      th { font-size: 8pt; white-space: nowrap; }
      .procedimientos, .alertas { font-size: 9pt; line-height: 1.35; }
      tr, .caratula h2, .caratula p, .caratula li { break-inside: avoid; }
      .alerta { font-weight: 700; border: 1px solid #000; padding: 0.4mm 1mm; margin: 0 0 1mm; }
      .caratula { break-before: page; break-inside: auto; }
      .caratula h2 { border-bottom: 1px solid #000; }
    </style></head><body>
      <h1>${escapar(lista.nombreCentro || lista.centroId)}</h1>
      <p>Lista diaria · ${escapar(lista.centroId)} · ${escapar(lista.fecha)}${lista.medico ? ` · ${escapar(lista.medico)}` : ""}</p>
      ${bloques.join("")}
    </body></html>`
}

export function htmlJornada(lista) {
  const caratulas = lista.filas.filter(fila => (fila.procedimientos || []).length > 0).map((fila, indice) => {
    const items = fila.horarios?.length ? fila.horarios : fila.procedimientos
    const emitible = items?.length > 0
    const procedimientos = emitible
      ? `<ul>${items.map(item => `<li>${lineaProcedimiento(item)}</li>`).join("")}</ul>`
      : "<p>Carátula no emitida. La guía no está validada.</p>"
    const telefono = fila.telefonica ? "<p>Visita telefónica</p>" : ""
    const titulo = indice === 0 ? "<h1>Carátulas de la jornada</h1>" : ""
    return `<article class="caratula">${titulo}
      <p>${escapar(lista.nombreCentro || lista.centroId)} · ${escapar(lista.centroId)} · ${escapar(lista.fecha)}</p>
      <h2>Carátula ${escapar(fila.participanteId)} · ${escapar(fila.visita)}</h2>
      <p>${escapar(fila.medico || "")} · ${escapar(fila.protocolo)} · ${escapar(fila.modalidad || "")} · ${escapar(fila.hora || "sin hora")}</p>
      ${telefono}
      <p>Estado de la guía: ${escapar(fila.estadoGuia || "sin estado")}</p>
      ${procedimientos}
      ${(fila.alertas || []).map(alerta => `<p class="alerta">${escapar(alerta)}</p>`).join("")}
    </article>`
  }).join("")
  return `${htmlLista(lista).replace("</body></html>", "")}${caratulas}</body></html>`
}
