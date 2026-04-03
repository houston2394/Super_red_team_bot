"""
Dynamic Plugin Loader
Discovers and loads plugins from the plugins directory.

Plugin interface requirements
------------------------------
Each plugin module MUST define:
  ``run(**kwargs) -> dict``
      Entry point called by the bot. Receives keyword arguments (e.g. ``target``,
      ``verbose``) and must return a dict of results.

Each plugin module SHOULD define:
  ``PLUGIN_INFO: dict``
      Metadata dict with keys: name, version, description, author, requires.
"""

import importlib
import logging
import os
import sys
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_REQUIRED_INFO_KEYS = ("name", "version", "description", "author")


class PluginLoader:
    """Dynamically loads and manages plugins."""

    def __init__(self, plugin_dir: str = "plugins"):
        self.plugin_dir = plugin_dir
        self.loaded_plugins: Dict[str, Any] = {}

        abs_plugin_dir = os.path.abspath(plugin_dir)
        parent_dir = os.path.dirname(abs_plugin_dir)
        if parent_dir not in sys.path:
            sys.path.insert(0, parent_dir)

    def discover(self) -> List[str]:
        """Return plugin names (without .py) found in the plugin directory."""
        if not os.path.exists(self.plugin_dir):
            return []

        plugins = []
        for filename in os.listdir(self.plugin_dir):
            if filename.endswith(".py") and not filename.startswith("_"):
                plugin_name = filename[:-3]
                if plugin_name in ("loader", "__init__"):
                    continue
                plugins.append(plugin_name)

        return plugins

    def load(self, plugin_name: str) -> Optional[Any]:
        """Load and validate a plugin module. Returns the module or None on failure."""
        if plugin_name in self.loaded_plugins:
            return self.loaded_plugins[plugin_name]

        try:
            module_path = f"plugins.{plugin_name}"
            plugin_module = importlib.import_module(module_path)
        except ImportError as e:
            logger.error("Failed to import plugin '%s': %s", plugin_name, e)
            return None

        if not hasattr(plugin_module, "run"):
            logger.warning("Plugin '%s' is missing the required 'run' function", plugin_name)
            return None

        if not hasattr(plugin_module, "PLUGIN_INFO"):
            logger.warning(
                "Plugin '%s' is missing PLUGIN_INFO metadata (name, version, description, author)",
                plugin_name,
            )
        else:
            missing = [k for k in _REQUIRED_INFO_KEYS if k not in plugin_module.PLUGIN_INFO]
            if missing:
                logger.warning(
                    "Plugin '%s' PLUGIN_INFO is missing keys: %s", plugin_name, missing
                )

        self.loaded_plugins[plugin_name] = plugin_module
        return plugin_module

    def load_all(self) -> Dict[str, Any]:
        """Load all discovered plugins. Returns mapping of name -> module."""
        for plugin_name in self.discover():
            self.load(plugin_name)
        return self.loaded_plugins

    def execute(self, plugin_name: str, **kwargs) -> Any:
        """Execute a plugin's run() function. Returns the result or None on failure."""
        plugin = self.load(plugin_name)
        if plugin is None:
            logger.error("Cannot execute plugin '%s': not loaded", plugin_name)
            return None

        try:
            return plugin.run(**kwargs)
        except Exception as e:
            logger.error(
                "Error executing plugin '%s': %s", plugin_name, e, exc_info=True
            )
            return None
