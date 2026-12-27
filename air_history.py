"""Historique local au dépôt, sans adresse mail ni secret."""
import json
import re
from datetime import datetime
from statistics import median
from zoneinfo import ZoneInfo

PARIS = ZoneInfo("Europe/Paris")


def elapsed(seconds):
    minutes = round(seconds / 60)
    return f"{minutes // 60} h {minutes % 60:02d}"


def model(title):
    chip = re.search(r"\bM\d+\b", title, re.I)
    return (chip[0].upper() if chip else "Air") + " · " + title.split(" · ", 1)[-1]


def report(records):
    active = {}
    starts = {}
    periods = {}
    arrivals = {}
    events = []
    for row in records:
        when = datetime.fromisoformat(row["at"])
        seen = row["offers"]
        for sku in sorted(active.keys() | seen.keys()):
            old, new = active.get(sku), seen.get(sku)
            name, price, _ = new or old
            group = model(name)
            times = arrivals.setdefault(group, [])
            durations = periods.setdefault(group, [])
            duration = "—"
            if old is None:
                starts[sku] = when
                if row is records[0]:
                    kind = "Déjà présent"
                else:
                    kind = "Arrivée"
                    if not times or times[-1] != when:
                        times.append(when)
            elif new is None:
                kind = "Retrait"
                start = starts.pop(sku)
                seconds = when.timestamp() - start.timestamp()
                duration = elapsed(seconds)
                if start.isoformat() == records[0]["at"]:
                    duration = "≥ " + duration
                else:
                    durations.append(seconds)
            elif new[1] != old[1]:
                kind = "Prix modifié"
                price = old[1] + " → " + new[1]
            else:
                continue
            label = name.replace("|", " ").replace("<", "&lt;").replace(">", "&gt;")
            events.append(f"| {when:%d/%m/%Y %H:%M} | {kind} | {sku} | {label} | {price} | {duration} |")
        active = seen

    first = datetime.fromisoformat(records[0]["at"])
    lines = ["# MacBook Air 13 pouces · Apple France reconditionné", "",
             f"Du {first:%d/%m/%Y %H:%M} au {when:%d/%m/%Y %H:%M} (Paris). "
             "Mise à jour à chaque changement et au premier relevé complet de la journée.", "",
             "## Fréquence par configuration", "",
             "| Configuration | Arrivées | Intervalle moyen | Durée médiane par référence |",
             "|---|---:|---:|---:|"]
    for group, dates in sorted(arrivals.items()):
        gap = "—"
        if len(dates) >= 2:
            gap = elapsed((dates[-1].timestamp() - dates[0].timestamp()) / (len(dates) - 1))
        typical = elapsed(median(periods[group])) if periods[group] else "—"
        lines.append(f"| {group} | {len(dates)} | {gap} | {typical} |")
    if not arrivals:
        lines.append("| Aucune offre observée | 0 | — | — |")
    lines += ["", "Les couleurs arrivées au même relevé comptent pour une arrivée. "
              "La médiane porte sur les périodes terminées dont le début a été observé. "
              "Les horaires correspondent aux détections. Un passage bref ou une interruption de la veille peut fausser les durées.",
              "", "## Historique des changements", "",
              "| Paris | Événement | Référence | Modèle | Prix | Durée observée |",
              "|---|---|---|---|---:|---:|", *reversed(events)]
    return "\n".join(lines) + "\n"


def record(folder, offers, now=None):
    now = (now or datetime.now(PARIS)).astimezone(PARIS)
    path = folder / "air-history.jsonl"
    summary = folder / "AIR.md"
    records = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
    if records and records[-1]["offers"] == offers and records[-1]["at"][:10] == now.date().isoformat():
        if not summary.exists():
            summary.write_text(report(records))
        return
    row = {"at": now.isoformat(timespec="seconds"), "offers": offers}
    records.append(row)
    result = report(records)
    with path.open("a", encoding="utf-8") as out:
        out.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    summary.write_text(result, encoding="utf-8")
