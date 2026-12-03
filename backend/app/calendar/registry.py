from dataclasses import dataclass


@dataclass(frozen=True)
class CalendarSource:
    calendar_id: str
    estudio: str
    matriz_vinculada: bool = False
    candidate_min: int = 5
    candidate_max: int = 10


# Mapeo explícito calendar_id → estudio operativo.
# No implica matriz protocolar validada y no usa coincidencia parcial.
SOURCES: tuple[CalendarSource, ...] = (
    CalendarSource("c_2a78055ee98fbcb05f519f66f6a8ece8104104a77696cc7bb841962078a126d2@group.calendar.google.com", "ALPINE"),
    CalendarSource("c_2aece34a6a8fda56dcd1f7bf5067c8625ca17ca635c54552c4fb4c967042c64b@group.calendar.google.com", "AMBITION"),
    CalendarSource("c_571560d36c5acb705d33ab1209d0df9f491143fcc9c32cb31e3fb8de9a54ffd2@group.calendar.google.com", "AMGEM"),
    CalendarSource("c_8c4de6004e7e2cafac2d28ce0e7ac96674aa3aa4fcb6cf37caf6117e1c00004d@group.calendar.google.com", "AURORA"),
    CalendarSource("c_7cabd634b95d2247fb723722dfd3c37cf3601926e4e1f63d6eff0f3e8a540faa@group.calendar.google.com", "BAYER - FINEARTS"),
    CalendarSource("c_d9edf1a6d957c0ad192c62d066d1e87a37a75f35e66faddc47f4aa364b44340d@group.calendar.google.com", "CEMEDIC INVESTIGACION"),
    CalendarSource("c_f482e7975353c70c56620b4f754e6e2381c3ed1983b69a3afc02286020df9f12@group.calendar.google.com", "CHAGAS"),
    CalendarSource("c_b984279f8ddc5db5353187a229035d534a84f008bba35fd40e85aaf36a20cfec@group.calendar.google.com", "CTQJ"),
    CalendarSource("c_aa813305b49fab2498c52de4980ca8e3a289a3f859bb59cf3bc1e8fde9117ecc@group.calendar.google.com", "EASI"),
    CalendarSource("c_1751d36fdb86a18cbaf66e541dabc546912567b7a9715f07d4fb3d160958d123@group.calendar.google.com", "EASI - 0041"),
    CalendarSource("c_0e517ae32bd61215fc26dd38c10c5d9e108a17a0f57b066e8669c818bd9b3a36@group.calendar.google.com", "EASI 1378-0018"),
    CalendarSource("c_9e86ee15c39e52eaac2c49fc9829443f9a2c4a37cea8f41e0ecc25eb478901f1@group.calendar.google.com", "EASI 1378-0023"),
    CalendarSource("c_d44574c97106c48165e945185dfe361d29c5c5786b3bdacba2049f6dd79c3b4f@group.calendar.google.com", "EKBG"),
    CalendarSource("c_109b2f3fe309ab0e5dd0f125ad5a50f2e6323849a00fc2a65a0d718181ec8306@group.calendar.google.com", "EZDB"),
    CalendarSource("c_0885433247a9c0928715be4fc93754fe9ba41fd7b0b87d1fc44b188448e03a8b@group.calendar.google.com", "EZEB"),
    CalendarSource("c_74cc208bcacf71e6d65e88b5bd1ef3a5936b6479e223c1c09a23416ec6a7d94f@group.calendar.google.com", "GPGN"),
    CalendarSource("c_5998613cb55e4e7c8015986890913429ecc4f41e84a6129644a21df74dc2a4c9@group.calendar.google.com", "GPID"),
    CalendarSource("c_3617243c9e23d666284efafca4f2a8f535bb6f28a9605269971cfe8d0589507f@group.calendar.google.com", "GPIJ"),
    CalendarSource("c_942172dd509eaedcfdfa3c2c8f475c1e14beb59a647c467d18cfe702b8db4214@group.calendar.google.com", "GZBO"),
    CalendarSource("c_9d030d0fd118bd54cebaa9cb7c1431d4c424941556c97d01fa2479f66eb2b8c9@group.calendar.google.com", "GZGS"),
    CalendarSource("c_e64c218e538e46b43db481523b50e2f5f63e51768178e72f97743f01bdd72d3e@group.calendar.google.com", "GZPL"),
    CalendarSource("c_dc5b1ebc5d773eea3a6b4013a40c87ce518a26769680f81665ddc93aa35f2a50@group.calendar.google.com", "GZPR"),
    CalendarSource("c_c289604990f528e51b0360437a3fddda15dc6f3e63b162139105dbfb3a02e91f@group.calendar.google.com", "GZPW"),
    CalendarSource("c_c9d860e7ae8d4d40b1bedaed1272eb9a57b179a41236273a4c1731172b88d434@group.calendar.google.com", "GZVA"),
    CalendarSource("c_3abd62623372b86cae07858e5be39677bcf0a14e36e75ccca42b92764064e156@group.calendar.google.com", "HERMES"),
    CalendarSource("c_938b0a49e63ddae127e9d1c68b6ed335fc1ed946b2634a51181c0bcf48fe8371@group.calendar.google.com", "LIBREXIA"),
    CalendarSource("c_f172e04c53eb0fe7f0077f2d4861af7e4b7a0f2c8f10ebbe5082a4ef83838a27@group.calendar.google.com", "MARITIME -1/181", candidate_max=12),
    CalendarSource("c_522dc6f30e53e55bd7d17a6cd22ee5798901da42725f6c5398cf9ae67d202c08@group.calendar.google.com", "MARITIME -2/184", candidate_max=12),
    CalendarSource("c_32aea4a43e175017bd319376c0a2d4f9ffffd31964bc3cc85d909729d8f58bbc@group.calendar.google.com", "MARITIME CV- 0196", candidate_max=12),
    CalendarSource("c_0974c811915b09710a0f594b85e7d18aeb392f87dab5f5ae35e9a76ebd8ac91e@group.calendar.google.com", "MARITIME HF 0227", candidate_max=12),
    CalendarSource("c_7bd70a0f35b3a17d704fba41aa6b4327f9cc5846a1208376df597351b57f7da8@group.calendar.google.com", "MK"),
    CalendarSource("c_e133db1e4d5ad542f555175f23e95fb3d405eaab1a09259fcceff87e42445148@group.calendar.google.com", "MK 0616-037"),
    CalendarSource("c_ddf5a9a1c78d94bd9da63f0fdd54dc08441c573053b72ba0df9b1b45bd36c8db@group.calendar.google.com", "NN9838-7910"),
    CalendarSource("c_0ee13abc49079f7868d613f5e8f17f8f0444123a5a95c08f346d44e30cc5d075@group.calendar.google.com", "POLARIS"),
    CalendarSource("c_d5f3e38b3cc8ff8c7a291fc690295d03023d3f95ed7b2b36ade74e672fe0e2c3@group.calendar.google.com", "REDEFINE"),
    CalendarSource("c_c096f5eb9fb89c557d02dc2d936b8c134fe25abcddb8254e633998173db9b79b@group.calendar.google.com", "SYNCHRONIZE"),
    CalendarSource("c_75196f7b07ccbe1ee5acbcf41692c0aa63da9e75695f94413d9cf81f696d0697@group.calendar.google.com", "VESALIUS"),
    CalendarSource("c_636329f03b120cb57cbd3bc92a7af141fa16ef1911253acf13c39c4e31ffd36d@group.calendar.google.com", "VICTORION"),
    CalendarSource("c_a8a3b108f6703c2646e39d3d43e1a0da8710ed37fdc90f6ee93cc17b21c7f66a@group.calendar.google.com", "ZENITH"),
    CalendarSource("c_171407fac2f79441f6da258f058a2d85fab303b5b4251fae7bd0e14fa66aa2d5@group.calendar.google.com", "ZEUS"),
)


def resolve_study(calendar_id: str, calendar_name: str) -> CalendarSource:
    for source in SOURCES:
        if source.calendar_id == calendar_id:
            return source
    if calendar_name.strip().upper().startswith("MARITIME"):
        return CalendarSource(calendar_id, calendar_name.strip(), False, candidate_max=12)
    return CalendarSource(calendar_id, calendar_name.strip(), False)
