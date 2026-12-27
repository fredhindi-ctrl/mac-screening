import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import air

NAME = "MacBook Air 13 pouces reconditionné avec puce Apple M4"
PAGE = f"<h1>{NAME}</h1>1 449,00 € 24&nbsp;Go de mémoire unifiée SSD de 1 To"
CAT = f'<a href="/fr/shop/product/test4f/a?fnode=test">{NAME}</a>'


class AirTests(unittest.TestCase):
    def test_filter(self):
        self.assertEqual(air.details(PAGE)[1], "1 449,00 €")
        self.assertTrue(air.details(PAGE.replace("1 To", "512 Go")))
        for old, new in [("24", "16"), ("1 To", "256 Go"), ("M4", "M3"), ("13", "15"), ("Air", "Pro")]:
            self.assertIsNone(air.details(PAGE.replace(old, new)))
        self.assertIn("TEST4F/A", air.products(CAT))
        self.assertFalse(air.products(CAT.replace("13", "15")))
        with self.assertRaises(ValueError):
            air.products("error")

    def test_m5_24gb_1tb(self):
        catalog = CAT.replace("M4", "M5").replace("test4f", "test5f")
        page = PAGE.replace("M4", "M5")
        with tempfile.TemporaryDirectory() as d, patch.object(air, "STATE", Path(d)/"state"), \
                patch.object(air, "get", side_effect=[catalog, page, '{"isBuyable":true}'] * 2), \
                patch.object(air.check, "send_mail") as mail:
            air.main(True)
            air.main(True)
            mail.assert_called_once()
            html = mail.call_args.args[1]
            for field in ("M5", "24 Go", "SSD 1 To", "/product/test5f/a"):
                self.assertIn(field, html)

    def test_alert(self):
        status = 'true'

        def fake(url):
            if url == air.CATALOG:
                return CAT
            if 'delivery-message' in url:
                return '{"isBuyable":' + status + '}'
            return PAGE

        with tempfile.TemporaryDirectory() as d, patch.object(air, "STATE", Path(d)/"state"), \
                patch.object(air, "get", fake), patch.object(air.check, "send_mail") as mail:
            air.main()
            mail.assert_not_called()
            air.main(True)
            air.main(True)
            mail.assert_called_once()
            status = 'null'
            with self.assertRaises(SystemExit):
                air.main(True)
            status = 'true'
            air.main(True)
            mail.assert_called_once()
            status = 'false'
            air.main(True)
            status = 'true'
            air.main(True)
            self.assertEqual(mail.call_count, 2)

    def test_history(self):
        from datetime import datetime, timedelta, timezone
        from air_history import record
        start = datetime(2026, 12, 1, 8, tzinfo=timezone.utc)
        offer = [NAME + " · 24 Go · SSD 1 To", "1 449,00 €", "url"]
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            def scan(minutes, offers):
                record(folder, offers, start + timedelta(minutes=minutes))
            scan(0, {})
            scan(10, {"A": offer, "B": offer})
            scan(20, {"A": offer, "B": offer})
            scan(30, {"A": [offer[0], "1 429,00 €", "url"]})
            scan(50, {})
            scan(130, {"B": offer})
            result = (folder / "AIR.md").read_text()
            self.assertIn("Prix modifié", result)
            self.assertIn("| 2 | 2 h 00 | 0 h 30 |", result)
            self.assertEqual(len((folder / "air-history.jsonl").read_text().splitlines()), 5)

    def test_incomplete_scan(self):
        with patch.object(air, "get", side_effect=[CAT, ValueError("indisponible")]), \
                patch.object(air.air_history, "record") as record:
            with self.assertRaises(SystemExit):
                air.main(record=True)
            record.assert_not_called()

    def test_midnight_first(self):
        def offer(color, disk):
            return [f"{NAME} – {color} · 24 Go · SSD {disk}", "1 449,00 €", "url"]

        offers = {"a": offer("Argent", "1 To"), "b": offer("Minuit", "512 Go"),
                  "c": offer("Minuit", "1 To")}
        with tempfile.TemporaryDirectory() as d, patch.object(air, "STATE", Path(d)/"state"), \
                patch.object(air, "get", return_value=CAT), \
                patch.object(air, "products", return_value=offers), \
                patch.object(air, "inspect", side_effect=lambda item: item[1]), \
                patch.object(air.check, "send_mail") as mail:
            air.main(True)
            subject, html = mail.call_args.args
            self.assertIn("[Minuit]", subject)
            self.assertLess(html.index(offers["c"][0]), html.index(offers["b"][0]))
            self.assertLess(html.index(offers["b"][0]), html.index(offers["a"][0]))
            offers["d"] = offer("Bleu ciel", "1 To")
            air.main(True)
            self.assertNotIn("[Minuit]", mail.call_args.args[0])
            self.assertIn("Bleu ciel", mail.call_args.args[1])
