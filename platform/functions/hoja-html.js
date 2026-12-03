const ECG = ["Normal", "Anormal NO clínicamente significativo", "No evaluable", "Anormal clínicamente significativo"]

function hora(valor) {
  return valor ? valor : "____ : ____"
}

export function htmlHoja(hoja) {
  const opciones = ECG.map(opcion => `<li><span class="caja${hoja.ecgOpcion === opcion ? " marca" : ""}"></span>${opcion}</li>`).join("")
  return `<!doctype html><html lang="es"><head><meta charset="utf-8"><title>Hoja ${hoja.participanteId}</title>
    <style>
      body{margin:0;background:#d0d0d0}
      article{width:210mm;min-height:297mm;box-sizing:border-box;margin:0 auto 4mm;background:#fff;color:#1a1a1a;padding:10mm 12mm;font:10.5pt Arial,sans-serif;break-after:page}
      header{display:flex;justify-content:space-between;border-bottom:1px solid #9a9a9a;margin-bottom:4mm}
      h1{font-size:16pt;margin:0} h2{font-size:12pt;margin:3mm 0 1mm}
      .marca{border:1px solid #4a4a4a;padding:0 4px;font-size:9pt;font-weight:700}
      dl{display:grid;grid-template-columns:1fr 1fr 1fr;gap:2mm 6mm;margin:0 0 3mm}
      dt{font-size:8pt;color:#555} dd{margin:0;font-weight:700}
      table{width:100%;border-collapse:collapse;margin-bottom:2mm}
      th,td{border-bottom:1px solid #c8c8c8;text-align:left;padding:1.5mm 1mm;font-weight:400}
      th{color:#333;font-size:9pt}
      .punteada{border-bottom:1px dotted #666;color:#666}
      ul{list-style:none;padding:0;margin:0} li{padding:1.2mm 0;border-bottom:1px solid #ddd}
      .caja{display:inline-block;width:3.5mm;height:3.5mm;border:1px solid #333;margin-right:2mm;vertical-align:middle}
      .caja.marca{background:#333}
      .firma{display:grid;grid-template-columns:1fr 1fr 1fr;gap:8mm;margin-top:8mm}
      .firma span{display:block;border-bottom:1px solid #333;height:8mm}
    </style></head><body>
    <article>
      <header><div><strong>${hoja.centroNombre}</strong><h1>Hoja de trabajo</h1></div><div><span class="marca">${hoja.estado}</span><p>Página 1 de 2</p></div></header>
      <dl>
        <div><dt>Participante</dt><dd>${hoja.participanteId}</dd></div>
        <div><dt>Protocolo</dt><dd>${hoja.protocolo}</dd></div>
        <div><dt>Visita</dt><dd>${hoja.visita}</dd></div>
      </dl>
      <h2>Consentimiento informado</h2>
      <p>Inicio de lectura ${hora(hoja.consentimientoInicio)} · Fin del consentimiento ${hora(hoja.consentimientoFin)}</p>
      <h2>Tensión arterial</h2>
      <table><thead><tr><th>Toma</th><th>Hora</th><th>PA sistólica</th><th>PA diastólica</th><th>FC</th></tr></thead><tbody>
        <tr><td>Primera</td><td>${hora(hoja.ta1Hora)}</td><td>${hoja.ta1Sistolica}</td><td>${hoja.ta1Diastolica}</td><td>${hoja.ta1Fc}</td></tr>
        <tr><td>Segunda</td><td class="punteada"></td><td>${hoja.ta2Sistolica}</td><td>${hoja.ta2Diastolica}</td><td>${hoja.ta2Fc}</td></tr>
        <tr><td>Tercera</td><td>${hora(hoja.ta3Hora)}</td><td>${hoja.ta3Sistolica}</td><td>${hoja.ta3Diastolica}</td><td>${hoja.ta3Fc}</td></tr>
      </tbody></table>
      <h2>Antropometría</h2>
      <table><tbody>
        <tr><th>Altura (cms)</th><td>${hoja.altura}</td><th>Peso (kg)</th><td>${hoja.peso}</td></tr>
        <tr><th>Cintura · primera</th><td>${hoja.cintura1}</td><th>Cintura · segunda</th><td>${hoja.cintura2}</td></tr>
        <tr><th>IMC</th><td>${hoja.imc}</td><td colspan="2"></td></tr>
      </tbody></table>
    </article>
    <article>
      <header><div><strong>${hoja.centroNombre}</strong><h1>Hoja de trabajo</h1></div><div><span class="marca">${hoja.estado}</span><p>Página 2 de 2</p></div></header>
      <h2>ECG de 12 derivaciones</h2>
      <p>Hora ${hora(hoja.ecgHora)}</p>
      <ul>${opciones}</ul>
      <h2>Extracción de laboratorio</h2>
      <p>Hora de recolección ${hora(hoja.laboratorioHora)}</p>
      <h2>FSH sérica</h2>
      <p>¿Se realizó la prueba de FSH sérica? ${hoja.fsh || "Sí / No"}</p>
      <h2>Embarazo sérico</h2>
      <p>¿Se realizó una prueba de embarazo en suero? ${hoja.embarazo || "Sí / No"}</p>
      <h2>Observaciones</h2>
      <p>${hoja.observaciones || ""}</p>
      <div class="firma"><div><span></span>Firma</div><div><span></span>Sello</div><div><span></span>Fecha</div></div>
    </article>
    </body></html>`
}
