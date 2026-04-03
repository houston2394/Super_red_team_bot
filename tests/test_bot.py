import sys
import os
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from bot import RedTeamBot


class TestRedTeamBotInit(unittest.TestCase):
    def test_initializes(self):
        bot = RedTeamBot()
        self.assertIsNotNone(bot)

    def test_loads_config(self):
        bot = RedTeamBot()
        self.assertIsNotNone(bot.config)

    def test_has_plugin_loader(self):
        bot = RedTeamBot()
        self.assertIsNotNone(bot.plugin_loader)

    def test_uses_default_config_when_file_missing(self):
        bot = RedTeamBot(config_file="nonexistent_config_xyz.ini")
        self.assertTrue(bot.config.has_section("general"))
        self.assertTrue(bot.config.has_section("recon"))
        self.assertTrue(bot.config.has_section("plugins"))


class TestRedTeamBotLoadPlugins(unittest.TestCase):
    def test_load_existing_plugin(self):
        bot = RedTeamBot()
        count = bot.load_plugins(["example_plugin"])
        self.assertEqual(count, 1)
        self.assertIn("example_plugin", bot.loaded_plugins)

    def test_load_nonexistent_plugin_returns_zero(self):
        bot = RedTeamBot()
        count = bot.load_plugins(["nonexistent_xyz"])
        self.assertEqual(count, 0)

    def test_discover_and_load_all(self):
        bot = RedTeamBot()
        count = bot.load_plugins()
        self.assertGreaterEqual(count, 0)


class TestRedTeamBotRunPlugin(unittest.TestCase):
    def test_run_existing_plugin(self):
        bot = RedTeamBot()
        result = bot.run_plugin("example_plugin", target="https://example.com")
        self.assertIsNotNone(result)
        self.assertEqual(result["status"], "success")

    def test_run_nonexistent_plugin_returns_none(self):
        bot = RedTeamBot()
        result = bot.run_plugin("nonexistent_xyz")
        self.assertIsNone(result)

    def test_results_stored_after_run(self):
        bot = RedTeamBot()
        bot.run_plugin("example_plugin", target="https://example.com")
        self.assertIn("example_plugin", bot.get_results())


class TestRedTeamBotRunAllPlugins(unittest.TestCase):
    def test_run_all_plugins_returns_dict(self):
        bot = RedTeamBot()
        bot.load_plugins(["example_plugin"])
        results = bot.run_all_plugins(target="https://example.com")
        self.assertIsInstance(results, dict)
        self.assertIn("example_plugin", results)


class TestRedTeamBotSaveResults(unittest.TestCase):
    def test_save_results_writes_json(self):
        import json
        import tempfile

        bot = RedTeamBot()
        bot.run_plugin("example_plugin", target="https://example.com")

        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
            tmp_path = f.name

        try:
            bot.save_results(tmp_path)
            with open(tmp_path) as f:
                data = json.load(f)
            self.assertIn("example_plugin", data)
        finally:
            os.unlink(tmp_path)


class TestRedTeamBotClose(unittest.TestCase):
    def test_close_runs_without_error(self):
        bot = RedTeamBot()
        bot.close()  # should not raise


if __name__ == "__main__":
    unittest.main()
