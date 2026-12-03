if (!process.env.FIRESTORE_EMULATOR_HOST) {
  console.error("Esta inicialización solo corre contra el emulador.")
  process.exit(1)
}
const { initializeApp } = await import("firebase-admin/app")
const { getFirestore } = await import("firebase-admin/firestore")
const { inicializarCemedic } = await import("../functions/inicializar.js")
initializeApp({ projectId: "studyflow-rules-test" })
const resultado = await inicializarCemedic(getFirestore())
console.log(resultado.motivo)
