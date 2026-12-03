import { readFileSync, writeFileSync } from "fs"
import { htmlJornada } from "../functions/lista-html.js"
import { ordenarLista } from "../functions/lista.js"

const data = JSON.parse(readFileSync(new URL("./salida/jornada-0312.json", import.meta.url), "utf8"))
const filas = ordenarLista(data.filas)
const html = htmlJornada({ centroId: "cemedic", nombreCentro: "CEMEDIC", fecha: data.fecha, filas })
writeFileSync(new URL("./salida/jornada-0312.html", import.meta.url), html)
const caratulas = (html.match(/<article class="caratula">/g) || []).length
console.log(`filas ${filas.length} caratulas ${caratulas} telefonicas ${html.includes("<h2>Telefónicas</h2>")}`)
