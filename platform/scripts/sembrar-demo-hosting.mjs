/**
 * Siembra exclusiva para la demo Hosting en studyflow-dev-49e37.
 * No corre contra emuladores ni otros proyectos.
 *
 * Uso:
 *   $env:STUDYFLOW_DEMO_PASSWORD="…contraseña…"
 *   node scripts/sembrar-demo-hosting.mjs
 */
export const PROYECTO = "studyflow-dev-49e37"
export const DEMO = {
  centroId: "demo-hosting",
  uid: "coord-demo-hosting",
  email: "coord-demo-hosting@ejemplo.local",
  nombreCentro: "Centro demo Hosting DEV",
}

export function proyectoEfectivo(env = process.env) {
  if (env.GCLOUD_PROJECT) return env.GCLOUD_PROJECT
  if (env.GOOGLE_CLOUD_PROJECT) return env.GOOGLE_CLOUD_PROJECT
  if (env.FIREBASE_CONFIG) {
    try {
      const cfg = JSON.parse(env.FIREBASE_CONFIG)
      if (cfg.projectId) return cfg.projectId
    } catch { /* ignore */ }
  }
  return env.STUDYFLOW_DEMO_PROJECT || ""
}

export function comprobarEntorno({ env = process.env, proyecto = proyectoEfectivo(env), password = env.STUDYFLOW_DEMO_PASSWORD } = {}) {
  if (env.FIRESTORE_EMULATOR_HOST || env.FIREBASE_AUTH_EMULATOR_HOST || env.FIREBASE_STORAGE_EMULATOR_HOST) {
    return { ok: false, motivo: "emuladores detectados; este seed solo corre en la nube DEV" }
  }
  if (proyecto !== PROYECTO) {
    return { ok: false, motivo: `proyecto efectivo "${proyecto || "(vacío)"}" no es ${PROYECTO}` }
  }
  if (!password || String(password).length < 8) {
    return { ok: false, motivo: "definí STUDYFLOW_DEMO_PASSWORD (mínimo 8 caracteres); no se guarda en el repo" }
  }
  return { ok: true, motivo: "listo", password: String(password) }
}

async function existeUsuario(auth, { uid, email }) {
  try {
    await auth.getUser(uid)
    return { tipo: "uid", id: uid }
  } catch (error) {
    if (error.code !== "auth/user-not-found") throw error
  }
  try {
    await auth.getUserByEmail(email)
    return { tipo: "email", id: email }
  } catch (error) {
    if (error.code !== "auth/user-not-found") throw error
  }
  return null
}

export async function sembrar({ auth, db, password }) {
  const colisionUsuario = await existeUsuario(auth, DEMO)
  if (colisionUsuario) {
    return { ok: false, motivo: `colisión: ya existe el usuario por ${colisionUsuario.tipo} (${colisionUsuario.id})` }
  }
  const centro = await db.doc(`centros/${DEMO.centroId}`).get()
  if (centro.exists) {
    return { ok: false, motivo: `colisión: ya existe el centro ${DEMO.centroId}` }
  }

  await auth.createUser({ uid: DEMO.uid, email: DEMO.email, password })
  await db.doc(`centros/${DEMO.centroId}`).create({
    nombre: DEMO.nombreCentro,
    activo: true,
    ficticio: true,
    demoHosting: true,
    datosClinicosPermitidos: false,
  })
  await db.doc(`centros/${DEMO.centroId}/miembros/${DEMO.uid}`).create({
    centroId: DEMO.centroId,
    roles: ["coordinador"],
    activo: true,
    hasta: null,
  })
  return { ok: true, motivo: "sembrado", centroId: DEMO.centroId, uid: DEMO.uid, email: DEMO.email }
}

const esPrincipal = process.argv[1] && String(process.argv[1]).replaceAll("\\", "/").endsWith("scripts/sembrar-demo-hosting.mjs")
if (esPrincipal) {
  const chequeo = comprobarEntorno()
  if (!chequeo.ok) {
    console.error(chequeo.motivo)
    process.exit(1)
  }
  const { initializeApp, getApps } = await import("firebase-admin/app")
  const { getAuth } = await import("firebase-admin/auth")
  const { getFirestore } = await import("firebase-admin/firestore")
  if (getApps().length === 0) initializeApp({ projectId: PROYECTO })
  const resultado = await sembrar({ auth: getAuth(), db: getFirestore(), password: chequeo.password })
  if (!resultado.ok) {
    console.error(resultado.motivo)
    process.exit(1)
  }
  console.log(`listo: ${resultado.email} → ${resultado.centroId} (contraseña no impresa)`)
}
