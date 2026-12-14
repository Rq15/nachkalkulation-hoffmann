from pipeline.krause_zuordnung import ordne_zu

AUFTRAEGE = {
    "A-10010": {"kunde": "Hausverwaltung Kessler", "ort": "Rüsselsheim", "auftragsart": "Wintergarten"},
    "A-10021": {"kunde": "Hausverwaltung Kessler", "ort": "Mainz", "auftragsart": "Reparatur"},
    "A-10027": {"kunde": "Hausverwaltung Kessler", "ort": "Mainz", "auftragsart": "Haustür"},
    "A-10030": {"kunde": "Stadtwerke Mainz", "ort": "Wiesbaden", "auftragsart": "Reparatur"},
    "A-10034": {"kunde": "Stadtwerke Mainz", "ort": "Rüsselsheim", "auftragsart": "Wintergarten"},
    "A-10036": {"kunde": "Hausverwaltung Kessler", "ort": "Rüsselsheim", "auftragsart": "Fenstertausch"},
}


def test_auftragsnummer_im_text():
    for roh in ("FB-10010", "10010", "FB 10010"):
        z = ordne_zu(roh, AUFTRAEGE)
        assert (z.zuordnung, z.auftragsnr, z.methode) == ("auftrag", "A-10010", "nummer")


def test_unbekannte_nummer_bleibt_offen():
    assert ordne_zu("FB-19999", AUFTRAEGE).zuordnung == "offen"


def test_eindeutiger_text_wird_zugeordnet():
    assert ordne_zu("Kessler Rüsselsheim Wintergarten", AUFTRAEGE).auftragsnr == "A-10010"
    assert ordne_zu("Stadtwerke Rüsselsheim WiGa", AUFTRAEGE).auftragsnr == "A-10034"
    assert ordne_zu("Stadtwerke Wiesbaden", AUFTRAEGE).auftragsnr == "A-10030"


def test_mehrdeutiger_text_wird_nicht_geraten():
    z = ordne_zu("Kessler Mainz", AUFTRAEGE)
    assert z.zuordnung == "offen" and z.kandidaten == ["A-10021", "A-10027"]
    z = ordne_zu("Kessler Rüsselsheim", AUFTRAEGE)
    assert z.zuordnung == "offen" and z.kandidaten == ["A-10010", "A-10036"]


def test_lager_ist_gemeinkosten():
    assert ordne_zu("Lager Hoffmann", AUFTRAEGE).zuordnung == "gemeinkosten"


def test_manuelle_entscheidung_geht_vor():
    z = ordne_zu("Kessler Mainz", AUFTRAEGE, {"kessler mainz": "A-10027"})
    assert (z.zuordnung, z.auftragsnr, z.methode) == ("auftrag", "A-10027", "manuell")
