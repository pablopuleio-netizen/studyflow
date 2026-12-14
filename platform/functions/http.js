import { getApps, initializeApp } from "firebase-admin/app"
import { getFirestore } from "firebase-admin/firestore"
import { getStorage } from "firebase-admin/storage"
import { onRequest } from "firebase-functions/v2/https"
import { atender } from "./api.js"

export const ORIGENES = new Set([
  "http://127.0.0.1:8787",
  "http://localhost:8787",
  "http://127.0.0.1:8788",
  "http://localhost:8788",
  "http://127.0.0.1:5173",
  "http://localhost:5173",
  "https://studyflow-dev-49e37.web.app",
  "https://studyflow-dev-49e37.firebaseapp.com",
])

function aplicacion() {
  const emulador = Boolean(process.env.FIRESTORE_EMULATOR_HOST)
  const nube = Boolean(process.env.K_SERVICE)
  if (!emulador && !nube) {
    const error = new Error("entorno")
    error.code = "entorno"
    throw error
  }
  if (getApps().length === 0) initializeApp()
  return { db: getFirestore(), bucket: getStorage().bucket() }
}

export function validarEntrada({ method, origin, encabezado, cuerpo }) {
  if (method !== "POST" && method !== "OPTIONS") return { status: 405, cuerpo: { permitido: false, motivo: "método no admitido" } }
  if (origin && !ORIGENES.has(origin)) return { status: 403, cuerpo: { permitido: false, motivo: "origen no admitido" } }
  if (method === "OPTIONS") return { status: 204, cuerpo: null }
  if (!encabezado || !/^Bearer\s+\S+/i.test(encabezado)) return { status: 401, cuerpo: { permitido: false, motivo: "falta el token" } }
  if (!cuerpo || typeof cuerpo.operacion !== "string") return { status: 400, cuerpo: { permitido: false, motivo: "falta la operación" } }
  return null
}

export function codigoDe(resultado, { falloToken = false, falloInterno = false } = {}) {
  if (falloToken) return { status: 401, cuerpo: { permitido: false, motivo: "token no válido" } }
  if (falloInterno) return { status: 500, cuerpo: { permitido: false, motivo: "error interno" } }
  if (resultado?.motivo === "operación desconocida") return { status: 404, cuerpo: resultado }
  if (resultado?.motivo === "sin identidad") return { status: 401, cuerpo: { permitido: false, motivo: "sin identidad" } }
  if (resultado?.permitido === false) return { status: 403, cuerpo: resultado }
  return { status: 200, cuerpo: resultado }
}

export const api = onRequest({ region: "southamerica-east1", cors: false }, async (req, res) => {
  const origin = req.get("origin") || ""
  const decisionPrevia = validarEntrada({ method: req.method, origin, encabezado: req.get("authorization") || "", cuerpo: req.body })
  if (decisionPrevia) {
    if (origin && ORIGENES.has(origin)) res.set("access-control-allow-origin", origin)
    res.set("vary", "Origin")
    if (decisionPrevia.cuerpo) res.status(decisionPrevia.status).json(decisionPrevia.cuerpo)
    else res.status(decisionPrevia.status).send("")
    return
  }
  let resultado
  let falloToken = false
  let falloInterno = false
  try {
    const { db, bucket } = aplicacion()
    resultado = await atender(db, bucket)(req.get("authorization"), req.body)
  } catch (error) {
    const codigo = error?.code || error?.errorInfo?.code || ""
    if (String(codigo).startsWith("auth/") || /token/i.test(error?.message || "")) falloToken = true
    else falloInterno = true
  }
  const decision = codigoDe(resultado, { falloToken, falloInterno })
  if (origin && ORIGENES.has(origin)) res.set("access-control-allow-origin", origin)
  res.set("vary", "Origin")
  res.status(decision.status).json(decision.cuerpo)
})
