"""Each module of the agent import loop can be the first one imported."""

import importlib
import sys
import unittest

MODULES = ("agent_state", "agent_policy", "step_shell", "step_runner", "recover")


def ours():
    return {name: mod for name, mod in sys.modules.items() if name == "agl" or name.startswith("agl.")}


class TestImportOrder(unittest.TestCase):
    def test_any_module_of_the_loop_imports_first(self):
        saved = ours()
        try:
            for module in MODULES:
                for name in ours():
                    del sys.modules[name]
                with self.subTest(first=module):
                    importlib.import_module("agl.app." + module)
        finally:
            for name in ours():
                del sys.modules[name]
            sys.modules.update(saved)
