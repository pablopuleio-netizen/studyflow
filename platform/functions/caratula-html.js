function horaDe(caratula, nombre) {
  const item = (caratula.horarios || []).find(horario => horario.procedimiento === nombre)
  return item?.hora || "Pendiente"
}

export function htmlCaratula(caratula) {
  const items = caratula.procedimientos.length
    ? caratula.procedimientos.map(nombre => `<li><span class="box"></span>${nombre} · ${horaDe(caratula, nombre)}</li>`).join("")
    : `<li class="aviso">${caratula.estadoGuia}. No hay procedimientos disponibles.</li>`
  const origen = caratula.archivoId
    ? `Guía ${caratula.archivoId} · ${caratula.seccionId || caratula.visita} · versión ${caratula.version}`
    : "Sin guía de Drive"
  return `<!doctype html><html lang="es"><head><meta charset="utf-8"><title>Carátula ${caratula.citaId}</title>
    <style>
      body{margin:0;background:#d0d0d0}
      article{width:210mm;min-height:297mm;box-sizing:border-box;margin:0 auto;background:#fff;color:#1a1a1a;padding:12mm 14mm;font:11pt Arial,sans-serif}
      header{border-bottom:1px solid #9a9a9a;margin-bottom:6mm}
      h1{font-size:18pt;margin:1mm 0 3mm}
      dl{display:grid;grid-template-columns:1fr 1fr;gap:2mm 8mm;margin:0 0 6mm}
      dt{font-size:8pt;color:#555;text-transform:uppercase} dd{margin:0;font-weight:700}
      ol{padding:0;margin:0;list-style:none}
      li{display:flex;gap:3mm;align-items:center;border-bottom:1px solid #cfcfcf;padding:2.5mm 0}
      .box{width:4mm;height:4mm;border:1px solid #4a4a4a;display:inline-block}
      .origen{color:#333;font-size:9pt;margin-top:4mm}
      .notas span{display:block;border-bottom:1px solid #6a6a6a;height:8mm}
      .aviso{color:#333}
    </style></head><body><article>
      <header><p>Página 1 de 1</p><h1>Carátula de visita</h1></header>
      <dl>
        <div><dt>Participante</dt><dd>${caratula.participanteId}</dd></div>
        <div><dt>Protocolo</dt><dd>${caratula.protocolo}</dd></div>
        <div><dt>Visita</dt><dd>${caratula.visita}</dd></div>
        <div><dt>Fecha</dt><dd>${caratula.fecha}</dd></div>
        <div><dt>Médico</dt><dd>${caratula.medico}</dd></div>
      </dl>
      <ol>${items}</ol>
      <p class="origen">${origen}</p>
      <section class="notas"><h2>Notas</h2><span></span><span></span><span></span></section>
    </article></body></html>`
}
