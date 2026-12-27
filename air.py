"""Apple France reconditionné. Lecture seule par défaut, alertes avec --notify."""
import json
import re
import sys
import urllib.request
from html import escape, unescape
from pathlib import Path
from urllib.parse import unquote
from concurrent.futures import ThreadPoolExecutor

import check
import air_history

ROOT = "https://www.apple.com/fr/shop/"
CATALOG = ROOT + "refurbished/mac/macbook-air"
STATE = Path("air-state.json")


def get(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Safari/537.36",
        "Accept-Language": "fr-FR,fr;q=0.9",
    })
    with urllib.request.urlopen(req, timeout=18) as response:
        return response.read().decode("utf-8")


def clean(html):
    html = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", "", html, flags=re.I | re.S)
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", html)).split())


def products(page):
    anchors = re.findall(r"""<a\b[^>]*?\bhref\s*=\s*['"](?:https://www.apple.com)?/fr/shop/product/([a-z0-9]+)/a\b([^'"]*)['"][^>]*>(.*?)</a>""", page, re.I | re.S)
    result = {}
    seen_mac = False
    for code, suffix, body in anchors:
        path = suffix.split("?")[0].split("#")[0]
        label = clean(body) + " " + unquote(path).replace("-", " ")
        if "mac" in label.lower():
            seen_mac = True
        match = re.search(r"macbook air 13 pouces.*?apple m(\d+)\b", label, re.I)
        if match and int(match[1]) >= 4:
            result[code.upper() + "/A"] = ROOT + "product/" + code + "/a" + path
    if not seen_mac:
        raise ValueError("Catalogue vide ou structure Apple inconnue")
    return result


def details(page):
    text = clean(page)
    ram = re.search(r"(\d+)\s*Go de mémoire unifiée", text, re.I)
    disk = re.search(r"SSD de\s*(\d+)\s*([GT])o", text, re.I)
    title = re.search(r"<h1\b[^>]*>(.*?)</h1>", page, re.I | re.S)
    if not (ram and disk and title):
        raise ValueError("Fiche Apple incomplète")
    model = re.search(r"macbook air 13 pouces.*?apple m(\d+)\b", clean(title[1]), re.I)
    if not model or int(model[1]) < 4:
        return None
    size = int(disk[1]) * (1024 if disk[2].upper() == "T" else 1)
    if int(ram[1]) < 24 or size not in (512, 1024):
        return None
    price = re.search(r"\b\d[\d ]*,\d\d\s*€", text.split(clean(title[1]), 1)[-1])
    return f"{clean(title[1])} · {ram[1]} Go · SSD {disk[1]} {disk[2]}o", (price[0] if price else "prix à vérifier")


def inspect(item):
    part, url = item
    spec = details(get(url))
    if not spec:
        return None
    data = json.loads(get(ROOT + "delivery-message?parts.0=" + part + "&mts.0=regular&mts.1=compact"))
    status = str(check.find(data, "isBuyable")).lower()
    if status not in ("true", "false"):
        raise ValueError("isBuyable absent ou invalide")
    if status == "true":
        return (*spec, url)


def is_midnight(offer):
    return "minuit" in offer[0].casefold()


def main(notify=False, record=False):
    links = products(get(CATALOG))
    previous = json.loads(STATE.read_text()) if STATE.exists() else {}
    current = {}
    errors = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        tasks = {p: pool.submit(inspect, (p, url)) for p, url in links.items()}
        for part, task in tasks.items():
            try:
                result = task.result()
                if result:
                    current[part] = list(result)
                    print(part, *result)
            except Exception as exc:
                errors.append(f"{part} : {exc}")
                if part in previous:
                    current[part] = previous[part]
    new = [v for k, v in current.items() if k not in previous]
    new.sort(key=lambda offer: (not is_midnight(offer), "SSD 1 To" not in offer[0]))
    print(f"{len(links)} références, {len(new)} nouveautés, {len(errors)} erreurs")
    if record and not errors:
        air_history.record(STATE.parent, current)
    if notify and new:
        rows = [f'<p><a href="{escape(url)}">{escape(name)}</a> — {escape(price)}</p>'
                for name, price, url in new]
        subject = "Apple France · MacBook Air 13″ reconditionné disponible"
        if is_midnight(new[0]):
            subject = "[Minuit] " + subject
        check.send_mail(subject, "".join(rows))
    if notify and previous != current:
        STATE.write_text(json.dumps(current, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    if errors:
        sys.exit("\n".join(errors))


if __name__ == "__main__":
    main("--notify" in sys.argv, "--record" in sys.argv)
