#!/usr/bin/env python3
"""Avvisa se il codice di un add-on e' cambiato ma `version` in addon.xml no.

Senza una versione piu' alta Kodi non propone l'aggiornamento, quindi la modifica non arriva ai TV.
Uso:  python3 controlla_versione.py COMMIT_PRECEDENTE [--blocca]

Di default stampa solo un avviso (visibile nella build di GitHub) e non blocca niente.
Con --blocca la build fallisce.
"""
import os
import re
import subprocess
import sys

ADDONS = ["plugin.video.nanziowtv", "service.nanziow.manager"]


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True)


def versione(rev, cartella):
    r = git("show", "{}:{}/addon.xml".format(rev, cartella))
    if r.returncode:
        return None
    m = re.search(r'<addon\b[^>]*\sversion="([^"]+)"', r.stdout)
    return m.group(1) if m else None


def controlla(prima, dopo="HEAD"):
    """Elenco di (add-on, versione, file cambiati) con codice cambiato e versione uguale."""
    problemi = []
    for cartella in ADDONS:
        cambiati = git("diff", "--name-only", prima, dopo, "--", cartella)
        if cambiati.returncode or not cambiati.stdout.strip():
            continue
        prima_v, dopo_v = versione(prima, cartella), versione(dopo, cartella)
        if prima_v is None or dopo_v is None:
            continue
        if prima_v == dopo_v:
            problemi.append((cartella, dopo_v, cambiati.stdout.split()))
    return problemi


def disponibile(rev):
    if git("cat-file", "-e", rev + "^{commit}").returncode == 0:
        return True
    git("fetch", "--no-tags", "--depth=1", "origin", rev)
    return git("cat-file", "-e", rev + "^{commit}").returncode == 0


def main(argv):
    blocca = "--blocca" in argv
    args = [a for a in argv if not a.startswith("--")]
    prima = args[0] if args else ""
    if not prima or set(prima) == {"0"} or not disponibile(prima):
        print("Nessun commit precedente da confrontare: controllo saltato.")
        return 0
    problemi = controlla(prima)
    if not problemi:
        print("Versioni a posto.")
        return 0
    righe = []
    for cartella, v, file in problemi:
        testo = "{}: il codice e' cambiato ({} file) ma la versione e' ancora {}. " \
                "Senza alzare `version` in addon.xml Kodi non propone l'aggiornamento.".format(cartella, len(file), v)
        print("::warning title=Versione non aumentata::" + testo)
        righe.append("- " + testo)
    riepilogo = os.environ.get("GITHUB_STEP_SUMMARY")
    if riepilogo:
        with open(riepilogo, "a", encoding="utf-8") as f:
            f.write("## Attenzione: versione non aumentata\n" + "\n".join(righe) + "\n")
    return 1 if blocca else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
