import datetime
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "fetch_swift_news.py"
SPEC = importlib.util.spec_from_file_location("fetch_swift_news", SCRIPT)
news = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(news)
NOW = datetime.datetime(2026, 12, 5, 15, 14, tzinfo=datetime.timezone.utc)


def entry(title, published, **extra):
    return {"title": title, "published": published, **extra}


class FeedTests(unittest.TestCase):
    def test_excludes_old_news_even_when_relevant(self):
        entries = [
            entry("ISO 20022 payment standards", "2025-01-27T12:20:00Z",
                  updated="2026-12-05T00:00:00Z"),
            entry("FedNow’s Instant Cross-Border Payment Capabilities to Launch Jan. 4",
                  "2026-12-04T19:55:56-05:00"),
        ]
        feed = news.build_feed(NOW, lambda _: entries)
        self.assertEqual(feed["count"], 1)
        self.assertIn("FedNow", feed["articles"][0]["title"])
        self.assertEqual(feed["articles"][0]["published"], "2026-12-05T00:55:56Z")

    def test_excludes_unrelated_news_even_if_fresh(self):
        self.assertFalse(news.is_relevant(
            "Arabica Coffee Prices Hit Record", "Tariffs and economic sanctions on Colombia."
        ))
        self.assertFalse(news.is_relevant(
            "Russia's Crude Exports Fairly Stable Despite U.S. Sanctions"
        ))
        self.assertFalse(news.is_relevant("Taylor Swift announces a new album"))
        self.assertTrue(news.is_relevant("Sanctions screening for cross-border payments"))
        self.assertTrue(news.is_relevant(
            "Bank of England Presses Lenders to Adopt Post-Quantum Cryptography Fast"
        ))
        self.assertTrue(news.is_relevant("Consultation opens for CBPR+"))

    def test_invalid_future_and_boundary_dates(self):
        entries = [
            entry("FedNow missing date", ""),
            entry("FedNow invalid date", "not a date"),
            entry("FedNow incomplete date", "15:13"),
            entry("FedNow future date", "2026-12-05T15:15:00Z"),
            entry("FedNow just outside window", "2026-11-05T15:13:59Z"),
            entry("FedNow at the cutoff", "2026-11-05T15:14:00Z"),
        ]
        feed = news.build_feed(NOW, lambda _: entries)
        self.assertEqual([a["title"] for a in feed["articles"]], ["FedNow at the cutoff"])

    def test_main_writes_json(self):
        entries = [
            entry("FedNow launches", "2026-12-05T00:00:00Z"),
            entry("Crude rises on sanctions", "2026-12-05T01:00:00Z"),
        ]
        requests = SimpleNamespace(get=lambda *args, **kwargs: SimpleNamespace(
            raise_for_status=lambda: None,
            content=b"mock RSS",
        ))
        feedparser = SimpleNamespace(parse=lambda _: SimpleNamespace(entries=entries))
        with tempfile.TemporaryDirectory() as tmp, patch.dict(sys.modules, {
            "requests": requests, "feedparser": feedparser,
        }), patch.object(news.datetime, "datetime", wraps=news.datetime.datetime) as clock:
            clock.now.return_value = NOW
            original_cwd = Path.cwd()
            try:
                os.chdir(tmp)
                news.main()
                result = json.loads(Path("swift-news.json").read_text(encoding="utf-8"))
            finally:
                os.chdir(original_cwd)
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["updated"], "05 Dec 2026, 15:14 UTC")
        self.assertEqual(result["articles"][0]["title"], "FedNow launches")
        self.assertNotIn("_pri", result["articles"][0])


if __name__ == "__main__":
    unittest.main()
