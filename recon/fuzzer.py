import logging
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Dict, Optional
from urllib.parse import urlparse

import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

logger = logging.getLogger(__name__)


def _validate_url(url: str) -> None:
    """Raise ValueError if the URL scheme or hostname is invalid."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"Invalid URL scheme '{parsed.scheme}': only http/https allowed")
    if not parsed.hostname:
        raise ValueError(f"URL has no hostname: {url}")


class ParameterFuzzer:
    COMMON_PARAMS = [
        "id",
        "user_id",
        "userId",
        "uid",
        "name",
        "username",
        "user",
        "email",
        "mail",
        "token",
        "api_key",
        "key",
        "page",
        "limit",
        "offset",
        "search",
        "query",
        "q",
        "file",
        "path",
        "url",
        "redirect",
        "return",
        "next",
        "callback",
        "jsonp",
        "debug",
        "test",
        "dev",
        "admin",
        "role",
        "action",
        "cmd",
        "command",
        "sort",
        "order",
        "orderby",
        "format",
        "type",
        "data",
        "content",
        "body",
    ]

    FUZZ_PAYLOADS = [
        "1",
        "0",
        "-1",
        "999999",
        "test",
        "admin",
        "true",
        "false",
        "'",
        '"',
        "<>",
        "../",
        "${test}",
        "{{test}}",
        "",
        "null",
        "undefined",
    ]

    def __init__(
        self,
        target_url: str,
        timeout: int = 10,
        max_threads: int = 3,
        verify_ssl: bool = False,
    ):
        _validate_url(target_url)
        self.target_url = target_url
        self.timeout = timeout
        self.max_threads = max_threads
        self.verify_ssl = verify_ssl
        self.discovered_params: List[Dict] = []
        self.common_params = self.COMMON_PARAMS.copy()
        self.fuzz_payloads = self.FUZZ_PAYLOADS.copy()
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "Mozilla/5.0 (RedTeam Fuzzer/1.0)"})
        self.baseline_response: Optional[requests.Response] = None

    def get_baseline(self) -> Optional[requests.Response]:
        if self.baseline_response:
            return self.baseline_response
        try:
            response = self.session.get(
                self.target_url, timeout=self.timeout, verify=self.verify_ssl
            )
            self.baseline_response = response
            logger.info("Baseline: %d (%d bytes)", response.status_code, len(response.content))
            return response
        except requests.exceptions.Timeout:
            logger.error("Timeout getting baseline from %s", self.target_url)
            return None
        except requests.exceptions.ConnectionError as e:
            logger.error("Connection error getting baseline: %s", e)
            return None

    def fuzz_parameter(
        self, param_name: str, location: str = "query"
    ) -> Optional[Dict]:
        interesting_responses = []
        baseline = self.get_baseline()
        if not baseline:
            return None

        baseline_length = len(baseline.content)
        baseline_status = baseline.status_code

        for payload in self.fuzz_payloads:
            try:
                if location == "query":
                    params = {param_name: payload}
                    response = self.session.get(
                        self.target_url,
                        params=params,
                        timeout=self.timeout,
                        verify=self.verify_ssl,
                    )
                elif location == "body":
                    data = {param_name: payload}
                    response = self.session.post(
                        self.target_url,
                        data=data,
                        timeout=self.timeout,
                        verify=self.verify_ssl,
                    )
                else:
                    continue

                response_length = len(response.content)

                if response.status_code != baseline_status:
                    interesting_responses.append(
                        {
                            "payload": payload,
                            "status_code": response.status_code,
                            "reason": "status_code_change",
                        }
                    )
                    logger.info("%s=%s -> Status: %d", param_name, payload, response.status_code)
                elif abs(response_length - baseline_length) > baseline_length * 0.1:
                    interesting_responses.append(
                        {
                            "payload": payload,
                            "length_diff": response_length - baseline_length,
                            "reason": "length_change",
                        }
                    )
                    logger.info(
                        "%s=%s -> Length diff: %d",
                        param_name,
                        payload,
                        response_length - baseline_length,
                    )
                elif any(
                    err in response.text.lower()
                    for err in ["error", "exception", "warning", "sql", "syntax"]
                ):
                    interesting_responses.append(
                        {"payload": payload, "reason": "error_pattern"}
                    )
                    logger.info("%s=%s -> Error pattern detected", param_name, payload)

                time.sleep(0.1)
            except requests.exceptions.Timeout:
                logger.warning("Timeout fuzzing %s=%s", param_name, payload)
                continue
            except requests.exceptions.ConnectionError as e:
                logger.warning("Connection error fuzzing %s=%s: %s", param_name, payload, e)
                continue

        if interesting_responses:
            param_info = {
                "param": param_name,
                "location": location,
                "interesting_responses": interesting_responses,
            }
            return param_info
        return None

    def fuzz_common_params(self) -> List[Dict]:
        logger.info("Fuzzing %d common parameters", len(self.common_params))
        # Warm up baseline before spawning threads
        if not self.get_baseline():
            logger.error("Cannot get baseline; aborting fuzz")
            return []

        results = []
        with ThreadPoolExecutor(max_workers=self.max_threads) as executor:
            future_to_param = {
                executor.submit(self.fuzz_parameter, param): param
                for param in self.common_params
            }
            for future in as_completed(future_to_param):
                result = future.result()
                if result:
                    results.append(result)

        self.discovered_params.extend(results)
        return results

    def fuzz_custom_params(self, params: List[str]) -> List[Dict]:
        logger.info("Fuzzing %d custom parameters", len(params))
        if not self.get_baseline():
            logger.error("Cannot get baseline; aborting fuzz")
            return []

        results = []
        with ThreadPoolExecutor(max_workers=self.max_threads) as executor:
            future_to_param = {
                executor.submit(self.fuzz_parameter, param): param
                for param in params
            }
            for future in as_completed(future_to_param):
                result = future.result()
                if result:
                    results.append(result)

        self.discovered_params.extend(results)
        return results

    def get_results(self) -> List[Dict]:
        return self.discovered_params

    def save_results(self, output_file: str = "recon/params.json") -> None:
        import os

        os.makedirs(os.path.dirname(output_file), exist_ok=True)
        with open(output_file, "w") as f:
            json.dump(self.discovered_params, f, indent=2)
        logger.info("Results saved to %s", output_file)

    def close(self) -> None:
        self.session.close()


def main():
    import argparse

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    parser = argparse.ArgumentParser(description="Parameter Fuzzer")
    parser.add_argument("target", help="Target URL")
    parser.add_argument("--timeout", type=int, default=10, help="Request timeout")
    parser.add_argument("--threads", type=int, default=3, help="Max threads")
    parser.add_argument(
        "--output", "-o", default="recon/params.json", help="Output file"
    )
    parser.add_argument("--params-file", help="File with custom params to fuzz")
    args = parser.parse_args()

    try:
        fuzzer = ParameterFuzzer(
            target_url=args.target, timeout=args.timeout, max_threads=args.threads
        )
    except ValueError as e:
        logger.error("Invalid target: %s", e)
        return 1

    fuzzer.get_baseline()

    if args.params_file:
        with open(args.params_file) as f:
            custom_params = [line.strip() for line in f if line.strip()]
        fuzzer.fuzz_custom_params(custom_params)
    else:
        fuzzer.fuzz_common_params()

    fuzzer.save_results(args.output)
    fuzzer.close()
    logger.info("Fuzzing complete. Found %d interesting parameters", len(fuzzer.get_results()))
    return 0


if __name__ == "__main__":
    main()
