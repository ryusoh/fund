import json
import runpy
import unittest
from datetime import datetime, timezone
from unittest.mock import ANY, MagicMock, patch

import pytest

from scripts.dev.dev_server import NoCacheHandler, _paper_timing


class TestDevServer(unittest.TestCase):
    @patch('http.server.SimpleHTTPRequestHandler.end_headers')
    def test_nocachehandler_end_headers(self, mock_super_end_headers):
        with patch('http.server.SimpleHTTPRequestHandler.__init__', return_value=None):
            handler = NoCacheHandler(None, None, None)
            handler.send_header = MagicMock()
            handler.end_headers()

            handler.send_header.assert_called_with(
                "Cache-Control", "no-store, no-cache, must-revalidate, max-age=0"
            )
            mock_super_end_headers.assert_called_once()

    @patch('scripts.dev.dev_server.http.server.ThreadingHTTPServer')
    @patch('sys.argv', ['dev_server.py'])
    def test_main_default_port(self, mock_server):
        mock_server_instance = MagicMock()
        mock_server.return_value.__enter__.return_value = mock_server_instance

        with patch('builtins.print') as mock_print:
            runpy.run_path("scripts/dev/dev_server.py", run_name="__main__")

        mock_server.assert_called_with(("127.0.0.1", 8000), ANY)
        self.assertEqual(mock_server.call_args[0][1].__name__, "NoCacheHandler")
        mock_server_instance.serve_forever.assert_called_once()
        mock_print.assert_called_with("Dev server at http://127.0.0.1:8000  (no-cache)", flush=True)

    @patch('scripts.dev.dev_server.http.server.ThreadingHTTPServer')
    @patch('sys.argv', ['dev_server.py', '0'])
    def test_reports_assigned_port(self, mock_server):
        mock_server.return_value.__enter__.return_value.server_port = 43000
        with patch('builtins.print') as output:
            runpy.run_path("scripts/dev/dev_server.py", run_name="__main__")
        mock_server.assert_called_with(("127.0.0.1", 0), ANY)
        output.assert_called_once_with(
            "Dev server at http://127.0.0.1:43000  (no-cache)", flush=True
        )

    @patch('scripts.dev.dev_server.http.server.ThreadingHTTPServer')
    @patch('sys.argv', ['dev_server.py', '9000'])
    def test_main_custom_port(self, mock_server):
        mock_server_instance = MagicMock()
        mock_server.return_value.__enter__.return_value = mock_server_instance

        with patch('builtins.print') as mock_print:
            runpy.run_path("scripts/dev/dev_server.py", run_name="__main__")

        mock_server.assert_called_with(("127.0.0.1", 9000), ANY)
        self.assertEqual(mock_server.call_args[0][1].__name__, "NoCacheHandler")
        mock_server_instance.serve_forever.assert_called_once()
        mock_print.assert_called_with("Dev server at http://127.0.0.1:9000  (no-cache)", flush=True)


def test_private_timing_projection(tmp_path):
    from scripts.analysis.valuation_cycle import _save

    now = datetime(2026, 1, 12, 12, tzinfo=timezone.utc)
    entry = "2026-01-12"
    past = "2026-01-05"
    due = "2026-01-20"
    orders = {
        s: {"amount": 0.01, "parent": f"{entry}/{s}/baseC"} for s in ["FULL", "SPLIT", "NO_DATA"]
    }
    orders["TRIM"] = {"amount": -0.02}
    orders["SECOND"] = {"amount": 0.02, "parent": f"{past}/SECOND/baseC"}
    pending = {
        "SPLIT": {"parent": orders["SPLIT"]["parent"], "due": due},
        "LATER": {"parent": f"{past}/LATER/baseC", "due": due},
    }
    plan = {
        "entry": entry,
        "version": "timing-v1",
        "signals": {
            "SPLIT": {
                "proxy": "ETF",
                "stock": 0.0,
                "sector": 0.125,
                "start": "2025-12-10",
                "through": "2026-01-09",
            },
            "FULL": {"proxy": "ETF", "stock": 0.02, "sector": 0.02},
            "NO_DATA": {"fallback": "missing quotes"},
            "LATER": {"fallback": "missing quotes"},
        },
        "schedules": {"baseC": {"orders": orders, "pending": pending}},
    }
    path = tmp_path / "plans" / f"{entry}_{entry}.json"
    record = _save(path, plan)
    report = {
        "entry": entry,
        "asOf": now.isoformat(),
        "version": "timing-v1",
        "researchOnly": True,
        "livePromotion": False,
        "gap": None,
        "planDigest": record["digest"],
    }
    latest = tmp_path / "latest.json"
    _save(latest, report)
    expected = {
        "entry": entry,
        "expires": "2026-01-12T12:00:00-05:00",
        "cues": {
            "SPLIT": {
                "kind": "split",
                "due": due,
                "sector": "ETF",
                "gap": -12.5,
                "start": "2025-12-10",
                "through": "2026-01-09",
            },
            "FULL": {"kind": "full", "sector": "ETF", "gap": 0},
            "LATER": {"kind": "wait", "due": due},
            "SECOND": {"kind": "balance"},
        },
    }
    assert _paper_timing(tmp_path, now) == expected
    assert _paper_timing(tmp_path, now.replace(hour=17)) == {}
    # On a half day, the noon cutoff still precedes the 1 pm close.
    early = datetime(2026, 11, 27, 19, tzinfo=timezone.utc)
    _save(
        latest,
        report | {"entry": "2026-11-27", "asOf": early.replace(hour=12).isoformat()},
        replace=True,
    )
    assert _paper_timing(tmp_path, early) == {}
    _save(latest, report, replace=True)
    assert _paper_timing(tmp_path, now.replace(hour=10)) == {}
    for change in (
        {"planDigest": "other"},
        {"gap": "missing mark"},
        {"entry": None},
        {"livePromotion": True},
    ):
        _save(latest, report | change, replace=True)
        assert _paper_timing(tmp_path, now) == {}
    _save(latest, report, replace=True)
    record["snapshot"]["signals"]["FULL"]["sector"] = 0.4
    path.write_text(json.dumps(record))
    with pytest.raises(ValueError, match="Invalid snapshot"):
        _paper_timing(tmp_path, now)


def test_timing_route_same_origin_only():
    with patch('http.server.SimpleHTTPRequestHandler.__init__', return_value=None):
        handler = NoCacheHandler(None, None, None)
    handler.directory = "."
    handler.server = MagicMock(server_port=8123)
    handler.path = "/__fund/timing"
    handler.send_error = MagicMock()
    handler.send_response = MagicMock()
    handler.send_header = MagicMock()
    handler.end_headers = MagicMock()
    handler.wfile = MagicMock()
    for host, origin in (("elsewhere.test:8123", "same-origin"), ("localhost:8123", "cross-site")):
        handler.headers = {"Host": host, "Sec-Fetch-Site": origin}
        handler.do_GET()
        handler.send_error.assert_called_with(404)
    handler.wfile.write.assert_not_called()
    handler.headers = {"Host": "localhost:8123", "Sec-Fetch-Site": "same-origin"}
    with patch(
        'scripts.dev.dev_server._paper_timing', side_effect=[FileNotFoundError(), {"cues": {}}]
    ):
        handler.do_GET()
        handler.wfile.write.assert_called_once_with(b'{}')
        handler.do_GET()
        handler.wfile.write.assert_called_with(b'{"cues": {}}')
    handler.path = "/terminal/"
    with patch('http.server.SimpleHTTPRequestHandler.do_GET') as static:
        handler.do_GET()
        static.assert_called_once()


def test_private_ledger_is_not_a_static_asset(tmp_path):
    folder = tmp_path / ".agents/state"
    folder.mkdir(parents=True)
    ledger = folder / "private.json"
    ledger.write_text("{}")
    (tmp_path / "alias").symlink_to(ledger)
    with patch('http.server.SimpleHTTPRequestHandler.__init__', return_value=None):
        handler = NoCacheHandler(None, None, None)
    handler.directory = str(tmp_path)
    handler.send_error = MagicMock()
    with patch("http.server.SimpleHTTPRequestHandler.send_head", return_value=None) as static:
        for path in ["/.agents/state/", "/%2Eagents/state/private.json?x=1", "/alias"]:
            handler.path = path
            handler.do_HEAD()
            handler.do_GET()
        assert handler.send_error.call_count == 6
        static.assert_not_called()
        handler.path = "/terminal/"
        handler.do_HEAD()
        static.assert_called_once()


if __name__ == '__main__':
    unittest.main()
