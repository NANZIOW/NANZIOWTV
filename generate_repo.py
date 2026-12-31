# -*- coding: utf-8 -*-
"""Genera la cartella repo/ (zip, addons.xml, md5, icone) e repository.zip.

Gli zip sono riproducibili: stesso contenuto = stesso file, byte per byte.
Cosi' il workflow fa un commit solo quando qualcosa cambia davvero.
"""
import hashlib
import os
import re
import shutil
import zipfile
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "repo")
ADDONS = ["repository.nanziow", "plugin.video.nanziowtv", "service.nanziow.manager", "skin.nanziowtv", "screensaver.nanziowtv"]
REPOSITORY_ID = "repository.nanziow"
SKIP = {"__pycache__", ".git", ".DS_Store"}
DATA_FISSA = (2020, 1, 1, 0, 0, 0)  # data uguale per tutti i file nello zip


def versione(addon_id):
    xml_path = os.path.join(ROOT, addon_id, "addon.xml")
    return ET.parse(xml_path).getroot().get("version")


def crea_zip(src, aid, zip_path):
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for base, dirs, files in os.walk(src):
            dirs[:] = sorted(d for d in dirs if d not in SKIP)
            for nome in sorted(files):
                if nome in SKIP or nome.endswith(".pyc"):
                    continue
                full = os.path.join(base, nome)
                info = zipfile.ZipInfo(
                    os.path.join(aid, os.path.relpath(full, src)).replace(os.sep, "/"),
                    DATA_FISSA)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o644 << 16
                with open(full, "rb") as f:
                    z.writestr(info, f.read())


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(OUT)
    blocchi = []

    for aid in ADDONS:
        src = os.path.join(ROOT, aid)
        xml_path = os.path.join(src, "addon.xml")
        dest = os.path.join(OUT, aid)
        os.makedirs(dest)

        crea_zip(src, aid, os.path.join(dest, "{}-{}.zip".format(aid, versione(aid))))
        shutil.copy(xml_path, os.path.join(dest, "addon.xml"))

        # Kodi cerca le icone accanto agli zip, nello stesso percorso indicato in addon.xml
        for nome_file in ("icon.png", "fanart.jpg"):
            risorsa = os.path.join(src, "resources", nome_file)
            if os.path.isfile(risorsa):
                os.makedirs(os.path.join(dest, "resources"), exist_ok=True)
                shutil.copy(risorsa, os.path.join(dest, "resources", nome_file))

        with open(xml_path, encoding="utf-8") as f:
            blocchi.append(re.sub(r"<\?xml[^>]*\?>\s*", "", f.read()).strip())

    xml = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<addons>\n'
           + "\n".join(blocchi) + "\n</addons>\n")
    with open(os.path.join(OUT, "addons.xml"), "w", encoding="utf-8") as f:
        f.write(xml)
    with open(os.path.join(OUT, "addons.xml.md5"), "w") as f:
        f.write(hashlib.md5(xml.encode("utf-8")).hexdigest())

    # ZIP del repository anche nella cartella principale, con un nome fisso
    nome_zip = "{}-{}.zip".format(REPOSITORY_ID, versione(REPOSITORY_ID))
    shutil.copy2(os.path.join(OUT, REPOSITORY_ID, nome_zip),
                 os.path.join(ROOT, "repository.zip"))

    # Pagina navigabile per Kodi
    with open(os.path.join(OUT, REPOSITORY_ID, "index.html"), "w", encoding="utf-8") as f:
        f.write('<!DOCTYPE html>\n<html>\n'
                '<head><meta charset="UTF-8"><title>NANZIOW Repository</title></head>\n'
                '<body>\n<a href="{0}">\n{0}\n</a>\n</body>\n</html>\n'.format(nome_zip))


if __name__ == "__main__":
    main()
