import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nucleo
import previsualizar

CALENDARIO = "c_0974c811915b09710a0f594b85e7d18aeb392f87dab5f5ae35e9a76ebd8ac91e@group.calendar.google.com"


def evento(event_id, visita, estado="Guía vinculada", procedimientos=4, firma="firma-propia", hora="08:00"):
    return {
        "eventId": event_id,
        "visita": visita,
        "hora": hora,
        "modalidad": "Presencial",
        "estadoCita": "programada",
        "estadoGuia": estado,
        "procedimientos": procedimientos,
        "firma": firma,
        "etiquetas": 1,
        "protocoloOk": True,
    }


class Previsualizacion(unittest.TestCase):
    def test_idempotencia(self):
        lectura = {"ok": True, "completa": True, "eventos": [evento("evt-1", "V1"), evento("evt-1", "V9", procedimientos=9), evento("evt-2", "V2", procedimientos=7, firma="otra")]}
        primera = nucleo.clasificar(lectura, "cemedic", CALENDARIO)
        segunda = nucleo.clasificar(lectura, "cemedic", CALENDARIO, primera["memoria"])
        self.assertEqual([fila["citaId"] for fila in primera["filas"]], [fila["citaId"] for fila in segunda["filas"]])
        self.assertEqual(len(primera["filas"]), 2)
        self.assertEqual(segunda["altas"], 0)
        self.assertEqual(segunda["sinCambios"], 2)
        self.assertEqual(segunda["eliminadas"], 0)
        cambiada = {"ok": True, "completa": True, "eventos": [evento("evt-1", "V1", procedimientos=5, firma="firma-nueva"), evento("evt-2", "V2", procedimientos=7, firma="otra")]}
        tercera = nucleo.clasificar(cambiada, "cemedic", CALENDARIO, segunda["memoria"])
        self.assertEqual(tercera["filas"][0]["citaId"], primera["filas"][0]["citaId"])
        self.assertEqual(tercera["actualizaciones"], 1)
        self.assertEqual(tercera["altas"], 0)

    def test_aislamiento_de_centros(self):
        def fuente(*_args):
            raise AssertionError("la fuente no debía consultarse")
        pedido = {"operacion": "integracion.previsualizar", "alias": "MARITIME HF 0227", "fecha": "2026-12-03"}
        for centro in ("centro-a", "centro-b", "centro-c"):
            resultado = previsualizar.previsualizar({**pedido, "centroId": centro}, fuente)
            self.assertFalse(resultado["permitido"])
            self.assertEqual(resultado["filas"], [])
        ajeno = previsualizar.previsualizar({**pedido, "centroId": "cemedic", "alias": "ALPINE"}, fuente)
        self.assertEqual(ajeno["motivo"], "el calendario no está autorizado para el centro")
        self.assertEqual(previsualizar.cargar()["calendarios"][0]["calendarId"], CALENDARIO)
        self.assertEqual(len(previsualizar.cargar()["calendarios"]), 1)

    def test_paginacion_incompleta_no_marca_eliminadas(self):
        previa = nucleo.clasificar({"ok": True, "completa": True, "eventos": [evento("evt-previa", "V3")]}, "cemedic", CALENDARIO)["memoria"]
        incompleta = nucleo.clasificar({"ok": True, "completa": False, "eventos": [evento("evt-nueva", "V1")]}, "cemedic", CALENDARIO, previa)
        self.assertFalse(incompleta["completa"])
        self.assertEqual(incompleta["eliminadas"], 0)
        self.assertNotEqual(incompleta["memoria"][nucleo.cita_id("cemedic", CALENDARIO, "evt-previa")]["estadoCita"], "eliminada")

    def test_error_de_conexion_conserva_la_memoria(self):
        previa = nucleo.clasificar({"ok": True, "completa": True, "eventos": [evento("evt-1", "V1")]}, "cemedic", CALENDARIO)["memoria"]
        fallo = nucleo.clasificar({"ok": False}, "cemedic", CALENDARIO, previa)
        self.assertFalse(fallo["permitido"])
        self.assertTrue(fallo["conservada"])
        self.assertEqual(fallo["filas"], [])
        self.assertEqual(fallo["eliminadas"], 0)
        self.assertEqual(fallo["memoria"], previa)

    def test_visita_sin_guia_no_hereda_procedimientos(self):
        lectura = {"ok": True, "completa": True, "eventos": [
            evento("evt-con", "V1", procedimientos=16, firma="lista-v1"),
            evento("evt-sin", "V16", "Visita sin guía en Drive", procedimientos=16, firma="lista-v1"),
        ]}
        resultado = nucleo.clasificar(lectura, "cemedic", CALENDARIO)
        cubierta, vacia = resultado["filas"]
        self.assertEqual(cubierta["estadoGuia"], "Guía vinculada")
        self.assertEqual(cubierta["procedimientos"], 16)
        self.assertEqual(cubierta["accion"], "alta")
        self.assertEqual(vacia["estadoGuia"], "Visita sin guía en Drive")
        self.assertEqual(vacia["procedimientos"], 0)
        self.assertEqual(vacia["accion"], "discrepancia")
        self.assertEqual(resultado["memoria"][vacia["citaId"]]["procedimientos"], 0)
        self.assertNotIn("participanteId", vacia)
        self.assertNotIn("telefono", vacia)
        repetida = nucleo.clasificar(lectura, "cemedic", CALENDARIO, resultado["memoria"])
        self.assertEqual(repetida["altas"], 0)
        self.assertEqual(repetida["sinCambios"], 2)
        self.assertEqual(repetida["filas"][1]["procedimientos"], 0)
        self.assertEqual(repetida["filas"][0]["versionGuia"], 1)
        self.assertEqual(repetida["filas"][1]["versionGuia"], 1)

    def test_un_cambio_actualiza_solo_su_cita(self):
        lectura = {"ok": True, "completa": True, "eventos": [
            evento("evt-1", "V1"),
            evento("evt-2", "V2", procedimientos=7, firma="lista-v2"),
            evento("evt-3", "V4", procedimientos=8, firma="lista-v4"),
        ]}
        primera = nucleo.clasificar(lectura, "cemedic", CALENDARIO)
        cambiada = {"ok": True, "completa": True, "eventos": [
            evento("evt-1", "V1", hora="09:30"),
            evento("evt-2", "V2", procedimientos=7, firma="lista-v2"),
            evento("evt-3", "V4", procedimientos=8, firma="lista-v4"),
        ]}
        segunda = nucleo.clasificar(cambiada, "cemedic", CALENDARIO, primera["memoria"])
        por_visita = {fila["visita"]: fila for fila in segunda["filas"]}
        self.assertEqual(por_visita["V1"]["accion"], "actualización")
        self.assertEqual(por_visita["V1"]["citaId"], primera["filas"][0]["citaId"])
        self.assertEqual(por_visita["V1"]["versionGuia"], 1)
        self.assertEqual(por_visita["V2"]["accion"], "sin cambios")
        self.assertEqual(por_visita["V4"]["accion"], "sin cambios")
        self.assertEqual(por_visita["V2"]["procedimientos"], 7)
        self.assertEqual(por_visita["V4"]["procedimientos"], 8)
        self.assertEqual(segunda["actualizaciones"], 1)
        self.assertEqual(segunda["altas"], 0)
        self.assertEqual(len({fila["citaId"] for fila in segunda["filas"]}), 3)


if __name__ == "__main__":
    unittest.main()
