import re
import glob
import os
import unittest
import xml.etree.ElementTree as ET

RADICE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIN = os.path.join(RADICE, "skin.nanziowtv")


def leggi(*parti):
    with open(os.path.join(SKIN, *parti), encoding="utf-8") as f:
        return f.read()


class TestSkin(unittest.TestCase):
    def test_tutti_gli_xml_sono_ben_formati(self):
        file_xml = glob.glob(os.path.join(SKIN, "xml", "*.xml")) + glob.glob(os.path.join(SKIN, "colors", "*.xml"))
        file_xml.append(os.path.join(SKIN, "addon.xml"))
        self.assertGreater(len(file_xml), 100)
        for f in file_xml:
            ET.parse(f)

    def test_addon_xml(self):
        r = ET.parse(os.path.join(SKIN, "addon.xml")).getroot()
        self.assertEqual(r.get("id"), "skin.nanziowtv")
        self.assertEqual(r.get("name"), "NANZIOW TV Skin")
        self.assertTrue(any(i.get("addon") == "xbmc.gui" for i in r.iter("import")))
        estensione = [e for e in r.findall("extension") if e.get("point") == "xbmc.gui.skin"]
        self.assertEqual(len(estensione), 1)
        # una risoluzione predefinita, e la sua cartella esiste
        predefinite = [x for x in estensione[0].findall("res") if x.get("default") == "true"]
        self.assertEqual(len(predefinite), 1)
        self.assertTrue(os.path.isdir(os.path.join(SKIN, predefinite[0].get("folder"))))

    def test_nessun_riferimento_all_id_della_skin_originale(self):
        for f in glob.glob(os.path.join(SKIN, "xml", "*.xml")) + [os.path.join(SKIN, "addon.xml")]:
            with open(f, encoding="utf-8") as fh:
                self.assertNotIn("skin.estuary", fh.read(), f)

    def test_le_risorse_indicate_esistono(self):
        r = ET.parse(os.path.join(SKIN, "addon.xml")).getroot()
        for tag in ("icon", "fanart"):
            for el in r.iter(tag):
                self.assertTrue(os.path.isfile(os.path.join(SKIN, el.text)), el.text)
        for el in r.iter("screenshot"):
            self.assertTrue(os.path.isfile(os.path.join(SKIN, el.text)), el.text)

    def test_il_logo_e_sulla_home(self):
        self.assertTrue(os.path.isfile(os.path.join(SKIN, "media", "nanziow_logo.png")))
        home = leggi("xml", "Home.xml")
        self.assertIn("nanziow_logo.png", home)
        self.assertIn("NANZIOW TV", home)
        ids = [c.get("id") for c in ET.parse(os.path.join(SKIN, "xml", "Home.xml")).getroot().iter("control")
               if c.get("id")]
        for i in set(ids):
            self.assertEqual(ids.count(i), 1, "id doppio nella Home: " + i)

    def test_home_in_stile_moderno(self):
        home = leggi("xml", "Home.xml")
        inc = leggi("xml", "Includes_Home.xml")
        self.assertNotIn('id="9100"', home)             # il vecchio gruppo logo non c'e' piu'
        self.assertIn("$VAR[NanziowFondoVar]", home)       # sfondo (fisso, cambia con la tessera)
        self.assertIn("nanziow_hero.jpg", leggi("xml", "Variables.xml"))
        self.assertNotIn("$VAR[HomeFanartVar]", home)
        self.assertIn("<orientation>horizontal</orientation>", home)  # menu in alto
        self.assertIn('WidgetListNanziow', home)
        self.assertIn('name="WidgetListNanziow"', inc)
        self.assertIn("plugin://plugin.video.nanziowtv/", inc)
        self.assertNotIn("<onup>20000</onup>", inc)
        self.assertIn("nanziow_wg", home)                    # stato WireGuard
        self.assertIn("NanziowFondoVar", home)
        inc_i = leggi("xml", "Includes_Home.xml")
        self.assertEqual(len(set(re.findall(r'name="desc">([^<]+)<', inc_i))), 14)      # descrizione di ogni tessera
        self.assertNotIn('name="fondo"', inc_i)              # lo sfondo non cambia da tessera a tessera
        self.assertNotIn("tricolore", home.lower())          # niente bandiera in alto
        self.assertNotIn('id="710"', home)                   # niente ingranaggio
        self.assertNotIn("NanziowSalutoVar", home + leggi("xml", "Variables.xml"))   # niente saluto
        self.assertIn("favouritesbrowser", inc)
        self.assertLess(inc.index("<label>PREFERITI"), inc.index("<label>TOOLS"))
        for gone in ("$LOCALIZE[342]", "$LOCALIZE[20343]", "$LOCALIZE[2]</label>"):
            self.assertNotIn(gone, home)
        for f in ("nanziow_hero.jpg", "nanziow_fade_left.png", "nanziow_fade_bottom.png", "nanziow_tools.png"):
            self.assertTrue(os.path.isfile(os.path.join(SKIN, "media", f)), f)
        for ic in re.findall(r"<icon>([^<]+)</icon>", inc):
            if ic.startswith(("nanziow_", "cover_nanziow_")):
                self.assertTrue(os.path.isfile(os.path.join(SKIN, "media", ic)), ic)
        self.assertGreaterEqual(inc.count("action=voce"), 6)   # le categorie dell'add-on
        # Le tessere richieste sono definite nella skin e nell'ordine previsto.
        for voce in ("SQUADRA DEL CUORE", "NOVITÀ", "RICERCA GLOBALE"):
            self.assertEqual(inc.count("<label>" + voce + "</label>"), 2)
        self.assertIn("action=squadra", inc)
        self.assertIn("channel=news", inc)
        self.assertIn("channel=globalsearch", inc)
        pos = [inc.index("<label>" + voce + "</label>") for voce in
               ("CANALI ITA MISTI", "SQUADRA DEL CUORE", "VOD", "NOVITÀ", "RICERCA GLOBALE")]
        self.assertEqual(pos, sorted(pos))

    def test_i_colori_predefiniti_sono_completi(self):
        def nomi(f):
            return {c.get("name") for c in ET.parse(f).getroot().iter("color")}
        nostri = nomi(os.path.join(SKIN, "colors", "defaults.xml"))
        for altro in glob.glob(os.path.join(SKIN, "colors", "*.xml")):
            self.assertLessEqual(nomi(altro), nostri, altro)  # nessun colore dei temi manca nei predefiniti
        self.assertEqual(
            [c.get("name") for c in ET.parse(os.path.join(SKIN, "colors", "defaults.xml")).getroot().iter("color")
             if len(c.text) != 8], [])

    def test_le_lingue_sono_inglese_e_italiano(self):
        self.assertEqual(sorted(os.listdir(os.path.join(SKIN, "language"))),
                         ["resource.language.en_gb", "resource.language.it_it"])

    def test_licenza_e_crediti_dell_originale_presenti(self):
        self.assertTrue(os.path.isfile(os.path.join(SKIN, "LICENSE.txt")))
        a = leggi("addon.xml")
        self.assertIn("Estuary", a)
        self.assertIn("phil65", a)

    def test_la_skin_e_nel_repository(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("genera", os.path.join(RADICE, "generate_repo.py"))
        genera = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(genera)
        self.assertIn("skin.nanziowtv", genera.ADDONS)


if __name__ == "__main__":
    unittest.main()


class TestDipendenzaSalvaschermo(unittest.TestCase):
    def test_la_skin_richiede_il_salvaschermo(self):
        r = ET.parse(os.path.join(SKIN, "addon.xml")).getroot()
        richiesti = [i.get("addon") for i in r.find("requires").findall("import")]
        self.assertIn("screensaver.nanziowtv", richiesti)


class TestRigaPreferiti(unittest.TestCase):
    def test_riga_dei_preferiti_kodi_sotto_le_schede(self):
        home = leggi("xml", "Home.xml")
        inc = leggi("xml", "Includes_Home.xml")
        self.assertIn('id="18020"', home)
        self.assertIn("<content>favourites://</content>", home)
        # la lista si deve poter caricare anche quando e' vuota: niente <visible> che dipende dai suoi elementi
        blocco = home[home.index('id="18020"'):home.index("<itemlayout", home.index('id="18020"'))]
        self.assertNotIn("<visible>", blocco)
        # si raggiunge dalla fila delle schede solo se ci sono preferiti
        self.assertIn("Container(18020).NumItems", inc)
        self.assertNotIn("WidgetListPreferiti", home + inc)
        self.assertNotIn("FF009246", inc)          # niente bandiera sotto la scheda selezionata
