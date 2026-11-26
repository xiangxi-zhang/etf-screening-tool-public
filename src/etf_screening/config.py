"""Helpers for loading the project's centralized configuration."""

from pathlib import Path
from typing import Any

import yaml


def load_config(config_path: str = "config/project_config.yaml") -> dict[str, Any]:
    """Load and return the YAML project configuration.

    The default path is relative to the directory where the command is run.
    Stage commands should therefore be run from the project root.
    """
    path = Path(config_path)
    if not path.is_file():
        raise FileNotFoundError(
            f"Configuration file not found: {path}. "
            "Run the command from the project root or provide a valid path."
        )

    # safe_load reads standard YAML values without constructing Python objects.
    with path.open("r", encoding="utf-8") as config_file:
        config = yaml.safe_load(config_file)

    return config
