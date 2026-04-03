import json
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, List, Optional
from urllib.parse import urljoin, urlparse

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


class EndpointScanner:
    COMMON_PATHS = [
        "/admin",
        "/administrator",
        "/admin.php",
        "/admin/",
        "/wp-admin",
        "/phpmyadmin",
        "/api",
        "/api/v1",
        "/api/v2",
        "/graphql",
        "/rest",
        "/swagger",
        "/api-docs",
        "/openapi.json",
        "/login",
        "/signin",
        "/auth",
        "/authenticate",
        "/register",
        "/signup",
        "/logout",
        "/password",
        "/reset",
        "/debug",
        "/test",
        "/dev",
        "/staging",
        "/.git",
        "/.env",
        "/config",
        "/console",
        "/upload",
        "/download",
        "/files",
        "/media",
        "/assets",
        "/dashboard",
        "/profile",
        "/settings",
        "/account",
        "/users",
        "/user",
        "/status",
        "/health",
        "/version",
        "/info",
        "/metrics",
        "/backup",
        "/backups",
        "/logs",
        "/log",
        "/robots.txt",
        "/sitemap.xml",
        "/.well-known/security.txt",
        "/crossdomain.xml",
    ]

    def __init__(
        self,
        base_url: str,
        timeout: int = 10,
        max_threads: int = 5,
        verify_ssl: bool = False,
    ):
        _validate_url(base_url)
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_threads = max_threads
        self.verify_ssl = verify_ssl
        self.discovered_endpoints: List[Dict] = []
        self.common_paths = self.COMMON_PATHS.copy()
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "Mozilla/5.0 (RedTeam Scanner/1.0)"})

    def scan_path(self, path: str) -> Optional[Dict]:
        url = urljoin(self.base_url, path)
        try:
            response = self.session.get(
                url, timeout=self.timeout, verify=self.verify_ssl, allow_redirects=False
            )
            if 200 <= response.status_code < 400:
                endpoint_info = {
                    "url": url,
                    "path": path,
                    "status_code": response.status_code,
                    "method": "GET",
                    "content_length": len(response.content),
                    "content_type": response.headers.get("Content-Type", ""),
                    "server": response.headers.get("Server", ""),
                    "auth_required": response.status_code == 401,
                    "redirects_to": response.headers.get("Location", ""),
                    "parameters": [],
                }
                logger.info("Found: %s (Status: %d)", url, response.status_code)
                return endpoint_info
        except requests.exceptions.Timeout:
            logger.debug("Timeout: %s", url)
        except requests.exceptions.ConnectionError as e:
            logger.debug("Connection error: %s — %s", url, e)
        return None

    def scan_common_paths(self) -> List[Dict]:
        logger.info("Scanning %d common paths on %s", len(self.common_paths), self.base_url)
        discovered = []
        with ThreadPoolExecutor(max_workers=self.max_threads) as executor:
            future_to_path = {
                executor.submit(self.scan_path, path): path
                for path in self.common_paths
            }
            for future in as_completed(future_to_path):
                result = future.result()
                if result:
                    discovered.append(result)
        self.discovered_endpoints.extend(discovered)
        logger.info("Discovered %d endpoints", len(discovered))
        return discovered

    def scan_custom_paths(self, paths: List[str]) -> List[Dict]:
        logger.info("Scanning %d custom paths", len(paths))
        discovered = []
        with ThreadPoolExecutor(max_workers=self.max_threads) as executor:
            future_to_path = {
                executor.submit(self.scan_path, path): path for path in paths
            }
            for future in as_completed(future_to_path):
                result = future.result()
                if result:
                    discovered.append(result)
        self.discovered_endpoints.extend(discovered)
        return discovered

    def get_results(self) -> List[Dict]:
        return self.discovered_endpoints

    def save_results(self, output_file: str = "recon/endpoints.json") -> None:
        import os

        os.makedirs(os.path.dirname(output_file), exist_ok=True)
        with open(output_file, "w") as f:
            json.dump(self.discovered_endpoints, f, indent=2)
        logger.info("Results saved to %s", output_file)

    def close(self) -> None:
        self.session.close()


def main():
    import argparse

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    parser = argparse.ArgumentParser(description="Endpoint Scanner")
    parser.add_argument("target", help="Target base URL")
    parser.add_argument("--timeout", type=int, default=10, help="Request timeout")
    parser.add_argument("--threads", type=int, default=5, help="Max threads")
    parser.add_argument(
        "--output", "-o", default="recon/endpoints.json", help="Output file"
    )
    parser.add_argument("--paths-file", help="File with custom paths to scan")
    args = parser.parse_args()

    try:
        scanner = EndpointScanner(
            base_url=args.target, timeout=args.timeout, max_threads=args.threads
        )
    except ValueError as e:
        logger.error("Invalid target: %s", e)
        return 1

    scanner.scan_common_paths()

    if args.paths_file:
        with open(args.paths_file) as f:
            custom_paths = [line.strip() for line in f if line.strip()]
        scanner.scan_custom_paths(custom_paths)

    scanner.save_results(args.output)
    scanner.close()
    logger.info("Scan complete. Found %d endpoints", len(scanner.get_results()))
    return 0


if __name__ == "__main__":
    main()
