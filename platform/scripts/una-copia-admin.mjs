import { existsSync, rmSync, symlinkSync } from "node:fs"
import { resolve } from "node:path"

const origen = resolve("node_modules/firebase-admin")
const destino = resolve("functions/node_modules/firebase-admin")
if (!existsSync(origen)) process.exit(0)
rmSync(destino, { recursive: true, force: true })
symlinkSync(origen, destino, "junction")
