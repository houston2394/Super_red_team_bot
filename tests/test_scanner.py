import sys
import os
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from recon.scanner import EndpointScanner


class TestEndpointScannerInit(unittest.TestCase):
    def test_initializes(self):
        scanner = EndpointScanner("https://example.com")
        self.assertIsNotNone(scanner)
        self.assertEqual(scanner.base_url, "https://example.com")

    def test_normalizes_trailing_slash(self):
        scanner = EndpointScanner("https://example.com/")
        self.assertEqual(scanner.base_url, "https://example.com")

    def test_common_paths_list_populated(self):
        scanner = EndpointScanner("https://example.com")
        self.assertIsInstance(scanner.common_paths, list)
        self.assertGreater(len(scanner.common_paths), 0)

    def test_rejects_non_http_scheme(self):
        with self.assertRaises(ValueError):
            EndpointScanner("ftp://example.com")

    def test_rejects_url_without_hostname(self):
        with self.assertRaises(ValueError):
            EndpointScanner("https://")


class TestEndpointScannerScanPath(unittest.TestCase):
    def _make_scanner(self):
        return EndpointScanner("https://example.com", timeout=5)

    def _mock_response(self, status_code, content=b"body", headers=None):
        response = MagicMock()
        response.status_code = status_code
        response.content = content
        _h = headers or {}
        mock_headers = MagicMock()
        mock_headers.get = lambda key, default="": _h.get(key, default)
        response.headers = mock_headers
        return response

    def test_scan_path_returns_info_on_200(self):
        scanner = self._make_scanner()
        mock_resp = self._mock_response(200, b"hello", {"Content-Type": "text/html"})
        with patch.object(scanner.session, "get", return_value=mock_resp):
            result = scanner.scan_path("/admin")
        self.assertIsNotNone(result)
        self.assertEqual(result["status_code"], 200)
        self.assertEqual(result["path"], "/admin")

    def test_scan_path_returns_info_on_301(self):
        scanner = self._make_scanner()
        mock_resp = self._mock_response(301, headers={"Location": "/admin/"})
        with patch.object(scanner.session, "get", return_value=mock_resp):
            result = scanner.scan_path("/admin")
        self.assertIsNotNone(result)
        self.assertEqual(result["redirects_to"], "/admin/")

    def test_scan_path_returns_none_on_404(self):
        scanner = self._make_scanner()
        mock_resp = self._mock_response(404)
        with patch.object(scanner.session, "get", return_value=mock_resp):
            result = scanner.scan_path("/notfound")
        self.assertIsNone(result)

    def test_scan_path_handles_timeout_gracefully(self):
        import requests
        scanner = self._make_scanner()
        with patch.object(scanner.session, "get", side_effect=requests.exceptions.Timeout):
            result = scanner.scan_path("/admin")
        self.assertIsNone(result)

    def test_scan_path_handles_connection_error_gracefully(self):
        import requests
        scanner = self._make_scanner()
        with patch.object(scanner.session, "get", side_effect=requests.exceptions.ConnectionError):
            result = scanner.scan_path("/admin")
        self.assertIsNone(result)


class TestEndpointScannerScanCommonPaths(unittest.TestCase):
    def test_scan_common_paths_collects_results(self):
        scanner = EndpointScanner("https://example.com", max_threads=2)
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.content = b"ok"
        mock_headers = MagicMock()
        mock_headers.get = lambda k, d="": d
        mock_resp.headers = mock_headers

        with patch.object(scanner.session, "get", return_value=mock_resp):
            results = scanner.scan_common_paths()

        self.assertIsInstance(results, list)
        self.assertGreater(len(results), 0)
        self.assertEqual(scanner.discovered_endpoints, results)

    def test_scan_common_paths_returns_empty_when_all_404(self):
        scanner = EndpointScanner("https://example.com", max_threads=2)
        mock_resp = MagicMock()
        mock_resp.status_code = 404
        mock_resp.content = b""
        mock_headers = MagicMock()
        mock_headers.get = lambda k, d="": d
        mock_resp.headers = mock_headers

        with patch.object(scanner.session, "get", return_value=mock_resp):
            results = scanner.scan_common_paths()

        self.assertEqual(results, [])


class TestEndpointScannerClose(unittest.TestCase):
    def test_close_closes_session(self):
        scanner = EndpointScanner("https://example.com")
        with patch.object(scanner.session, "close") as mock_close:
            scanner.close()
            mock_close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
