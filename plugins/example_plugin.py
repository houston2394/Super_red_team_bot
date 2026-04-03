"""
Example Plugin for Super_red_team_bot
Demonstrates the plugin interface and structure.

Required interface
------------------
``run(**kwargs) -> dict``
    Called by the bot. Receives at minimum:
      - target (str): target URL or identifier
      - verbose (bool): enable verbose output
    Must return a dict with at least {"status": "success"|"error"}.

``PLUGIN_INFO: dict``
    Required metadata with keys: name, version, description, author, requires.
"""

import logging

logger = logging.getLogger(__name__)

PLUGIN_INFO = {
    "name": "example_plugin",
    "version": "1.0.0",
    "description": "Example plugin demonstrating the plugin interface",
    "author": "Red Team",
    "requires": [],
}


def run(**kwargs) -> dict:
    """
    Plugin entry point.

    Args:
        target (str): Target URL or identifier passed from the bot.
        verbose (bool): If True, log detailed output.

    Returns:
        dict with plugin execution results.
    """
    target = kwargs.get("target", "unknown")
    verbose = kwargs.get("verbose", False)

    logger.info("Executing on target: %s", target)

    results = {
        "plugin": PLUGIN_INFO["name"],
        "target": target,
        "findings": [
            {"type": "info", "message": "Plugin executed successfully"},
            {"type": "example", "message": "This is a sample finding"},
        ],
        "status": "success",
    }

    if verbose:
        logger.debug("Results: %s", results)

    return results


if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG, format="%(levelname)s %(name)s: %(message)s")
    result = run(target="test.example.com", verbose=True)
    print(f"\nPlugin execution result: {result}")
