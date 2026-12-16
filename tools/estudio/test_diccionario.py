import sqlite3

import diccionario as d
import original as o

UBS_HEB = [{
    "Lemma": "אֱלֹהִים", "HasAramaic": False, "StrongCodes": ["H0430"],
    "BaseForms": [{
        "PartsOfSpeech": ["noun m"], "RelatedLemmas": [{"Word": "אֵל"}],
        "LEXMeanings": [{
            "LEXDomains": [{"Domain": "Nombres de deidades"}], "LEXSubDomains": None,
            "LEXReferences": ["00100100100004", "00103101100002{N:001}"],
            "LEXSenses": [{"LanguageCode": "es", "DefinitionShort": "= el Dios altísimo, creador; ver {L:El<SDBH:אֵל>} y {S:00100100100000}{N:001}",
                           "DefinitionLong": "", "Glosses": ["Dios"], "HumanCheckRecommended": False}],
        }],
    }],
}]

TAHOT = [
    "Gen.1.1#01=L\tבְּ/רֵאשִׁ֖ית\tbe./re.Shit\tin/ beginning\tH9003/{H7225G}\tHR/Ncfsa\n",
    "Gen.1.1#03=L\tאֱלֹהִ֑ים\t'e.lo.Him\tGod\t{H0430G}\tHNcmpa\n",
    "Gen.31.55(32.1)#01=L\tוַ/יַּשְׁכֵּ֨ם\tva/i.yash.Kem\tand/ he rose early\tH9001/{H7925}\tHc/Vhw3ms\n",
]


def test_strong_base():
    assert d.strong_base("H0430G") == "H0430"
    assert d.strong_base("{H672b}") == "H0672"
    assert d.strong_base("A0581") == "H0581"
    assert d.strong_base("G20447") == "G20447"


def test_limpiar_quita_marcas_y_cita_en_espanol():
    s = d.limpiar("ver {L:El<SDBH:אֵל>} y {S:06602000300012}{N:001} |iScirpus|i {A:ABD}")
    assert s == "ver El y Ap 20:3 Scirpus"


def test_versificacion_hebrea_a_inglesa():
    mapa = d.leer_versificacion(TAHOT)
    assert mapa[("GEN", 32, 1)] == ("GEN", 31, 55)
    assert d.refs_ubs(["00103200100002"], mapa) == [("GEN", 31, 55)]


def test_buscar_sin_marcas():
    assert d.sin_marcas("Dios ἀγάπη אֱלֹהִים") == "dios αγαπη אלהים"


def test_paquete(tmp_path):
    mapa = d.leer_versificacion(TAHOT)
    ubs = d.leer_ubs(UBS_HEB, "hebreo", mapa)
    assert ubs[0]["acepciones"][0]["definicion"] == "el Dios altísimo, creador; ver El y Gn 1:1"
    tagged = list(o.read_tagged(TAHOT, o.parse_hebrew_line, greek=False))
    versos, veces = d.apariciones(tagged)
    assert "H9003" not in versos and veces["H0430"] == 1
    out = tmp_path / "dic.sqlite"
    comp = [["H5921", "sobre; contra", "Preposición."], ["H0430", "x", "no se usa: UBS ya la tiene"]]
    stats = d.construir(out, ubs, {"H0430": {"lema": "אֱלֹהִים", "xlit": "e.lo.him", "idioma": "hebreo"}},
                        comp, [["H3068", "Jehová"]], versos, veces)
    assert stats["entradas"] == 2
    db = sqlite3.connect(out)
    assert db.execute("SELECT value FROM meta WHERE key='kind'").fetchone()[0] == "diccionario"
    e = db.execute("SELECT e.xlit, e.glosas, e.buscar FROM entradas e JOIN strongs s ON s.entrada = e.id "
                   "WHERE s.strong = 'H0430'").fetchone()
    assert e[0] == "e.lo.him" and e[1] == "Dios" and "elohim" in e[2]
    assert "jesed" in d.sin_marcas("che.sed").replace(".", "").replace("ch", "j")
    assert db.execute("SELECT refs FROM acepciones").fetchone()[0] == "GEN 1:1;GEN 31:11"
    assert db.execute("SELECT veces, refs FROM apariciones WHERE strong='H0430'").fetchone() == (1, "GEN 1:1")
    assert db.execute("SELECT glosas FROM entradas WHERE fuente='MyBible'").fetchone()[0] == "sobre, contra"


def test_complementos_cubren_numeros_y_tienen_texto():
    filas = d.leer_tsv(d.AQUI / "diccionario_complementos.tsv")
    assert len(filas) >= 200
    for f in filas + d.leer_tsv(d.AQUI / "diccionario_rdr.tsv"):
        assert d.strong_base(f[0]) and all(x.strip() for x in f[1:]), f
