
import hashlib, os, re, shutil, zipfile
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "repo")
ADDONS = ["repository.nanziow", "plugin.video.nanziowtv"]
SKIP = {"__pycache__", ".git", ".DS_Store"}

shutil.rmtree(OUT, ignore_errors=True)
os.makedirs(OUT)
blocchi = []

for aid in ADDONS:
    src = os.path.join(ROOT, aid)
    xml_path = os.path.join(src, "addon.xml")
    version = ET.parse(xml_path).getroot().get("version")
    dest = os.path.join(OUT, aid)
    os.makedirs(dest)

    zip_path = os.path.join(dest, f"{aid}-{version}.zip")

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for base, dirs, files in os.walk(src):
            dirs[:] = [d for d in dirs if d not in SKIP]
            for f in files:
                if f in SKIP or f.endswith(".pyc"):
                    continue
                full = os.path.join(base, f)
                z.write(full, os.path.join(aid, os.path.relpath(full, src)))

    shutil.copy(xml_path, os.path.join(dest, "addon.xml"))

    testo = open(xml_path, encoding="utf-8").read()
    blocchi.append(re.sub(r"<\?xml[^>]*\?>\s*", "", testo).strip())

xml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<addons>\n' + "\n".join(blocchi) + "\n</addons>\n"

with open(os.path.join(OUT, "addons.xml"), "w", encoding="utf-8") as f:
    f.write(xml)

with open(os.path.join(OUT, "addons.xml.md5"), "w") as f:
    f.write(hashlib.md5(xml.encode("utf-8")).hexdigest())

# Crea anche lo ZIP fisso nella cartella principale
repository_version = ET.parse(
    os.path.join(ROOT, "repository.nanziow", "addon.xml")
).getroot().get("version")

repository_zip = os.path.join(
    OUT,
    "repository.nanziow",
    f"repository.nanziow-{repository_version}.zip"
)

shutil.copy2(repository_zip, os.path.join(ROOT, "repository.zip"))
# Crea una pagina navigabile per Kodi
index_path = os.path.join(OUT, "repository.nanziow", "index.html")

with open(index_path, "w", encoding="utf-8") as f:
    f.write(f"""<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"><title>NANZIOW Repository</title></head>
<body>
<a href="repository.nanziow-{repository_version}.zip">
repository.nanziow-{repository_version}.zip
</a>
</body>
</html>
""")
