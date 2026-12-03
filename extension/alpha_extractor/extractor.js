(function () {

  const FORM_NAMES = [
    'Proceso de toma del consentimiento informado',
    'Criterios de elegibilidad',
    'Cuestionarios',
    'Demografía',
    'Antecedentes pre-especificados',
    'Antecedentes médicos',
    'Uso de sustancias',
    'Medicación de interés',
    'Medicación Concomitante',
    'Signos vitales',
    'Datos Antropométricos',
    'Examen físico completo',
    'Electrocardiograma',
    'Laboratorio',
    'Eventos Adversos'
  ];

  const AUDITOR_RULES = {
    temporal: [
      'procedimientos_con_horarios_superpuestos',
      'horarios_duplicados',
      'secuencia_cronologica_imposible',
      'procedimiento_anterior_al_consentimiento'
    ],
    coherencia: [
      'estructurado_versus_evolucion_libre',
      'conteo_de_tomas_distinto_al_narrado',
      'procedimiento_registrado_ausente_en_narracion',
      'horario_estructurado_distinto_del_narrativo'
    ],
    documental: [
      'procedimiento_sin_documentacion',
      'archivo_sin_validar',
      'firma_o_fecha_faltante',
      'trazabilidad_incompleta'
    ]
  };

  const UNITS = /^(mmhg|lpm|kg|cm|mg\/dl|°c|ºc|%|bpm)$/i;
  const VITAL_ORDER = ['hora', 'pa sistolica', 'pa diastolica', 'fc'];

  function clean(value) {
    return String(value || '').replace(/\s+/g, ' ').replace(/\*/g, '').trim().slice(0, 140);
  }

  function plain(value) {
    return String(value || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/\s+/g, ' ').trim();
  }

  function textOf(el) {
    if (!el) return '';
    if (typeof el.value === 'string' && el.value.trim()) return el.value;
    return el.innerText || el.textContent || '';
  }

  function hash(text) {
    let h = 5381;
    const s = String(text);
    for (let i = 0; i < s.length; i++) h = ((h << 5) + h + s.charCodeAt(i)) >>> 0;
    return h.toString(16);
  }

  function visible(el) {
    if (!el || el.nodeType !== 1) return false;
    let node = el;
    const seen = new Set();
    while (node && !seen.has(node)) {
      seen.add(node);
      if (node.nodeType === 1) {
        if (node.hasAttribute && node.hasAttribute('hidden')) return false;
        if (node.style && node.style.display === 'none') return false;
      }
      if (node.parentElement) node = node.parentElement;
      else if (node.getRootNode && node.getRootNode().host) node = node.getRootNode().host;
      else break;
    }
    const style = getComputedStyle(el);
    if (style.display === 'none' || style.visibility === 'hidden') return false;
    const rect = el.getBoundingClientRect();
    return rect.width > 0 && rect.height > 0;
  }

  function queryAll(selector, root) {
    const start = root || document;
    const found = [];
    const visit = node => {
      if (!node || !node.querySelectorAll) return;
      found.push(...node.querySelectorAll(selector));
      const hosts = node.querySelectorAll ? node.querySelectorAll('*') : [];
      hosts.forEach(host => {
        if (host.shadowRoot) visit(host.shadowRoot);
      });
    };
    visit(start);
    return found;
  }

  function pathOf(el) {
    const parts = [];
    let node = el;
    while (node && node.nodeType === 1 && parts.length < 6 && node !== document.body) {
      let token = node.tagName.toLowerCase();
      if (node.id) {
        parts.unshift(token + '#' + node.id);
        break;
      }
      const classes = [...node.classList].filter(name => !/(active|selected|focus|error|ng-)/i.test(name)).slice(0, 2);
      if (classes.length) token += '.' + classes.join('.');
      const parent = node.parentElement;
      if (parent) {
        const same = [...parent.children].filter(child => child.tagName === node.tagName);
        if (same.length > 1) token += ':nth-of-type(' + (same.indexOf(node) + 1) + ')';
      }
      parts.unshift(token);
      node = parent;
    }
    return parts.join(' > ');
  }

  function menuItems() {
    return queryAll('button,a,[role="button"],[role="tab"],[role="menuitem"]').filter(visible);
  }

  function itemText(el) {
    return clean(el.innerText || el.textContent || el.getAttribute('aria-label') || '');
  }

  function activeName() {
    const items = menuItems().filter(el => FORM_NAMES.some(name => itemText(el).toLowerCase() === name.toLowerCase()));
    const active = items.find(el => /active|selected|primary|current/i.test(String(el.className) + ' ' + (el.getAttribute('aria-current') || '') + ' ' + (el.getAttribute('aria-selected') || '')));
    return active ? itemText(active) : 'Formulario visible';
  }

  function isEvolutionPanel(el) {
    const width = window.innerWidth || document.documentElement.clientWidth || 0;
    if (!width || !el) return false;
    const rect = el.getBoundingClientRect();
    if (rect.left < width * 0.62) return false;
    const editable = el.tagName === 'TEXTAREA' || el.getAttribute('contenteditable') === 'true' || el.getAttribute('role') === 'textbox';
    if (!editable) return false;
    return String(textOf(el)).trim().length >= 30;
  }

  function inWorkArea(el) {
    const rect = el.getBoundingClientRect();
    const width = window.innerWidth || document.documentElement.clientWidth || 0;
    if (!width) return true;
    return rect.left >= width * 0.12 && rect.left < width * 0.88;
  }

  function labelFor(el, textNodes) {
    const ownText = node => {
      const copy = node.cloneNode(true);
      copy.querySelectorAll('input,select,textarea,button').forEach(child => child.remove());
      return clean(copy.textContent);
    };
    if (el.id) {
      const explicit = queryAll('label').find(label => label.htmlFor === el.id);
      if (explicit) return ownText(explicit);
    }
    const wrap = el.closest && el.closest('label');
    if (wrap) return ownText(wrap);
    const aria = el.getAttribute('aria-label') || el.getAttribute('title');
    if (aria) return clean(aria);
    const labelledBy = (el.getAttribute('aria-labelledby') || '').split(/\s+/).filter(Boolean);
    if (labelledBy.length) {
      const text = labelledBy.map(id => {
        const node = document.getElementById(id);
        return node ? node.textContent : '';
      }).filter(Boolean).join(' ');
      if (text) return clean(text);
    }
    const previous = el.previousElementSibling;
    if (previous && /label/i.test(previous.className + previous.tagName)) return clean(previous.textContent);
    const rect = el.getBoundingClientRect();
    const near = textNodes
      .map(node => ({
        text: node.text,
        dy: Math.abs(rect.top - node.rect.bottom),
        dx: Math.abs(rect.left - node.rect.left)
      }))
      .filter(node => node.dy < 70 && node.dx < 180)
      .sort((a, b) => a.dy - b.dy || a.dx - b.dx);
    if (near[0]) return near[0].text;
    const placeholder = el.getAttribute('placeholder') || '';
    if (placeholder && placeholder.toLowerCase() !== 'placeholder') return clean(placeholder);
    return '';
  }

  function conditionalEvidence(el) {
    const names = ['data-depends', 'data-depende', 'data-show-if', 'data-visible-if', 'data-condition', 'aria-controls'];
    const evidence = {};
    names.forEach(name => {
      const value = el.getAttribute && el.getAttribute(name);
      if (value) evidence[name] = clean(value);
    });
    const container = el.closest && el.closest('[data-depends],[data-depende],[data-show-if],[data-visible-if],[data-condition]');
    if (container && container !== el) {
      names.forEach(name => {
        const value = container.getAttribute(name);
        if (value && !evidence[name]) evidence['contenedor.' + name] = clean(value);
      });
    }
    return Object.keys(evidence).length ? evidence : null;
  }

  function controlType(el) {
    if (el.tagName === 'INPUT') return el.getAttribute('type') || 'text';
    const role = el.getAttribute('role');
    if (role) return role;
    return el.tagName.toLowerCase();
  }

  function isSkippable(el) {
    const type = (el.getAttribute && el.getAttribute('type')) || '';
    return ['hidden', 'password', 'submit', 'button', 'reset', 'image'].includes(type);
  }

  function capture(name) {
    const controls = queryAll('input,select,textarea,[role="radio"],[role="checkbox"],[role="combobox"],[role="textbox"]')
      .filter(el => visible(el) && !isSkippable(el) && !isEvolutionPanel(el));
    const central = controls.filter(inWorkArea);
    const fields = central.length ? central : controls;
    const textNodes = queryAll('label,.form-label,[class*="label"],legend,th')
      .filter(visible)
      .map(el => ({ text: clean(el.textContent), rect: el.getBoundingClientRect(), hostsControl: !!el.querySelector('input,select,textarea') }))
      .filter(node => node.text && node.text.length <= 140 && !node.hostsControl);
    const headings = queryAll('h1,h2,h3,h4,h5,h6,legend,[role="heading"],.card-title,.section-title')
      .filter(visible)
      .map(el => ({ text: clean(el.textContent), top: el.getBoundingClientRect().top }))
      .filter(node => node.text && node.text.length < 120);
    const unitNodes = queryAll('small,span,.input-group-text,.unit')
      .filter(visible)
      .map(el => ({ text: clean(el.textContent), rect: el.getBoundingClientRect() }))
      .filter(node => node.text && node.text.length <= 16);

    const seen = new Set();
    const campos = [];
    fields.forEach(el => {
      const selector = pathOf(el);
      const type = controlType(el);
      let label = labelFor(el, textNodes);
      const rect = el.getBoundingClientRect();
      const heading = headings.filter(item => item.top <= rect.top + 2).sort((a, b) => b.top - a.top)[0];
      const section = el.closest && el.closest('fieldset,[role="group"],.card,.panel,.form-section,section,tr');
      let sectionTitle = '';
      if (section) {
        const titleNode = section.querySelector('legend,h1,h2,h3,h4,h5,.card-title,.section-title');
        sectionTitle = clean(titleNode && titleNode.textContent);
      }
      const group = sectionTitle || (heading && heading.text) || 'Sin grupo detectado';
      const selectOptions = el.tagName === 'SELECT'
        ? [...el.options].map(option => clean(option.textContent)).filter(Boolean).slice(0, 100)
        : undefined;
      const unit = unitNodes.find(node => UNITS.test(node.text) && Math.abs(node.rect.top - rect.top) < 28 && node.rect.left >= rect.right - 5 && node.rect.left < rect.right + 150);
      if (!label && el.tagName === 'SELECT' && el.options && el.options[0]) {
        const head = plain(el.options[0].textContent);
        if (head === 'mes') label = 'Mes';
        if (head === 'dia') label = 'Día';
        if (head === 'ano' || head === 'año') label = 'Año';
      }
      const reading = readControl(el);
      const row = el.closest && el.closest('tr');
      const table = row && row.closest('table');
      const headers = table
        ? [...table.querySelectorAll('thead th,thead td')].map(cell => clean(cell.textContent)).filter(Boolean)
        : [];
      const repeatAncestor = el.closest && el.closest('[class*="repeat"],[class*="repeater"],[class*="array"],[data-row]');
      const required = !!(el.required || el.getAttribute('aria-required') === 'true' || (el.closest && el.closest('.form-group,.mb-3,.form-field') && el.closest('.form-group,.mb-3,.form-field').querySelector('.required,[class*="required"]')));
      const structuralName = el.getAttribute('name') || el.id || '';
      const id = 'sf_' + hash([name, type, structuralName, selector, label, group].join('|'));
      if (seen.has(id)) return;
      seen.add(id);
      const dependency = conditionalEvidence(el);
      const explicitLabel = !!(el.id || el.getAttribute('aria-label') || el.getAttribute('aria-labelledby') || (el.closest && el.closest('label')));
      campos.push({
        id,
        etiqueta: label || 'Sin etiqueta detectada',
        grupo: group,
        tipo: type,
        unidad: unit ? unit.text : null,
        valor: reading.valor,
        valorCapturado: reading.capturado,
        guardado: guardadoDe(el, reading),
        obligatorio: required,
        opciones: selectOptions,
        atributos: {
          multiple: !!el.multiple,
          step: el.getAttribute('step'),
          min: el.getAttribute('min'),
          max: el.getAttribute('max'),
          accept: el.getAttribute('accept')
        },
        repetible: !!(row || repeatAncestor),
        tabla: table ? { encabezados: headers, selector: pathOf(table) } : null,
        parteFecha: el.tagName === 'SELECT' && /día|dia|mes|año|ano/i.test(label),
        requiereHora: /hora|time/i.test(label),
        selectorEstructural: selector,
        referenciaEstructural: structuralName || null,
        confianzaEtiqueta: label ? (explicitLabel ? 'alta' : 'media') : 'baja'
      });
      if (dependency) campos[campos.length - 1].dependenciaCondicional = dependency;
    });

    const tables = queryAll('table').filter(table => visible(table) && inWorkArea(table)).map(table => {
      const parent = table.parentElement;
      const actions = parent
        ? [...parent.querySelectorAll('button,[role="button"]')].filter(visible).map(itemText).filter(Boolean)
        : [];
      return {
        encabezados: [...table.querySelectorAll('thead th,thead td')].map(cell => clean(cell.textContent)).filter(Boolean),
        filasVisibles: table.querySelectorAll('tbody tr').length,
        selector: pathOf(table),
        accionesCercanas: [...new Set(actions)].slice(0, 20)
      };
    });

    const files = queryAll('input[type="file"]').filter(el => visible(el) && (inWorkArea(el) || !central.length)).map(el => ({
      tipo: 'archivo',
      multiple: !!el.multiple,
      acepta: el.getAttribute('accept'),
      selector: pathOf(el),
      etiqueta: labelFor(el, textNodes) || 'Sin etiqueta detectada'
    }));

    const validation = queryAll('input[type="checkbox"],[role="checkbox"]').filter(el => visible(el)).map(el => {
      const etiqueta = labelFor(el, textNodes) || 'Sin etiqueta detectada';
      const contextNode = el.closest && el.closest('.form-group,.form-check,.form-field,td,label');
      const contexto = clean(contextNode && contextNode.textContent);
      return { etiqueta, contexto, selector: pathOf(el), el };
    }).filter(item => /valid|verific|revis|aprob/i.test(item.etiqueta + ' ' + item.contexto)).map(item => ({
      id: 'val_' + hash(item.selector + '|' + item.etiqueta),
      etiqueta: item.etiqueta,
      contexto: item.contexto.slice(0, 180),
      selector: item.selector,
      estado: item.el.matches('[role="checkbox"]')
        ? (item.el.getAttribute('aria-checked') === 'true' ? 'tildado' : 'destildado')
        : (item.el.checked ? 'tildado' : 'destildado'),
      trazabilidad: 'por_informe'
    }));

    const actions = [...new Set(queryAll('button,[role="button"],a').filter(el => visible(el) && inWorkArea(el)).map(itemText))]
      .filter(text => /^(agregar|añadir|nuevo|nueva|sí|si|no|editar|eliminar|quitar|validar|adjuntar|cargar)/i.test(text));

    const groups = [...new Set(campos.map(field => field.grupo).filter(group => group !== 'Sin grupo detectado'))];
    const byGroup = {};
    campos.forEach(field => {
      if (!byGroup[field.grupo]) byGroup[field.grupo] = [];
      byGroup[field.grupo].push(field.etiqueta);
    });
    const duplicates = {};
    campos.forEach(field => {
      if (!duplicates[field.etiqueta]) duplicates[field.etiqueta] = [];
      duplicates[field.etiqueta].push(field.id);
    });
    const duplicateLabels = Object.entries(duplicates)
      .filter(([label, ids]) => label !== 'Sin etiqueta detectada' && ids.length > 1)
      .map(([etiqueta, ids]) => ({ etiqueta, ids }));
    const unlabeled = campos.filter(field => field.confianzaEtiqueta === 'baja').map(field => field.id);
    const warnings = [];
    if (unlabeled.length) warnings.push({ tipo: 'campos_sin_etiqueta', cantidad: unlabeled.length, ids: unlabeled });
    const repeats = classifyRepeats(campos);
    const unexplained = duplicateLabels.filter(item => item.ids.some(id => !repeats.explained.has(id)));
    if (unexplained.length) warnings.push({ tipo: 'etiquetas_mal_asociadas', cantidad: unexplained.length, detalle: unexplained });
    warnings.push(...repeats.warnings);
    if (campos.some(field => field.repetible && field.repeticion !== 'legitima') && !tables.length) {
      warnings.push({ tipo: 'posible_repetidor_sin_tabla', detalle: 'Hay controles en filas o contenedores repetibles sin una tabla HTML visible.' });
    }
    const binaries = queryAll('button,[role="button"]').filter(el => visible(el) && inWorkArea(el) && /^(si|no)$/i.test(plain(itemText(el)))).map(el => ({
      etiqueta: itemText(el),
      seleccionado: el.getAttribute('aria-pressed') === 'true' || /\b(active|selected)\b/i.test(String(el.className))
    }));
    const chosen = binaries.filter(item => item.seleccionado);
    const sectionState = campos.length
      ? 'con_campos'
      : (actions.some(action => /agregar|añadir|nuevo|nueva/i.test(action)) ? 'sin_registros_visibles' : 'sin_campos_visibles');

    return {
      nombre: name,
      campos,
      grupos: groups,
      camposPorGrupo: Object.entries(byGroup).map(([grupo, etiquetas]) => ({ grupo, cantidadCampos: etiquetas.length, etiquetas })),
      tablas: tables,
      archivos: files,
      controlesValidacion: validation,
      acciones: actions,
      estadoSeccion: sectionState,
      lectura: sectionState === 'sin_registros_visibles' ? 'No hay registros ni controles de datos visibles. No se pulsó Agregar.' : null,
      respuestaSiNo: chosen.length === 1 ? chosen[0].etiqueta : null,
      tomas: repeats.tomas,
      relaciones: {
        dependencias: campos.filter(field => field.dependenciaCondicional).map(field => ({
          id: field.id,
          evidencia: field.dependenciaCondicional
        }))
      },
      calidad: {
        totalCampos: campos.length,
        sinEtiqueta: unlabeled.length,
        etiquetasRepetidas: unexplained.length,
        advertencias: warnings
      },
      diagnostico: {
        controlesVisibles: controls.length,
        controlesEnZonaDeTrabajo: central.length,
        nota: 'Se leen valores visibles de los controles. No se pulsa Guardar, Agregar ni Si/No.'
      }
    };
  }

  function readControl(el) {
    if (!el) return { valor: null, capturado: false };
    if (el.type === 'file') {
      const names = el.files ? [...el.files].map(file => file.name).filter(Boolean) : [];
      return { valor: names.length ? names : null, capturado: true };
    }
    if (el.type === 'checkbox' || el.getAttribute('role') === 'checkbox') {
      const on = el.getAttribute('role') === 'checkbox' ? el.getAttribute('aria-checked') === 'true' : !!el.checked;
      return { valor: on, capturado: true };
    }
    if (el.type === 'radio' || el.getAttribute('role') === 'radio') {
      const on = el.getAttribute('role') === 'radio' ? el.getAttribute('aria-checked') === 'true' : !!el.checked;
      return { valor: on, capturado: true };
    }
    if (el.tagName === 'SELECT') {
      const option = el.options && el.selectedIndex >= 0 ? el.options[el.selectedIndex] : null;
      const text = clean(option && option.textContent);
      const empty = !option || option.value === '' || /^(mes|dia|año|ano|seleccione|seleccionar|-)$/i.test(plain(text));
      return { valor: empty ? null : text, capturado: true };
    }
    if (typeof el.value === 'string') {
      const text = el.value.replace(/\s+/g, ' ').trim();
      return { valor: text || null, capturado: true, guardado: el.value === el.defaultValue };
    }
    return { valor: null, capturado: false, guardado: false };
  }

  function guardadoDe(el, reading) {
    if (el.tagName === 'SELECT') {
      const option = el.options && el.selectedIndex >= 0 ? el.options[el.selectedIndex] : null;
      return !option || option.defaultSelected === true;
    }
    if (el.type === 'checkbox' || el.type === 'radio') return el.checked === el.defaultChecked;
    if (typeof reading.guardado === 'boolean') return reading.guardado;
    return true;
  }

  function classifyRepeats(campos) {
    const explained = new Set();
    const tomas = [];
    let current = null;
    campos.forEach(field => {
      const key = plain(field.etiqueta);
      if (!VITAL_ORDER.includes(key)) return;
      if (key === 'hora') {
        if (current) tomas.push(current);
        current = { campos: {} };
      }
      if (!current) current = { campos: {} };
      if (!current.campos[key]) {
        current.campos[key] = field.id;
        field.repetible = true;
        field.repeticion = 'legitima';
        field.toma = tomas.length + 1;
        explained.add(field.id);
      }
    });
    if (current) tomas.push(current);
    const complete = tomas.filter(toma => VITAL_ORDER.every(key => toma.campos[key]));
    return {
      explained,
      tomas: complete.map((toma, index) => {
        const byId = Object.fromEntries(campos.map(field => [field.id, field]));
        return {
          numero: index + 1,
          hora: byId[toma.campos.hora] ? byId[toma.campos.hora].valor : null,
          sistolica: byId[toma.campos['pa sistolica']] ? byId[toma.campos['pa sistolica']].valor : null,
          diastolica: byId[toma.campos['pa diastolica']] ? byId[toma.campos['pa diastolica']].valor : null,
          fc: byId[toma.campos.fc] ? byId[toma.campos.fc].valor : null,
          guardado: VITAL_ORDER.every(key => byId[toma.campos[key]] && byId[toma.campos[key]].guardado !== false),
          ids: VITAL_ORDER.map(key => toma.campos[key])
        };
      }),
      warnings: []
    };
  }

  function finding(regla, severidad, mensaje, evidencia) {
    return {
      id: 'h_' + hash(regla + '|' + mensaje + '|' + JSON.stringify(evidencia || {})),
      regla,
      severidad,
      mensaje,
      evidencia: evidencia || {},
      trazabilidad: 'hallazgo'
    };
  }

  function timeParts(value) {
    const match = String(value || '').match(/(\d{1,2}):(\d{2})/);
    if (!match) return null;
    const hour = Number(match[1]);
    const minute = Number(match[2]);
    if (hour > 23 || minute > 59) return null;
    return { hour, minute, text: String(hour).padStart(2, '0') + ':' + match[2] };
  }

  function dateFromParts(monthName, day, year) {
    const months = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
    const month = months.indexOf(plain(monthName).slice(0, 3));
    const d = Number(day);
    const y = Number(year);
    if (month < 0 || !d || !y) return null;
    return { year: y, month, day: d, iso: y + '-' + String(month + 1).padStart(2, '0') + '-' + String(d).padStart(2, '0') };
  }

  function stamp(date, time) {
    if (!date || !time) return null;
    return new Date(date.year, date.month, date.day, time.hour, time.minute, 0, 0).getTime();
  }

  function consentParts(form) {
    const months = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
    let month = null;
    let day = null;
    let year = null;
    form.campos.forEach(field => {
      const value = field.valor == null ? '' : String(field.valor).trim();
      const label = plain(field.etiqueta);
      if (!value) return;
      if (label === 'mes' || months.includes(plain(value).slice(0, 3))) month = value;
      else if (label === 'ano' || /^(19|20)\d{2}$/.test(value)) year = value;
      else if (label === 'dia' || (/^\d{1,2}$/.test(value) && Number(value) >= 1 && Number(value) <= 31 && /fecha|dia/.test(label))) day = value;
    });
    return { month, day, year };
  }

  function consentClock(forms) {
    const form = forms.find(item => /consentimiento/i.test(item.nombre));
    if (!form) return { capturado: false, motivo: 'La sección de consentimiento no está en esta captura.' };
    const parts = consentParts(form);
    const date = dateFromParts(parts.month, parts.day, parts.year);
    const start = timeParts((form.campos.find(field => /horario de inicio/i.test(field.etiqueta)) || {}).valor);
    const end = timeParts((form.campos.find(field => /horario de fin/i.test(field.etiqueta)) || {}).valor);
    if (!date || !end) {
      return { capturado: false, motivo: 'Falta la fecha o el horario de fin del consentimiento; no se compara la secuencia.', fecha: date, inicio: start, fin: end };
    }
    return { capturado: true, fecha: date, inicio: start, fin: end, finMs: stamp(date, end), inicioMs: start ? stamp(date, start) : null };
  }

  function procedureEvents(forms) {
    const events = [];
    forms.forEach(form => {
      if (/signos vitales/i.test(form.nombre)) {
        (form.tomas || []).forEach(toma => {
          const time = timeParts(toma.hora);
          events.push({ formulario: form.nombre, nombre: 'Toma ' + toma.numero + ' de signos vitales', hora: time, fechaPropia: false, ids: toma.ids });
        });
        return;
      }
      form.campos.forEach(field => {
        const time = timeParts(field.valor);
        if (!time || !/hora|horario/i.test(field.etiqueta)) return;
        events.push({ formulario: form.nombre, nombre: field.etiqueta, hora: time, fechaPropia: false, ids: [field.id] });
      });
    });
    return events;
  }

  function captureEvolution() {
    const width = window.innerWidth || document.documentElement.clientWidth || 0;
    const found = [];
    const push = (el, text) => {
      const cleanText = String(text || '').replace(/\s+/g, ' ').trim();
      if (cleanText.length < 40) return;
      const rect = el.getBoundingClientRect();
      if (width && rect.left < width * 0.55) return;
      found.push({ texto: cleanText.slice(0, 8000), selector: pathOf(el), largo: cleanText.length });
    };
    queryAll('textarea,[contenteditable="true"],[role="textbox"]').forEach(el => {
      if (!visible(el)) return;
      push(el, textOf(el));
    });
    queryAll('div,article,section,p').forEach(el => {
      if (!visible(el)) return;
      const text = el.innerText || el.textContent || '';
      if (text.length < 80 || text.length > 12000) return;
      const child = [...el.children].some(node => (node.innerText || node.textContent || '').trim().length > text.trim().length * 0.85);
      if (child) return;
      push(el, text);
    });
    found.sort((a, b) => b.largo - a.largo);
    if (!found.length) {
      return { capturado: false, texto: null, motivo: 'No se encontró la nota de Evolución del Participante en la columna derecha.' };
    }
    const best = found[0];
    const firmado = /firmado por\s*:?\s*([^.\n]+)/i.exec(best.texto);
    return {
      capturado: true,
      texto: best.texto,
      selector: best.selector,
      firma: firmado ? clean(firmado[1]) : null,
      motivo: null
    };
  }

  function runAudits(forms, evolution) {
    const temporal = [];
    const coherencia = [];
    const documental = [];
    const consent = consentClock(forms);
    const events = procedureEvents(forms);

    if (!consent.capturado) {
      temporal.push(finding('procedimiento_anterior_al_consentimiento', 'no_evaluable', consent.motivo, { consentimiento: consent.motivo }));
    } else {
      if (consent.inicio && consent.finMs < consent.inicioMs) {
        temporal.push(finding('secuencia_cronologica_imposible', 'error', 'El fin del consentimiento es anterior a su inicio.', {
          inicio: consent.inicio.text, fin: consent.fin.text
        }));
      }
      events.forEach(event => {
        if (!event.hora) {
          temporal.push(finding('secuencia_cronologica_imposible', 'no_evaluable', 'El procedimiento no tiene un horario interpretable.', { formulario: event.formulario, nombre: event.nombre }));
          return;
        }
        const at = stamp(consent.fecha, event.hora);
        if (at < consent.finMs) {
          temporal.push(finding('procedimiento_anterior_al_consentimiento', 'revision', event.nombre + ' figura antes del fin del consentimiento, comparando solo la hora porque el procedimiento no tiene fecha propia.', {
            formulario: event.formulario, hora: event.hora.text, finConsentimiento: consent.fin.text, ids: event.ids
          }));
        }
      });
    }

    const points = events.filter(event => event.hora).map(event => ({ ...event, key: event.hora.text }));
    const seen = {};
    points.forEach(event => {
      if (!seen[event.key]) seen[event.key] = [];
      seen[event.key].push(event.nombre + ' (' + event.formulario + ')');
    });
    Object.entries(seen).forEach(([hour, names]) => {
      const distinct = [...new Set(names)];
      if (distinct.length > 1) {
        temporal.push(finding('horarios_duplicados', 'revision', 'Hay procedimientos distintos con el mismo horario.', { hora: hour, procedimientos: distinct }));
      }
    });
    const ranges = [];
    if (consent.capturado && consent.inicio && consent.fin) {
      ranges.push({ nombre: 'Consentimiento', inicio: consent.inicioMs, fin: consent.finMs });
    }
    for (let i = 0; i < ranges.length; i++) {
      for (let j = i + 1; j < ranges.length; j++) {
        const a = ranges[i];
        const b = ranges[j];
        if (a.inicio < b.fin && b.inicio < a.fin) {
          temporal.push(finding('procedimientos_con_horarios_superpuestos', 'error', a.nombre + ' se superpone con ' + b.nombre, { a: a.nombre, b: b.nombre }));
        }
      }
    }
    if (ranges.length < 2) {
      temporal.push(finding('procedimientos_con_horarios_superpuestos', 'no_evaluable', 'Solo el consentimiento tiene inicio y fin. Un horario suelto no alcanza para afirmar una superposición.', {}));
    }

    if (!evolution.capturado) {
      coherencia.push(finding('estructurado_versus_evolucion_libre', 'no_evaluable', evolution.motivo, {}));
    } else {
      const text = plain(evolution.texto);
      const vitals = forms.find(form => /signos vitales/i.test(form.nombre));
      const takes = vitals && vitals.tomas ? vitals.tomas.length : 0;
      const narrated = (evolution.texto.match(/\b(?:[6-9]\d|1\d{2})\s*\/\s*(?:[4-9]\d|1\d{2})\b/g) || []).length
      if (takes && narrated && takes !== narrated) {
        coherencia.push(finding('conteo_de_tomas_distinto_al_narrado', 'revision', 'Las tomas estructuradas y las tensiones mencionadas en la evolución no coinciden.', {
          estructuradas: takes, narradas: narrated
        }));
      }
      forms.forEach(form => {
        const hasValue = form.campos.some(field => field.valor !== null && field.valor !== false && field.valor !== '');
        if (!hasValue) return;
        const token = plain(form.nombre).split(' ')[0];
        if (token && !text.includes(token)) {
          coherencia.push(finding('procedimiento_registrado_ausente_en_narracion', 'revision', form.nombre + ' tiene valores y su nombre no aparece en la evolución.', {
            formulario: form.nombre
          }));
        }
      });
      const structuredTimes = points.map(event => event.hora.text);
      const narrativeTimes = [...evolution.texto.matchAll(/\b(\d{1,2}:\d{2})\b/g)].map(match => timeParts(match[1])).filter(Boolean).map(item => item.text);
      structuredTimes.forEach(hour => {
        if (narrativeTimes.length && !narrativeTimes.includes(hour)) {
          coherencia.push(finding('horario_estructurado_distinto_del_narrativo', 'revision', 'El horario ' + hour + ' está en el formulario y no en la evolución.', { hora: hour }));
        }
      });
    }

    const consentForm = forms.find(item => /consentimiento/i.test(item.nombre));
    if (!consentForm) {
      documental.push(finding('firma_o_fecha_faltante', 'no_evaluable', 'El consentimiento no está en esta captura.', {}));
    } else {
      const parts = consentParts(consentForm);
      if (!parts.month || !parts.day || !parts.year) {
        documental.push(finding('firma_o_fecha_faltante', 'no_evaluable', 'La fecha del consentimiento no está completa.', parts));
      }
      if (evolution.capturado && !evolution.firma) {
        documental.push(finding('firma_o_fecha_faltante', 'revision', 'La evolución visible no muestra la línea Firmado por.', { selector: evolution.selector }));
      }
    }
    forms.forEach(form => {
      (form.controlesValidacion || []).forEach(control => {
        if (control.estado === 'destildado') {
          documental.push(finding('archivo_sin_validar', 'revision', 'Hay un archivo marcado como no validado en ' + form.nombre + '.', {
            formulario: form.nombre, id: control.id, selector: control.selector
          }));
        }
      });
      if (form.estadoSeccion === 'sin_registros_visibles') {
        documental.push(finding('procedimiento_sin_documentacion', 'no_evaluable', form.nombre + ' no muestra registros. No se abrió Agregar, así que no se puede afirmar que falte documentación.', {
          formulario: form.nombre
        }));
      }
    });

    const informes = [];
    forms.forEach(form => {
      (form.controlesValidacion || []).forEach(control => {
        const reviewField = form.campos.find(field => /revis|validac|fecha del informe|fecha de carga/i.test(field.etiqueta) && field.valor);
        const review = reviewField ? new Date(reviewField.valor) : null;
        const reviewOk = review && !Number.isNaN(review.getTime());
        const days = reviewOk ? Math.floor((Date.now() - review.getTime()) / 86400000) : null;
        const validated = control.estado === 'tildado';
        let efecto = 'sin_alerta';
        let motivo = 'Archivo validado tildado.';
        if (!validated) {
          efecto = 'seguimiento_medico';
          motivo = 'Archivo validado destildado.';
          if (days == null) motivo += ' No hay fecha de revisión: no se aplica la alerta de 7 días.';
          else if (days >= 7) {
            efecto = 'alertar_medico_y_study_coordinators';
            motivo = 'Archivo sin validar y ' + days + ' días desde la fecha de revisión.';
          }
        }
        informes.push({
          formulario: form.nombre,
          id: control.id,
          estado: control.estado,
          trazabilidad: 'por_informe',
          selector: control.selector,
          fechaRevision: reviewOk ? reviewField.valor : null,
          diasSinRevision: days,
          efecto,
          motivo
        });
      });
    });

    return {
      auditores: {
        alcance: 'individual',
        temporal: { estado: 'ejecutado', reglas: AUDITOR_RULES.temporal, hallazgos: temporal },
        coherencia: { estado: evolution.capturado ? 'ejecutado' : 'no_capturado', reglas: AUDITOR_RULES.coherencia, hallazgos: coherencia },
        documental: { estado: 'ejecutado', reglas: AUDITOR_RULES.documental, hallazgos: documental }
      },
      radarLaboratorio: {
        estado: 'ejecutado',
        reglas: [
          { codigo: 'validado_tildado', efecto: 'sin_alerta' },
          { codigo: 'validado_destildado', efecto: 'seguimiento_medico' },
          { codigo: 'sin_revision_7_dias', efecto: 'alertar_medico_y_study_coordinators' }
        ],
        informes
      }
    };
  }

  function contract() {
    return {
      auditores: {
        alcance: 'individual',
        temporal: { estado: 'no_ejecutado', reglas: AUDITOR_RULES.temporal, hallazgos: [], requiereValoresClinicos: true },
        coherencia: { estado: 'no_ejecutado', reglas: AUDITOR_RULES.coherencia, hallazgos: [], requiereEvolucionLibre: true },
        documental: { estado: 'no_ejecutado', reglas: AUDITOR_RULES.documental, hallazgos: [] }
      },
      radarLaboratorio: {
        estado: 'reglas_preparadas',
        reglas: [
          { codigo: 'validado_tildado', efecto: 'sin_alerta' },
          { codigo: 'validado_destildado', efecto: 'seguimiento_medico' },
          { codigo: 'sin_revision_7_dias', efecto: 'alertar_medico_y_study_coordinators' }
        ],
        informes: []
      }
    };
  }

  function emptyResult(note, extra) {
    const base = contract();
    const payload = Object.assign({
      ok: true,
      version: '0.8.3',
      formularios: extra.formularios || [],
      resumen: {
        formularios: (extra.formularios || []).length,
        totalCampos: (extra.formularios || []).reduce((n, form) => n + form.campos.length, 0),
        calidad: { conAdvertencias: (extra.formularios || []).filter(form => form.calidad.advertencias.length).length }
      },
      nota: note,
      diagnostico: extra.diagnostico || {}
    }, base);
    const forms = extra.formularios || [];
    base.radarLaboratorio.informes = forms.flatMap(form => (form.controlesValidacion || []).map(control => ({
      formulario: form.nombre,
      id: control.id,
      estado: control.estado,
      trazabilidad: control.trazabilidad,
      selector: control.selector
    })));
    return payload;
  }

  function finish(note, extra) {
    const payload = emptyResult(note, extra);
    const evolution = captureEvolution();
    const audit = runAudits(payload.formularios, evolution);
    payload.version = '0.8.3';
    payload.evolucionLibre = evolution;
    payload.auditores = audit.auditores;
    payload.radarLaboratorio = audit.radarLaboratorio;
    return payload;
  }

  function formSignature() {
    return queryAll('input,select,textarea')
      .filter(el => visible(el) && !isSkippable(el))
      .map(el => (el.getAttribute('name') || el.id || el.tagName) + ':' + pathOf(el))
      .join('|');
  }

  async function waitForForm(before) {
    const started = Date.now();
    let last = '';
    let stable = 0;
    while (Date.now() - started < 1600) {
      const signature = formSignature();
      if (signature === last) stable += 1;
      else stable = 0;
      last = signature;
      if (stable >= 2 && signature !== before) return;
      await new Promise(resolve => setTimeout(resolve, 120));
    }
  }

  async function extract(scanAll) {
    if (globalThis.__SF_BUSY__) {
      return { ok: false, etapa: 'concurrencia', error: 'Ya hay una captura en curso en esta página.' };
    }
    globalThis.__SF_BUSY__ = true;
    try {
      if (!document.body) {
        return { ok: false, etapa: 'contexto', error: 'El frame no tiene documento cargado.', diagnostico: { url: location.href } };
      }
      if (/identity\.alpha-cr\.com\.ar|\/connect\/checksession/i.test(location.href)) {
        return { ok: false, etapa: 'contexto', error: 'Este frame es la sesión de Alpha, no la visita.', diagnostico: { url: location.href } };
      }
      if (!scanAll) {
        const form = capture(activeName());
        return finish('Captura del formulario abierto, con valores visibles. No se modificó Alpha.', {
          formularios: [form],
          diagnostico: { etapa: 'captura', modo: 'formulario_abierto', url: location.href }
        });
      }
      const formularios = [];
      const omitidos = [];
      for (const name of FORM_NAMES) {
        const target = menuItems().find(el => itemText(el).toLowerCase() === name.toLowerCase());
        if (!target) {
          omitidos.push(name);
          continue;
        }
        const before = formSignature();
        const already = /active|selected|current/i.test(String(target.className) + ' ' + (target.getAttribute('aria-selected') || ''));
        if (!already) {
          target.click();
          await waitForForm(before);
        }
        formularios.push(capture(name));
      }
      return finish('Recorrido de secciones visibles, con valores. No se pulsó Guardar ni Agregar.', {
        formularios,
        diagnostico: { etapa: 'recorrido', omitidos, url: location.href }
      });
    } catch (error) {
      return {
        ok: false,
        etapa: 'captura',
        error: error && error.message ? error.message : String(error),
        diagnostico: { stack: error && error.stack ? String(error.stack).slice(0, 500) : null }
      };
    } finally {
      globalThis.__SF_BUSY__ = false;
    }
  }

  globalThis.__SF_EXTRACT__ = extract;
})();
