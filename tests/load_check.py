"""Imports every module of the integration against the installed Home Assistant.

For Home Assistant releases that pytest-homeassistant-custom-component has not reached yet: the full
tests cannot run there, but a missing dependency or a removed Home Assistant API fails here, at import,
the same way it would fail to load for a user. Run: python tests/load_check.py
"""
import importlib
import pkgutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from homeassistant.const import __version__  # noqa: E402

import custom_components.cozify_han as integration  # noqa: E402

failed = []
names = [integration.__name__] + [m.name for m in pkgutil.walk_packages(integration.__path__, integration.__name__ + ".")]
for name in names:
    try:
        importlib.import_module(name)
    except Exception as err:  # noqa: BLE001 - every failure is reported
        failed.append(f"{name}: {type(err).__name__}: {err}")
print(f"Home Assistant {__version__}: {len(names) - len(failed)} of {len(names)} modules import")
if failed:
    print("\n".join(failed))
    sys.exit(1)
