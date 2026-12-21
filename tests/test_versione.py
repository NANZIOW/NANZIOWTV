import os
import subprocess
import sys
import tempfile
import unittest

RADICE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RADICE)
import controlla_versione as cv  # noqa: E402

ADDON = '<addon id="plugin.video.nanziowtv" name="N" version="{}" provider-name="x"></addon>'


class TestControllaVersione(unittest.TestCase):
    def setUp(self):
        self.cartella = tempfile.mkdtemp()
        self.vecchia = os.getcwd()
        os.chdir(self.cartella)
        for c in (["init", "-q"], ["config", "user.email", "t@t"], ["config", "user.name", "t"]):
            subprocess.run(["git"] + c, check=True)
        os.makedirs("plugin.video.nanziowtv")
        self.scrivi("plugin.video.nanziowtv/addon.xml", ADDON.format("1.0.0"))
        self.scrivi("plugin.video.nanziowtv/main.py", "a = 1\n")
        self.commit("base")
        self.prima = self.hash()

    def tearDown(self):
        os.chdir(self.vecchia)

    def scrivi(self, percorso, testo):
        with open(percorso, "w", encoding="utf-8") as f:
            f.write(testo)

    def commit(self, msg):
        subprocess.run(["git", "add", "-A"], check=True)
        subprocess.run(["git", "commit", "-q", "-m", msg], check=True)

    def hash(self):
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()

    def test_codice_cambiato_senza_versione_avvisa(self):
        self.scrivi("plugin.video.nanziowtv/main.py", "a = 2\n")
        self.commit("modifica")
        problemi = cv.controlla(self.prima)
        self.assertEqual(len(problemi), 1)
        self.assertEqual(problemi[0][:2], ("plugin.video.nanziowtv", "1.0.0"))

    def test_codice_cambiato_con_versione_alzata_ok(self):
        self.scrivi("plugin.video.nanziowtv/main.py", "a = 2\n")
        self.scrivi("plugin.video.nanziowtv/addon.xml", ADDON.format("1.0.1"))
        self.commit("modifica")
        self.assertEqual(cv.controlla(self.prima), [])

    def test_modifiche_fuori_dall_addon_non_contano(self):
        self.scrivi("README.md", "x\n")
        self.scrivi("avviso.txt", "y\n")
        self.commit("altro")
        self.assertEqual(cv.controlla(self.prima), [])

    def test_main_non_blocca_di_default_ma_con_blocca_si(self):
        self.scrivi("plugin.video.nanziowtv/main.py", "a = 3\n")
        self.commit("modifica")
        self.assertEqual(cv.main([self.prima]), 0)
        self.assertEqual(cv.main([self.prima, "--blocca"]), 1)

    def test_primo_push_o_commit_sconosciuto_si_salta(self):
        self.assertEqual(cv.main(["0" * 40, "--blocca"]), 0)
        self.assertEqual(cv.main(["", "--blocca"]), 0)


if __name__ == "__main__":
    unittest.main()
