import sys
import os
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from recon.fuzzer import ParameterFuzzer


def _make_response(status_code, content=b"baseline body", text="baseline body"):
    response = MagicMock()
    response.status_code = status_code
    response.content = content
    response.text = text
    return response


class TestParameterFuzzerInit(unittest.TestCase):
    def test_initializes(self):
        fuzzer = ParameterFuzzer("https://example.com/api")
        self.assertIsNotNone(fuzzer)
        self.assertEqual(fuzzer.target_url, "https://example.com/api")

    def test_common_params_populated(self):
        fuzzer = ParameterFuzzer("https://example.com/api")
        self.assertIsInstance(fuzzer.common_params, list)
        self.assertGreater(len(fuzzer.common_params), 0)

    def test_fuzz_payloads_populated(self):
        fuzzer = ParameterFuzzer("https://example.com/api")
        self.assertIsInstance(fuzzer.fuzz_payloads, list)
        self.assertGreater(len(fuzzer.fuzz_payloads), 0)

    def test_rejects_non_http_scheme(self):
        with self.assertRaises(ValueError):
            ParameterFuzzer("ftp://example.com")

    def test_rejects_url_without_hostname(self):
        with self.assertRaises(ValueError):
            ParameterFuzzer("https://")


class TestParameterFuzzerGetBaseline(unittest.TestCase):
    def test_baseline_cached_after_first_call(self):
        fuzzer = ParameterFuzzer("https://example.com/api")
        mock_resp = _make_response(200)
        with patch.object(fuzzer.session, "get", return_value=mock_resp) as mock_get:
            fuzzer.get_baseline()
            fuzzer.get_baseline()
            mock_get.assert_called_once()  # second call should use cache

    def test_baseline_returns_none_on_timeout(self):
        import requests
        fuzzer = ParameterFuzzer("https://example.com/api")
        with patch.object(fuzzer.session, "get", side_effect=requests.exceptions.Timeout):
            result = fuzzer.get_baseline()
        self.assertIsNone(result)

    def test_baseline_returns_none_on_connection_error(self):
        import requests
        fuzzer = ParameterFuzzer("https://example.com/api")
        with patch.object(
            fuzzer.session, "get", side_effect=requests.exceptions.ConnectionError
        ):
            result = fuzzer.get_baseline()
        self.assertIsNone(result)


class TestParameterFuzzerFuzzParameter(unittest.TestCase):
    def test_detects_status_code_change(self):
        fuzzer = ParameterFuzzer("https://example.com/api")
        baseline = _make_response(200, b"ok")
        changed = _make_response(500, b"error")

        # Baseline on first call, changed on subsequent calls
        call_count = {"n": 0}

        def side_effect(*args, **kwargs):
            call_count["n"] += 1
            return baseline if call_count["n"] == 1 else changed

        with patch.object(fuzzer.session, "get", side_effect=side_effect):
            result = fuzzer.fuzz_parameter("id", location="query")

        self.assertIsNotNone(result)
        self.assertEqual(result["param"], "id")
        reasons = [r["reason"] for r in result["interesting_responses"]]
        self.assertIn("status_code_change", reasons)

    def test_detects_error_pattern_in_response(self):
        fuzzer = ParameterFuzzer("https://example.com/api")
        # Use same-length content so length_change check doesn't fire first
        body = b"x" * 50
        error_text = "x" * 46 + " sql"  # same byte length, contains "sql"
        baseline = _make_response(200, body, text=body.decode())
        error_resp = _make_response(200, body, text=error_text)

        call_count = {"n": 0}

        def side_effect(*args, **kwargs):
            call_count["n"] += 1
            return baseline if call_count["n"] == 1 else error_resp

        with patch.object(fuzzer.session, "get", side_effect=side_effect):
            result = fuzzer.fuzz_parameter("q", location="query")

        self.assertIsNotNone(result)
        reasons = [r["reason"] for r in result["interesting_responses"]]
        self.assertIn("error_pattern", reasons)

    def test_returns_none_when_no_interesting_responses(self):
        fuzzer = ParameterFuzzer("https://example.com/api")
        baseline = _make_response(200, b"ok", text="ok")
        with patch.object(fuzzer.session, "get", return_value=baseline):
            result = fuzzer.fuzz_parameter("name", location="query")
        self.assertIsNone(result)

    def test_returns_none_when_baseline_unavailable(self):
        import requests
        fuzzer = ParameterFuzzer("https://example.com/api")
        with patch.object(
            fuzzer.session, "get", side_effect=requests.exceptions.ConnectionError
        ):
            result = fuzzer.fuzz_parameter("id")
        self.assertIsNone(result)


class TestParameterFuzzerFuzzCommonParams(unittest.TestCase):
    def test_fuzz_common_params_collects_results(self):
        fuzzer = ParameterFuzzer("https://example.com/api", max_threads=2)
        baseline = _make_response(200, b"ok", text="ok")
        changed = _make_response(500, b"error", text="error")

        call_count = {"n": 0}

        def side_effect(*args, **kwargs):
            call_count["n"] += 1
            return baseline if call_count["n"] == 1 else changed

        with patch.object(fuzzer.session, "get", side_effect=side_effect):
            results = fuzzer.fuzz_common_params()

        self.assertIsInstance(results, list)
        self.assertEqual(fuzzer.discovered_params, results)

    def test_fuzz_common_params_returns_empty_when_baseline_fails(self):
        import requests
        fuzzer = ParameterFuzzer("https://example.com/api")
        with patch.object(
            fuzzer.session, "get", side_effect=requests.exceptions.ConnectionError
        ):
            results = fuzzer.fuzz_common_params()
        self.assertEqual(results, [])


class TestParameterFuzzerClose(unittest.TestCase):
    def test_close_closes_session(self):
        fuzzer = ParameterFuzzer("https://example.com/api")
        with patch.object(fuzzer.session, "close") as mock_close:
            fuzzer.close()
            mock_close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
