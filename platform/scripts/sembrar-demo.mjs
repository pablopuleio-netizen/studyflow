const proyecto = "studyflow-rules-test"
if (!process.env.FIRESTORE_EMULATOR_HOST || !process.env.FIREBASE_AUTH_EMULATOR_HOST) {
  console.error("Solo corre con los emuladores de Auth y Firestore.")
  process.exit(1)
}
const { initializeApp } = await import("firebase-admin/app")
const { getAuth } = await import("firebase-admin/auth")
const { getFirestore } = await import("firebase-admin/firestore")
initializeApp({ projectId: proyecto })
const auth = getAuth()
const db = getFirestore()

async function usuario(uid, email) {
  try {
    await auth.createUser({ uid, email, password: "ficticio-local" })
  } catch (error) {
    if (error.code !== "auth/uid-already-exists" && error.code !== "auth/email-already-exists") throw error
  }
}

await usuario("coord-a", "coord-a@ejemplo.local")
await usuario("coord-b", "coord-b@ejemplo.local")
await usuario("coord-c", "coord-c@ejemplo.local")
await usuario("consulta-a", "consulta-a@ejemplo.local")
await usuario("user-a", "medico-a@ejemplo.local")
await db.doc("centros/centro-a").set({ nombre: "Centro ficticio A", activo: true, ficticio: true }, { merge: true })
await db.doc("centros/centro-b").set({ nombre: "Centro ficticio B", activo: true, ficticio: true }, { merge: true })
await db.doc("centros/centro-c").set({ nombre: "Centro ficticio C", activo: true, ficticio: true }, { merge: true })
await db.doc("centros/centro-c/miembros/coord-c").set({ centroId: "centro-c", roles: ["coordinador"], activo: true, hasta: null })
await db.doc("centros/centro-a/miembros/coord-a").set({ centroId: "centro-a", roles: ["coordinador"], activo: true, hasta: null })
await db.doc("centros/centro-b/miembros/coord-b").set({ centroId: "centro-b", roles: ["coordinador"], activo: true, hasta: null })
await db.doc("centros/centro-a/miembros/consulta-a").set({ centroId: "centro-a", roles: ["consulta"], activo: true, hasta: null })
await db.doc("centros/centro-a/miembros/user-a").set({ centroId: "centro-a", roles: ["medico"], activo: true, hasta: null })
console.log("centros ficticios listos")
