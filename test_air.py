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
