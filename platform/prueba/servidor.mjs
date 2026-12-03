import { createServer } from "node:http"
import { readFileSync } from "node:fs"
import { initializeApp } from "firebase-admin/app"
import { getFirestore } from "firebase-admin/firestore"
import { getStorage } from "firebase-admin/storage"
import { atender } from "../functions/api.js"

const app = initializeApp({ projectId: "studyflow-rules-test", storageBucket: "studyflow-rules-test.appspot.com" }, "prueba")
const api = atender(getFirestore(app), getStorage(app).bucket())
const pagina = readFileSync(new URL("./index.html", import.meta.url))
const panel = readFileSync(new URL("../web/index.html", import.meta.url))
const seleccion = readFileSync(new URL("../web/seleccion.mjs", import.meta.url))

createServer(async (pedido, respuesta) => {
  const ruta = new URL(pedido.url, "http://127.0.0.1").pathname
  if (ruta === "/seleccion.mjs" && pedido.method === "GET") {
    respuesta.writeHead(200, { "content-type": "text/javascript; charset=utf-8" })
    respuesta.end(seleccion)
    return
  }
  if (ruta === "/jornada" && pedido.method === "GET") {
    const jornada = readFileSync(new URL("./salida/jornada-0312.html", import.meta.url))
    respuesta.writeHead(200, { "content-type": "text/html; charset=utf-8", "cache-control": "no-store" })
    respuesta.end(jornada)
    return
  }
  if (ruta === "/panel" && pedido.method === "GET") {
    respuesta.writeHead(200, { "content-type": "text/html; charset=utf-8", "cache-control": "no-store" })
    respuesta.end(panel)
    return
  }
  if (pedido.url === "/" && pedido.method === "GET") {
    respuesta.writeHead(200, { "content-type": "text/html; charset=utf-8" })
    respuesta.end(pagina)
    return
  }
  if (ruta === "/entrar" && pedido.method === "POST") {
    const trozos = []
    for await (const trozo of pedido) trozos.push(trozo)
    const remoto = await fetch("http://127.0.0.1:9099/identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key=demo", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: Buffer.concat(trozos),
    })
    respuesta.writeHead(remoto.status, { "content-type": "application/json" })
    respuesta.end(Buffer.from(await remoto.arrayBuffer()))
    return
  }
  if (ruta === "/api" && pedido.method === "POST") {
    const trozos = []
    for await (const trozo of pedido) trozos.push(trozo)
    const remoto = await fetch("http://127.0.0.1:5001/studyflow-rules-test/southamerica-east1/api", {
      method: "POST",
      headers: { "content-type": "application/json", authorization: pedido.headers.authorization || "" },
      body: Buffer.concat(trozos),
    })
    respuesta.writeHead(remoto.status, { "content-type": "application/json" })
    respuesta.end(Buffer.from(await remoto.arrayBuffer()))
    return
  }
  if (pedido.url === "/api" && pedido.method === "POST") {
    const trozos = []
    for await (const trozo of pedido) trozos.push(trozo)
    const cuerpo = JSON.parse(Buffer.concat(trozos).toString() || "{}")
    const resultado = await api(pedido.headers.authorization || "", cuerpo)
    respuesta.writeHead(resultado.permitido ? 200 : 403, { "content-type": "application/json" })
    respuesta.end(JSON.stringify(resultado))
    return
  }
  respuesta.writeHead(404)
  respuesta.end()
}).listen(Number(process.env.STUDYFLOW_PANEL_PORT || 8788), "127.0.0.1")
