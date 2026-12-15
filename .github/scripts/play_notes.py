"""Publish only public listing notes. No Play Console credentials required."""
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import urllib.request

PACKAGE = "com.halildikisli.maasvemesai"
OUTPUT = Path("android-release-notes.json")


def parse(page, package=PACKAGE):
    match = re.search(r"""AF_initDataCallback\(\{key: ['"]ds:5['"].*?data:(.*?),\s*sideChannel:""", page, re.S)
    if not match:
        raise ValueError("Play listing data missing")
    payload = json.loads(match[1])[1]
    if payload[3]["12"][0][0] != package:
        raise ValueError("Unexpected app")
    data = payload[2]

    def field(n):
        if isinstance(data[-1], dict) and str(n) in data[-1]:
            return data[-1][str(n)]
        return data[n - 1] if n <= len(data) and not isinstance(data[n - 1], dict) else None

    version = field(141)[0][0][0]
    if not re.fullmatch(r"\d+(?:\.\d+){1,3}", version):
        raise ValueError("Unexpected version")
    notes = field(145)
    if not notes:
        return version, ""
    body = re.sub(r"<br\s*/?>", "\n", notes[1][1], flags=re.I)
    return version, html.unescape(re.sub(r"<[^>]+>", "", body)).strip()[:2000]


def fetch(country):
    url = f"https://play.google.com/store/apps/details?id={PACKAGE}&hl=en&gl={country}"
    with urllib.request.urlopen(url, timeout=20) as response:
        return parse(response.read().decode("utf-8"))


def sync():
    previous = json.loads(OUTPUT.read_text()) if OUTPUT.exists() else {}
    versions = {}
    for country in ("US", "GB", "TR"):
        try:
            version, body = fetch(country)
        except Exception as exc:
            print(country, "lookup failed", exc)
            continue
        print(country, version, len(body), "characters")
        # Regional caches can serve different releases. Keep the first nonempty
        # English notes per version, then pick the newest version across regions.
        if not versions.get(version):
            versions[version] = body
    if not versions:
        raise RuntimeError("No valid Play responses")
    key = lambda v: tuple(map(int, v.split(".")))
    latest = max(versions, key=key)
    if previous and key(previous["version"]) > key(latest):
        return
    body = versions[latest]
    if not body and previous.get("version") == latest:
        body = previous["notes"].get("en-US", "")
    result = {"version": latest, "notes": {"en-US": body} if body else {}}
    OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    # A monthly record makes prolonged gaps in successful checks visible.
    month = datetime.now(timezone.utc).strftime("%Y-%m")
    Path(".github/play-check.txt").write_text(f"{month}  {PACKAGE}  {latest}\n")


if __name__ == "__main__":
    sync()
