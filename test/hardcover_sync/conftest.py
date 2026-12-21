"""Lets the plugin modules be imported and tested without calibre."""

import importlib
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

import hcl_graphql.client

PACKAGE = "calibre_plugins.hardcover_sync"
SOURCE = Path(__file__).parents[2] / "src" / "hardcover_sync"


class FakeJSONConfig(dict):
    """calibre's JSONConfig, kept in memory."""

    def __init__(self, _name):
        super().__init__()
        self.defaults = {}

    def get(self, key, default=None):
        return super().get(key, self.defaults.get(key, default))


@pytest.fixture
def plugin(monkeypatch):
    """The plugin's config and lists modules, freshly imported for each test.

    The plugin imports itself as ``calibre_plugins.hardcover_sync``, a package
    that calibre creates when it loads the zip, so a stand-in is needed here.
    """

    def add_module(name, path=(), **attributes):
        module = ModuleType(name)
        module.__path__ = list(path)
        vars(module).update(attributes)
        monkeypatch.setitem(sys.modules, name, module)

    add_module("calibre")
    add_module("calibre.utils")
    add_module("calibre.utils.config", JSONConfig=FakeJSONConfig)
    add_module("calibre_plugins")
    add_module(PACKAGE, path=[str(SOURCE)])
    add_module(f"{PACKAGE}._version", __version__="0.0.0")
    add_module(f"{PACKAGE}.hcl_graphql")
    monkeypatch.setitem(
        sys.modules, f"{PACKAGE}.hcl_graphql.client", hcl_graphql.client
    )

    yield SimpleNamespace(
        config=importlib.import_module(f"{PACKAGE}.config"),
        lists=importlib.import_module(f"{PACKAGE}.lists"),
    )
    for name in [n for n in sys.modules if n.startswith(PACKAGE)]:
        del sys.modules[name]
