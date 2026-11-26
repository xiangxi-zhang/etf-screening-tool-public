"""Verify that the Stage 0 project foundation is ready to use."""

import importlib
import os
from pathlib import Path
import shutil
import sys

# Add the src directory so this script works from the project root without
# installing the package first.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from etf_screening.utils import print_section


REQUIRED_IMPORTS = {
    "pandas": "pandas",
    "numpy": "numpy",
    "matplotlib": "matplotlib",
    "openpyxl": "openpyxl",
    "sqlalchemy": "sqlalchemy",
    "PyYAML": "yaml",
    "ipykernel": "ipykernel",
}


def check_imports() -> bool:
    """Try each required import and report whether it is available."""
    all_available = True
    for package_name, import_name in REQUIRED_IMPORTS.items():
        try:
            importlib.import_module(import_name)
            print(f"[OK] {package_name}")
        except ImportError:
            print(f"[MISSING] {package_name}")
            all_available = False

    # The top-level `jupyter` import is not consistent across installations.
    jupyter_available = shutil.which("jupyter") is not None
    if not jupyter_available:
        try:
            importlib.import_module("jupyter_core")
            jupyter_available = True
        except ImportError:
            pass

    print("[OK] Jupyter" if jupyter_available else "[MISSING] Jupyter")
    return all_available and jupyter_available


def main() -> None:
    """Run all Stage 0 environment and configuration checks."""
    print_section("Python")
    print(sys.version)

    print_section("Conda environment")
    active_environment = os.environ.get("CONDA_DEFAULT_ENV")
    if active_environment == "etf-env":
        print("[OK] Active environment: etf-env")
    else:
        print(
            f"[WARNING] Active environment is {active_environment!r}, not 'etf-env'. "
            "Activate etf-env before project work."
        )

    print_section("Dependencies")
    dependencies_ready = check_imports()

    if not dependencies_ready:
        print_section("Stage 0 result")
        print("[NOT READY] Install the missing Stage 0 dependencies and run this check again.")
        raise SystemExit(1)

    print_section("Project configuration")
    # Import after dependency checks so a fresh environment receives a helpful
    # package report instead of stopping immediately on a missing PyYAML import.
    from etf_screening.config import load_config

    config_path = PROJECT_ROOT / "config" / "project_config.yaml"
    config = load_config(str(config_path))
    print(f"Project name: {config['project_name']}")
    print(f"Benchmark ETF: {config['benchmark_etf']}")
    print(f"Risk-free rate: {config['risk_free_rate']}")
    print(f"Test date range: {config['test_start_date']} to {config['test_end_date']}")
    print(f"Full date range: {config['full_start_date']} to {config['full_end_date']}")
    print(f"ETF universe: {', '.join(config['etf_universe'])}")

    codes_are_strings = all(isinstance(code, str) for code in config["etf_universe"])
    benchmark_is_string = isinstance(config["benchmark_etf"], str)
    if codes_are_strings and benchmark_is_string:
        print("[OK] All ETF codes are strings.")
    else:
        raise TypeError("All ETF codes, including benchmark_etf, must be YAML strings.")

    print_section("Stage 0 result")
    print("[READY] Stage 0 setup is ready.")


if __name__ == "__main__":
    main()
