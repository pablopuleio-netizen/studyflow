const assert = require('assert');
const { armarPaquete, planDeLectura, abrirSinInterrumpir } = require('./colaborativa.js');

const parcial = armarPaquete({
  protocolo: 'GZVA',
  participante: 'FICTICIO-001',
  visita: 'V1',
  visita_id: '9001',
  observado_en: '2026-11-29T18:00:00+00:00',
  captura: {
    evolucionLibre: { texto: 'no sale' },
    formularios: [{
      nombre: 'Datos Antropométricos',
      campos: [
        { id: 'sf_peso', etiqueta: 'Peso', valor: '80', guardado: true },
        { id: 'sf_talla', etiqueta: 'Talla', valor: '181', guardado: false }
      ]
    }]
  }
});
assert.strictEqual(parcial.parcial, true);
assert.strictEqual(parcial.captura.evolucionLibre, undefined);
assert.strictEqual(parcial.captura.formularios[0].campos.length, 1);

const plan = planDeLectura([{ title: 'Datos Antropométricos', fields: [{ id: 'abc', label: 'Peso', value: '80' }] }]);
assert.strictEqual(plan.via, 'api');
assert.strictEqual(plan.pestanaActiva, false);
assert.strictEqual(planDeLectura([]).via, 'pestana_inactiva');

async function pestaña() {
  const chrome = { tabs: { create: async () => ({ id: 20 }) } };
  const id = await abrirSinInterrumpir(chrome, 7, 'https://alpha-cr.com.ar/visita/9001');
  assert.strictEqual(id, 20);
  await assert.rejects(() => abrirSinInterrumpir({ tabs: { create: async () => ({ id: 7 }) } }, 7, 'https://alpha-cr.com.ar/visita/9001'));
}
pestaña().then(() => console.log('colaborativa ok'));
