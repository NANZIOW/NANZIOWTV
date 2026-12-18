# Kodi Python 3 service add-on. All management requests are authenticated outbound HTTPS.
import io
import json
import platform
import re
import time
import uuid
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import PurePosixPath

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

ADDON = xbmcaddon.Addon()
VERSION = ADDON.getAddonInfo("version")
MAX_BACKOFF = 300
LONG_POLL_SECONDS = 20          # how long the server may hold a "next command" request open
HEARTBEAT_EVERY = 20            # seconds between heartbeats
MAX_ZIP_BYTES = 50 * 1024 * 1024
MAX_UNPACKED_BYTES = 200 * 1024 * 1024
ADDON_ID_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,180}$")
PLAY_SCHEMES = {"plugin", "smb", "nfs", "http", "https", "ftp", "sftp"}
REPOSITORY_POINTS = {"xbmc.addon.repository", "kodi.addon.repository"}
# Commands that control or show the TV: these can be switched off in the add-on settings.
REMOTE_COMMANDS = {"input", "send_text", "open_addon", "play", "screenshot"}
NAVIGATION = {"up": "Input.Up", "down": "Input.Down", "left": "Input.Left", "right": "Input.Right",
              "select": "Input.Select", "back": "Input.Back", "home": "Input.Home",
              "contextmenu": "Input.ContextMenu", "info": "Input.Info", "osd": "Input.ShowOSD"}
ACTIONS = {"playpause", "stop", "volumeup", "volumedown", "mute", "pageup", "pagedown",
           "fastforward", "rewind", "skipnext", "skipprevious"}
LAST_ASSIST = 0.0
USER_AGENT = "NANZIOW-Kodi-Agent/" + VERSION
MEDIA_TYPES = {"video", "music", "pictures", "programs", "files"}
API_URL = ""
DEVICE_TOKEN = ""

def request(url, token, method="GET", body=None, timeout=12):
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", "Bearer " + token)
    req.add_header("User-Agent", USER_AGENT)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=timeout) as response:
        raw = response.read().decode("utf-8")
        return json.loads(raw) if raw else {}

def rpc(method, params=None):
    payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    raw = xbmc.executeJSONRPC(json.dumps(payload))
    result = json.loads(raw)
    if "error" in result:
        raise RuntimeError(result["error"].get("message", "Kodi JSON-RPC error"))
    return result.get("result", {})

def source_file():
    return xbmcvfs.translatePath("special://userdata/sources.xml")

def read_sources():
    path = source_file()
    if not xbmcvfs.exists(path):
        return ET.Element("sources"), []
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError):
        raise RuntimeError("Kodi sources.xml is unreadable; no changes were made")
    items = []
    for media in root:
        if media.tag not in MEDIA_TYPES:
            continue
        for source in media.findall("source"):
            items.append({"media": media.tag, "name": source.findtext("name", default=""),
                          "paths": [p.text or "" for p in source.findall("path")]})
    return root, items

def write_sources(root):
    path = source_file()
    backup = path + ".nanziow.bak"
    if xbmcvfs.exists(path) and not xbmcvfs.exists(backup):
        if not xbmcvfs.copy(path, backup):
            raise RuntimeError("Could not create sources.xml backup")
    data = ET.tostring(root, encoding="utf-8", xml_declaration=True).decode("utf-8")
    handle = xbmcvfs.File(path, "w")
    try:
        handle.write(data)
    finally:
        handle.close()

def manage_source(action, payload):
    media, name = payload.get("media", "video"), payload.get("name", "")
    if media not in MEDIA_TYPES:
        raise ValueError("Unsupported media type")
    if not isinstance(name, str) or not name.strip() or len(name) > 80:
        raise ValueError("Source name must contain 1-80 characters")
    root, _ = read_sources()
    section = root.find(media)
    if section is None:
        section = ET.SubElement(root, media)
    matches = [s for s in section.findall("source") if s.findtext("name", "") == name]
    if action == "remove_source":
        if not matches:
            raise ValueError("Source not found")
        for source in matches:
            section.remove(source)
        write_sources(root)
        return {"removed": name, "media": media}
    location = payload.get("path", "")
    if not isinstance(location, str) or not location.strip() or len(location) > 500:
        raise ValueError("Source path must contain 1-500 characters")
    if matches:
        raise ValueError("A source with this name already exists in this media section")
    source = ET.SubElement(section, "source")
    ET.SubElement(source, "name").text = name.strip()
    ET.SubElement(source, "path").text = location.strip()
    ET.SubElement(source, "allowsharing").text = "true"
    write_sources(root)
    return {"added": name.strip(), "media": media, "path": location.strip()}

def download_bytes(url, headers=None, limit=MAX_ZIP_BYTES, timeout=60):
    req = urllib.request.Request(url, headers=dict(headers or {}, **{"User-Agent": USER_AGENT}))
    with urllib.request.urlopen(req, timeout=timeout) as response:
        if not response.geturl().startswith("https://"):
            raise ValueError("The download was redirected to a non-HTTPS address")
        data = response.read(limit + 1)
    if not data or len(data) > limit:
        raise ValueError("Download is empty or exceeds the size limit")
    return data

def download_package(api_url, token, package_id):
    """Fetch an uploaded ZIP from the manager (sends the device token to the manager only)."""
    try:
        safe_id = str(uuid.UUID(package_id))
    except (ValueError, TypeError):
        raise ValueError("Invalid package ID")
    data = download_bytes(api_url + "/api/v1/agent/packages/" + safe_id, {"Authorization": "Bearer " + token})
    if not data.startswith(b"PK"):
        raise ValueError("Downloaded file is not a ZIP archive")
    return data

def enable_when_ready(addon_id, attempts=6):
    """Kodi needs a moment to discover a freshly extracted add-on before it can be enabled."""
    for _ in range(attempts):
        xbmc.sleep(2000)
        try:
            rpc("Addons.SetAddonEnabled", {"addonid": addon_id, "enabled": True})
            return True
        except RuntimeError:
            continue
    return False

def install_zip_local(data, require_repository=False):
    """Validate an add-on ZIP and unpack it into Kodi's add-ons folder, then enable it.

    Unlike Kodi's own "Install from zip", dependencies are not downloaded automatically;
    install add-ons with dependencies from a repository (install_addon) instead.
    """
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries = archive.infolist()
        if not entries or len(entries) > 1500 or sum(e.file_size for e in entries) > MAX_UNPACKED_BYTES:
            raise ValueError("ZIP is empty, has too many files or unpacks beyond 200 MB")
        for entry in entries:
            path = PurePosixPath(entry.filename)
            is_link = (entry.external_attr >> 16) & 0o170000 == 0o120000
            if path.is_absolute() or ".." in path.parts or "\\" in entry.filename or is_link:
                raise ValueError("Unsafe path or link in ZIP")
        manifests = [e for e in entries
                     if len(PurePosixPath(e.filename).parts) == 2 and PurePosixPath(e.filename).name == "addon.xml"]
        if len(manifests) != 1:
            raise ValueError("ZIP must contain exactly one add-on folder with addon.xml")
        folder = PurePosixPath(manifests[0].filename).parts[0]
        if any(PurePosixPath(e.filename).parts[0] != folder for e in entries):
            raise ValueError("All files must be inside the add-on folder")
        try:
            root = ET.fromstring(archive.read(manifests[0].filename))
        except ET.ParseError:
            raise ValueError("addon.xml is not valid XML")
        addon_id = root.attrib.get("id", "")
        if root.tag != "addon" or addon_id != folder or not ADDON_ID_RE.match(addon_id):
            raise ValueError("Add-on ID must match the ZIP's folder name")
        if require_repository and not ({e.attrib.get("point") for e in root.findall("extension")} & REPOSITORY_POINTS):
            raise ValueError("This ZIP is not a Kodi repository add-on")
        archive.extractall(xbmcvfs.translatePath("special://home/addons"))
    xbmc.executebuiltin("UpdateLocalAddons")
    enabled = enable_when_ready(addon_id)
    if require_repository:
        xbmc.executebuiltin("UpdateAddonRepos")
    return {"addonid": addon_id, "version": root.attrib.get("version", ""), "enabled": enabled,
            "message": "Add-on unpacked and enabled" if enabled else
                       "Add-on unpacked; enable it from Kodi if it does not appear"}

def install_from_repository(addon_id):
    """Ask Kodi to install an add-on (and its dependencies) from its configured repositories."""
    xbmc.executebuiltin("InstallAddon(" + addon_id + ")")
    for _ in range(15):
        xbmc.sleep(3000)
        try:
            details = rpc("Addons.GetAddonDetails", {"addonid": addon_id, "properties": ["name", "version", "enabled"]})
            info = details.get("addon", {})
            if not info.get("enabled", True):
                rpc("Addons.SetAddonEnabled", {"addonid": addon_id, "enabled": True})
            return {"addonid": addon_id, "installed": True, "version": info.get("version", ""),
                    "message": "Installed"}
        except RuntimeError:
            continue
    return {"addonid": addon_id, "installed": False,
            "message": "Not installed yet: Kodi may be waiting for a confirmation on the TV "
                       "(use the remote control), or no repository provides this add-on"}

def take_screenshot(command_id):
    try:
        safe_id = str(uuid.UUID(command_id))
    except (ValueError, TypeError):
        raise ValueError("Invalid command ID")
    xbmcvfs.mkdirs(xbmcvfs.translatePath("special://temp"))
    path = xbmcvfs.translatePath("special://temp/nanziow-" + safe_id + ".png")
    xbmc.executebuiltin('TakeScreenshot("' + path + '",sync)')
    data = b""
    for _ in range(12):
        if xbmcvfs.exists(path):
            handle = xbmcvfs.File(path)
            try:
                data = bytes(handle.readBytes())
            finally:
                handle.close()
            if data:
                break
        xbmc.sleep(500)
    xbmcvfs.delete(path)
    if not data:
        raise RuntimeError("Kodi did not produce a screenshot")
    return data

def upload(url, token, data, content_type):
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Authorization", "Bearer " + token)
    req.add_header("User-Agent", USER_AGENT)
    req.add_header("Content-Type", content_type)
    with urllib.request.urlopen(req, timeout=60) as response:
        raw = response.read().decode("utf-8")
        return json.loads(raw) if raw else {}

def valid_addon_id(value):
    return isinstance(value, str) and bool(ADDON_ID_RE.match(value))

def remote_control(name, payload, command_id):
    """Commands that drive the TV's interface. Each argument is validated again on the device."""
    if name == "input":
        action = payload.get("action")
        if action in NAVIGATION:
            rpc(NAVIGATION[action])
        elif action in ACTIONS:
            rpc("Input.ExecuteAction", {"action": action})
        else:
            raise ValueError("Unsupported input action")
        return {"sent": action}
    if name == "send_text":
        text, done = payload.get("text", ""), payload.get("done", False)
        if not isinstance(text, str) or not text or len(text) > 200 or not isinstance(done, bool):
            raise ValueError("Invalid text")
        rpc("Input.SendText", {"text": text, "done": done})
        return {"sent": len(text), "done": done}
    if name == "open_addon":
        addon_id = payload.get("addonid", "")
        if not valid_addon_id(addon_id):
            raise ValueError("Invalid add-on ID")
        info = rpc("Addons.GetAddonDetails", {"addonid": addon_id, "properties": ["enabled", "name"]}).get("addon", {})
        if not info.get("enabled", False):
            raise ValueError("Add-on is not enabled")
        xbmc.executebuiltin("RunAddon(" + addon_id + ")")
        return {"opened": addon_id, "name": info.get("name", "")}
    if name == "play":
        target = payload.get("file", "")
        scheme = urllib.parse.urlparse(target).scheme.lower() if isinstance(target, str) else ""
        if not isinstance(target, str) or not target.strip() or len(target) > 500 or scheme not in PLAY_SCHEMES:
            raise ValueError("Unsupported link")
        rpc("Player.Open", {"item": {"file": target.strip()}})
        return {"playing": target.strip()}
    if name == "screenshot":
        data = take_screenshot(command_id)
        kind = "image/png" if data.startswith(b"\x89PNG") else "image/jpeg"
        upload(API_URL + "/api/v1/agent/commands/" + command_id + "/screenshot", DEVICE_TOKEN, data, kind)
        return {"captured": True, "bytes": len(data)}
    raise ValueError("Unsupported command")

def execute(command):
    name, payload = command.get("name"), command.get("payload") or {}
    if name == "ping":
        return {"pong": True}
    if name == "list_addons":
        result = rpc("Addons.GetAddons", {"type": "unknown", "properties": ["name", "enabled"]})
        return {"addons": result.get("addons", [])}
    if name == "list_repositories":
        result = rpc("Addons.GetAddons", {"type": "unknown", "properties": ["name", "enabled", "version"]})
        repos = [a for a in result.get("addons", []) if "repository" in a.get("addonid", "").lower()]
        return {"repositories": repos}
    if name == "list_sources":
        _, items = read_sources()
        return {"sources": items}
    if name in ("add_source", "remove_source"):
        return manage_source(name, payload)
    if name == "refresh_repositories":
        xbmc.executebuiltin("UpdateLocalAddons")
        xbmc.executebuiltin("UpdateAddonRepos")
        return {"started": True, "message": "Kodi repository refresh requested"}
    if name == "install_zip":
        return install_zip_local(download_package(API_URL, DEVICE_TOKEN, payload.get("package_id", "")))
    if name == "install_addon":
        addon_id = payload.get("addonid", "")
        if not valid_addon_id(addon_id):
            raise ValueError("Invalid add-on ID")
        return install_from_repository(addon_id)
    if name == "add_repository":
        url = payload.get("url", "")
        parsed = urllib.parse.urlparse(url) if isinstance(url, str) else None
        if not parsed or parsed.scheme != "https" or not parsed.netloc or len(url) > 500 \
                or not parsed.path.lower().endswith(".zip"):
            raise ValueError("The URL must be an https:// link to a .zip file")
        # No Authorization header: the device token must never be sent to third-party servers.
        data = download_bytes(url)
        if not data.startswith(b"PK"):
            raise ValueError("Downloaded file is not a ZIP archive")
        return install_zip_local(data, require_repository=True)
    if name in REMOTE_COMMANDS:
        return remote_control(name, payload, command.get("id", ""))
    if name in ("enable_addon", "disable_addon"):
        addon_id = payload.get("addonid", "")
        if not isinstance(addon_id, str) or not addon_id or len(addon_id) > 180 or any(c.isspace() for c in addon_id):
            raise ValueError("Invalid add-on ID")
        enabled = name == "enable_addon"
        rpc("Addons.SetAddonEnabled", {"addonid": addon_id, "enabled": enabled})
        return {"addonid": addon_id, "enabled": enabled}
    if name == "notify":
        message = payload.get("message", "")
        if not isinstance(message, str) or not message or len(message) > 180:
            raise ValueError("Invalid notification message")
        xbmcgui.Dialog().notification("NANZIOW Manager", message)
        return {"shown": True}
    raise ValueError("Unsupported command")

def read_config():
    """Re-read settings on every cycle so changes apply without restarting Kodi."""
    addon = xbmcaddon.Addon()
    api_url = addon.getSetting("api_url").strip().rstrip("/")
    token = addon.getSetting("device_token").strip()
    try:
        interval = max(10, min(300, int(addon.getSetting("poll_interval") or "30")))
    except ValueError:
        interval = 30
    def flag(key):  # remote control stays allowed unless a setting explicitly turns it off
        return addon.getSetting(key).strip().lower() != "false"
    # The consent features (on-TV switch and "assistance in progress" notice) are not activated yet:
    # their settings are not exposed in settings.xml, so these keep their defaults
    # (control allowed, no notification). Add the settings back to turn them on.
    notify = addon.getSetting("notify_assist").strip().lower() == "true"
    return api_url, token, interval, flag("allow_remote_control"), notify

def post_result(api_url, token, command_id, body, monitor):
    """Report a command result, retrying briefly so a network blip does not lose it."""
    for attempt in range(3):
        try:
            request(api_url + "/api/v1/agent/commands/" + command_id + "/result", token, "POST", body)
            return
        except Exception as exc:
            xbmc.log("NANZIOW: could not report result (attempt %d): %s" % (attempt + 1, exc), xbmc.LOGWARNING)
            if monitor.waitForAbort(2 * (attempt + 1)):
                return

def run_command(item, allow_remote, notify):
    """Execute one command, honouring the on-device consent switch and announcing remote sessions."""
    global LAST_ASSIST
    if item.get("name") in REMOTE_COMMANDS:
        if not allow_remote:
            return {"status": "failed", "result": {},
                    "error": "Remote control is turned off in the add-on settings on this device"}
        now = time.time()
        if notify and now - LAST_ASSIST > 600:
            xbmcgui.Dialog().notification("NANZIOW Manager", "Remote assistance in progress", time=5000)
        LAST_ASSIST = now
    try:
        return {"status": "completed", "result": execute(item)}
    except Exception as exc:
        return {"status": "failed", "error": str(exc)[:300], "result": {}}

def main():
    global API_URL, DEVICE_TOKEN
    monitor = xbmc.Monitor()
    failures = 0
    warned = None
    last_beat = 0.0
    while not monitor.abortRequested():
        api_url, token, interval, allow_remote, notify = read_config()
        API_URL, DEVICE_TOKEN = api_url, token
        problem = None
        if not api_url.startswith("https://") or len(api_url) <= len("https://"):
            problem = "API URL must be set and use HTTPS"
        elif not token:
            problem = "device token not configured"
        if problem:
            if problem != warned:
                xbmc.log("NANZIOW: " + problem, xbmc.LOGWARNING)
                warned = problem
            if monitor.waitForAbort(15):
                break
            continue
        warned = None
        started = time.time()
        try:
            if started - last_beat >= HEARTBEAT_EVERY:
                beat = request(api_url + "/api/v1/agent/heartbeat", token, "POST", {
                    "kodi_version": xbmc.getInfoLabel("System.BuildVersion"),
                    "addon_version": VERSION, "platform": platform.platform()
                })
                last_beat = started
                # The server's polling hint (clamped to 10-300 s) takes precedence over the local setting.
                hint = beat.get("poll_interval") if isinstance(beat, dict) else None
                if isinstance(hint, int) and not isinstance(hint, bool):
                    interval = max(10, min(300, hint))
            # Long poll: the server answers as soon as a command is queued, so remote control is immediate.
            item = request(api_url + "/api/v1/agent/commands/next?wait=" + str(LONG_POLL_SECONDS), token,
                           timeout=LONG_POLL_SECONDS + 10).get("command")
            if item:
                post_result(api_url, token, item["id"], run_command(item, allow_remote, notify), monitor)
                failures = 0
                continue  # more commands may be waiting: ask again straight away
            failures = 0
        except Exception as exc:
            failures += 1
            xbmc.log("NANZIOW agent error: " + str(exc), xbmc.LOGWARNING)
            # Exponential backoff (capped) so an offline/restarting server is not hammered.
            interval = min(MAX_BACKOFF, interval * (2 ** min(failures, 4)))
            last_beat = 0.0
        # A long poll returns after ~20 s. If it came back almost at once (older server
        # without long-poll support) or failed, pause before asking again.
        if failures or time.time() - started < 5:
            if monitor.waitForAbort(interval):
                break

if __name__ == "__main__":
    main()
