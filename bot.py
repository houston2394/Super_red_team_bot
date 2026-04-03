#!/usr/bin/env python3
"""
Super_red_team_bot - Main Entry Point
Orchestrates red team automation tasks through plugin system.
"""

import configparser
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv

from plugins.loader import PluginLoader
from recon.fuzzer import _validate_url

logger = logging.getLogger(__name__)

# Environment variable overrides for key paths
_DEFAULT_CONFIG = os.getenv("RTBOT_CONFIG", "config/sample_config.ini")
_DEFAULT_PLUGIN_DIR = os.getenv("RTBOT_PLUGIN_DIR", "plugins")

_VALID_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
_REQUIRED_CONFIG_SECTIONS = ("general", "recon", "plugins")


def setup_logging(level: str = "INFO") -> None:
    """Configure root logger. Call once at application startup."""
    numeric = getattr(logging, level.upper(), logging.INFO)
    logging.basicConfig(
        level=numeric,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )


class RedTeamBot:
    """Main bot orchestrator for red team operations."""

    def __init__(self, config_file: Optional[str] = None):
        load_dotenv()

        self.config_file = config_file or _DEFAULT_CONFIG
        self.config = self._load_config()

        log_level = self.config.get("general", "log_level", fallback="INFO").strip('"')
        if log_level not in _VALID_LOG_LEVELS:
            logger.warning("Unknown log_level '%s' in config; defaulting to INFO", log_level)
            log_level = "INFO"
        setup_logging(log_level)

        plugin_dir = _DEFAULT_PLUGIN_DIR
        self.plugin_loader = PluginLoader(plugin_dir)

        self.loaded_plugins: Dict[str, Any] = {}
        self.results: Dict[str, Any] = {}

        logger.info("Initialized with config: %s", self.config_file)

    def _load_config(self) -> configparser.ConfigParser:
        config = configparser.ConfigParser()

        if os.path.exists(self.config_file):
            config.read(self.config_file)
            logger.debug("Loaded config from %s", self.config_file)
            self._validate_config(config)
        else:
            logger.warning(
                "Config file not found: %s — using defaults", self.config_file
            )
            config["general"] = {"log_level": "INFO", "output_dir": "recon/"}
            config["recon"] = {
                "endpoints_file": "recon/endpoints.json",
                "params_file": "recon/params.json",
            }
            config["plugins"] = {"enabled": ""}

        return config

    def _validate_config(self, config: configparser.ConfigParser) -> None:
        for section in _REQUIRED_CONFIG_SECTIONS:
            if not config.has_section(section):
                logger.warning(
                    "Config missing expected section [%s]; some features may not work",
                    section,
                )

    def load_plugins(self, plugin_names: Optional[List[str]] = None) -> int:
        """Load plugins by name list, config, or auto-discover. Returns count loaded."""
        if plugin_names is None:
            enabled_str = self.config.get("plugins", "enabled", fallback="").strip('"[]')
            if enabled_str:
                plugin_names = [p.strip().strip('"') for p in enabled_str.split(",") if p.strip()]
            else:
                plugin_names = self.plugin_loader.discover()

        count = 0
        for name in plugin_names:
            plugin = self.plugin_loader.load(name)
            if plugin:
                self.loaded_plugins[name] = plugin
                count += 1
                logger.info("Loaded plugin: %s", name)
            else:
                logger.warning("Failed to load plugin: %s", name)

        logger.info("Loaded %d/%d plugins", count, len(plugin_names))
        return count

    def run_plugin(self, plugin_name: str, **kwargs) -> Optional[Dict[str, Any]]:
        """Execute a single plugin. Returns result dict or None."""
        if plugin_name not in self.loaded_plugins:
            plugin = self.plugin_loader.load(plugin_name)
            if plugin:
                self.loaded_plugins[plugin_name] = plugin
            else:
                logger.error("Plugin not found: %s", plugin_name)
                return None

        logger.info("Executing plugin: %s", plugin_name)
        result = self.plugin_loader.execute(plugin_name, **kwargs)

        if result:
            self.results[plugin_name] = result
            logger.info("Plugin '%s' completed", plugin_name)
        else:
            logger.warning("Plugin '%s' returned no result", plugin_name)

        return result

    def run_all_plugins(self, **kwargs) -> Dict[str, Any]:
        """Execute all loaded plugins. Returns mapping of plugin name to result."""
        logger.info("Running %d plugins", len(self.loaded_plugins))
        for plugin_name in list(self.loaded_plugins):
            self.run_plugin(plugin_name, **kwargs)
        return self.results

    def get_results(self) -> Dict[str, Any]:
        return self.results

    def save_results(self, output_file: str) -> None:
        output_path = Path(output_file)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_file, "w") as f:
            json.dump(self.results, f, indent=2)
        logger.info("Results saved to %s", output_file)

    def close(self) -> None:
        """Release any open sessions held by recon modules."""
        # Recon objects created by plugins carry their own sessions; bot-level
        # cleanup is a no-op today but provides a stable hook for subclasses.
        logger.debug("Bot shutdown complete")


def main() -> int:
    """Command-line interface for the bot."""
    import argparse

    # Bootstrap logging before config is read
    setup_logging("INFO")

    parser = argparse.ArgumentParser(
        description="Super_red_team_bot - Red Team Automation Toolkit"
    )
    parser.add_argument(
        "--config",
        "-c",
        help="Path to configuration file (env: RTBOT_CONFIG)",
        default=_DEFAULT_CONFIG,
    )
    parser.add_argument("--plugin", "-p", help="Run specific plugin", default=None)
    parser.add_argument(
        "--plugins", help="Comma-separated list of plugins to load", default=None
    )
    parser.add_argument(
        "--target",
        "-t",
        help="Target URL or identifier (env: TARGET_BASE_URL)",
        default=os.getenv("TARGET_BASE_URL", "https://example.com"),
    )
    parser.add_argument(
        "--output", "-o", help="Output file for results (JSON)", default=None
    )
    parser.add_argument(
        "--list-plugins", help="List available plugins and exit", action="store_true"
    )
    parser.add_argument(
        "--verbose", "-v", help="Enable verbose output", action="store_true"
    )

    args = parser.parse_args()

    if args.verbose:
        setup_logging("DEBUG")

    # Validate target URL before doing any work
    try:
        _validate_url(args.target)
    except ValueError as e:
        logger.error("Invalid --target: %s", e)
        return 2

    bot = RedTeamBot(config_file=args.config)

    if args.list_plugins:
        plugins = bot.plugin_loader.discover()
        print("\nAvailable plugins:")
        for name in plugins:
            print(f"  - {name}")
        bot.close()
        return 0

    if args.plugins:
        plugin_list = [p.strip() for p in args.plugins.split(",")]
        bot.load_plugins(plugin_list)
    else:
        bot.load_plugins()

    kwargs = {"target": args.target, "verbose": args.verbose}

    if args.plugin:
        result = bot.run_plugin(args.plugin, **kwargs)
        if result is None:
            bot.close()
            return 1
        logger.info("Plugin result: %s", result)
    else:
        results = bot.run_all_plugins(**kwargs)
        logger.info("Completed %d plugins", len(results))

    if args.output:
        bot.save_results(args.output)

    bot.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
