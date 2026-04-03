import sys
import os
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from plugins.loader import PluginLoader


class TestPluginLoaderInit(unittest.TestCase):
    def setUp(self):
        self.loader = PluginLoader("plugins")

    def test_initializes(self):
        self.assertIsNotNone(self.loader)
        self.assertEqual(self.loader.plugin_dir, "plugins")

    def test_loaded_plugins_starts_empty(self):
        self.assertEqual(self.loader.loaded_plugins, {})


class TestPluginLoaderDiscover(unittest.TestCase):
    def test_discover_returns_list(self):
        loader = PluginLoader("plugins")
        plugins = loader.discover()
        self.assertIsInstance(plugins, list)

    def test_discover_includes_example_plugin(self):
        loader = PluginLoader("plugins")
        plugins = loader.discover()
        self.assertIn("example_plugin", plugins)

    def test_discover_excludes_loader_and_init(self):
        loader = PluginLoader("plugins")
        plugins = loader.discover()
        self.assertNotIn("loader", plugins)
        self.assertNotIn("__init__", plugins)

    def test_discover_nonexistent_dir_returns_empty(self):
        loader = PluginLoader("nonexistent_dir_xyz")
        self.assertEqual(loader.discover(), [])


class TestPluginLoaderLoad(unittest.TestCase):
    def test_load_example_plugin_succeeds(self):
        loader = PluginLoader("plugins")
        plugin = loader.load("example_plugin")
        self.assertIsNotNone(plugin)
        self.assertTrue(hasattr(plugin, "run"))

    def test_load_nonexistent_plugin_returns_none(self):
        loader = PluginLoader("plugins")
        plugin = loader.load("nonexistent_plugin_xyz")
        self.assertIsNone(plugin)

    def test_load_caches_plugin(self):
        loader = PluginLoader("plugins")
        plugin1 = loader.load("example_plugin")
        plugin2 = loader.load("example_plugin")
        self.assertIs(plugin1, plugin2)

    def test_load_plugin_missing_run_returns_none(self):
        loader = PluginLoader("plugins")
        mock_module = MagicMock(spec=[])  # no 'run' attribute
        with patch("importlib.import_module", return_value=mock_module):
            result = loader.load("fake_plugin")
        self.assertIsNone(result)


class TestPluginLoaderExecute(unittest.TestCase):
    def test_execute_example_plugin(self):
        loader = PluginLoader("plugins")
        result = loader.execute("example_plugin", target="https://example.com")
        self.assertIsNotNone(result)
        self.assertEqual(result["status"], "success")

    def test_execute_nonexistent_returns_none(self):
        loader = PluginLoader("plugins")
        result = loader.execute("nonexistent_xyz")
        self.assertIsNone(result)

    def test_execute_handles_plugin_exception(self):
        loader = PluginLoader("plugins")
        mock_module = MagicMock()
        mock_module.run.side_effect = RuntimeError("plugin crash")
        mock_module.PLUGIN_INFO = {"name": "test", "version": "1", "description": "", "author": ""}
        loader.loaded_plugins["crash_plugin"] = mock_module
        result = loader.execute("crash_plugin")
        self.assertIsNone(result)


class TestPluginLoaderLoadAll(unittest.TestCase):
    def test_load_all_returns_dict(self):
        loader = PluginLoader("plugins")
        result = loader.load_all()
        self.assertIsInstance(result, dict)
        self.assertIn("example_plugin", result)


if __name__ == "__main__":
    unittest.main()
