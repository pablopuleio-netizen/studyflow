(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  root.StudyFlowCaptura = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  const SECCIONES = ['Datos Antropométricos', 'Signos vitales'];

  function sinEvolucion(captura) {
    const copia = Object.assign({}, captura || {});
    delete copia.evolucionLibre;
    return copia;
  }

  function quitarEdicion(captura) {
    const base = sinEvolucion(captura);
    base.formularios = (base.formularios || []).map(formulario => {
      const campos = (formulario.campos || []).filter(campo => campo.guardado !== false);
      const tomas = (formulario.tomas || []).filter(toma => toma.guardado !== false);
      return Object.assign({}, formulario, { campos, tomas });
    });
    return base;
  }

  function armarPaquete(datos) {
    const captura = quitarEdicion(datos.captura || {});
    const presentes = new Set((captura.formularios || []).map(formulario => formulario.nombre));
    const parcial = SECCIONES.some(nombre => !presentes.has(nombre));
    return {
      protocolo: datos.protocolo,
      participante: datos.participante,
      visita: datos.visita,
      visita_id: datos.visita_id,
      fecha: datos.fecha || null,
      basal: datos.basal === true,
      observado_en: datos.observado_en,
      parcial,
      captura
    };
  }

  function medicionesDeFormularios(forms) {
    const formularios = [];
    for (const formulario of forms || []) {
      const titulo = String(formulario.title || formulario.nombre || '');
      const campos = [];
      const caminar = lista => {
        for (const campo of lista || []) {
          if (Array.isArray(campo.fields)) caminar(campo.fields);
          if (campo.value == null || campo.value === '') continue;
          campos.push({
            id: String(campo.id || ''),
            etiqueta: String(campo.label || campo.etiqueta || ''),
            unidad: campo.unit || campo.unidad || null,
            valor: campo.value,
            guardado: true
          });
        }
      };
      caminar(formulario.fields || formulario.campos || []);
      if (campos.length) formularios.push({ nombre: titulo, campos, tomas: formulario.tomas || [] });
    }
    return { formularios };
  }

  function planDeLectura(forms) {
    const lectura = medicionesDeFormularios(forms);
    const hay = lectura.formularios.length > 0;
    return { via: hay ? 'api' : 'pestana_inactiva', pestanaActiva: false, captura: lectura };
  }

  async function abrirSinInterrumpir(chrome, pestañaActiva, url) {
    const creada = await chrome.tabs.create({ url, active: false });
    if (creada.id === pestañaActiva) throw Error('la lectura no puede usar la pestaña del médico');
    return creada.id;
  }

  return { armarPaquete, medicionesDeFormularios, planDeLectura, abrirSinInterrumpir, SECCIONES };
});
