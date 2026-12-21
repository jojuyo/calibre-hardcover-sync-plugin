import importlib
import sys
from pathlib import Path
from types import ModuleType
from unittest.mock import MagicMock

import pytest

import hcl_graphql.client

PACKAGE = "calibre_plugins.hardcover_sync"
SOURCE = Path(__file__).parents[2] / "src" / "hardcover_sync"


class FakeJSONConfig(dict):
    def __init__(self, _name):
        super().__init__()
        self.defaults = {}

    def get(self, key, default=None):
        return super().get(key, self.defaults.get(key, default))


@pytest.fixture
def plugin(monkeypatch):
    """Import the plugin modules under calibre's namespace, without calibre."""

    def add_module(name, **attributes):
        module = ModuleType(name)
        module.__path__ = []
        for key, value in attributes.items():
            setattr(module, key, value)
        monkeypatch.setitem(sys.modules, name, module)
        return module

    for name in [n for n in sys.modules if n.startswith(PACKAGE)]:
        monkeypatch.delitem(sys.modules, name)
    add_module("calibre")
    add_module("calibre.utils")
    add_module("calibre.utils.config", JSONConfig=FakeJSONConfig)
    add_module("calibre_plugins")
    add_module(PACKAGE).__path__ = [str(SOURCE)]
    add_module(f"{PACKAGE}._version", __version__="0.0.0")
    add_module(f"{PACKAGE}.hcl_graphql")
    monkeypatch.setitem(
        sys.modules, f"{PACKAGE}.hcl_graphql.client", hcl_graphql.client
    )

    config = importlib.import_module(f"{PACKAGE}.config")
    lists = importlib.import_module(f"{PACKAGE}.lists")
    yield config, lists
    for name in [n for n in sys.modules if n.startswith(PACKAGE)]:
        sys.modules.pop(name)


@pytest.fixture
def push(plugin):
    """Push notes for one book; returns the mutations sent to Hardcover."""
    _config, lists = plugin

    def _push(desired, existing=()):
        client = lists.HardcoverListsClient(api_key="test")
        client.client = MagicMock()
        client._journal_entries_for_books = MagicMock(return_value={7: list(existing)})
        client.push_journals(
            "note",
            [
                {
                    "book_id": 7,
                    "desired": [(text, None) for text in desired],
                    "_book": {},
                }
            ],
        )
        return [call.args[:2] for call in client.client.execute.call_args_list]

    return _push


def sent_privacy_ids(calls):
    return [
        value
        for _query, variables in calls
        for name, value in variables.items()
        if name.startswith("priv_")
    ]


def test_new_entries_are_public_by_default(push):
    assert sent_privacy_ids(push(["a note"])) == [1]


@pytest.mark.parametrize("privacy_id", [1, 2, 3])
def test_new_entries_use_the_chosen_visibility(plugin, push, privacy_id):
    config, _lists = plugin
    config.set_journal_privacy_id(privacy_id)

    # Six entries are split over two requests.
    calls = push([f"note {n}" for n in range(6)])

    assert len(calls) == 2
    assert sent_privacy_ids(calls) == [privacy_id] * 6


@pytest.mark.parametrize("stored", [0, 4, None, "private"])
def test_unknown_stored_value_falls_back_to_public(plugin, stored):
    config, _lists = plugin
    config.PLUGIN_PREFS["journal_privacy_id"] = stored

    assert config.get_journal_privacy_id() == config.PRIVACY_PUBLIC


def test_unchanged_entries_are_left_alone(plugin, push):
    config, _lists = plugin
    config.set_journal_privacy_id(config.PRIVACY_PRIVATE)

    assert (
        push(["a note"], [{"id": 1, "entry": "a note", "page": None, "privacy_id": 1}])
        == []
    )


def test_edited_entry_is_replaced_with_the_chosen_visibility(plugin, push):
    config, _lists = plugin
    config.set_journal_privacy_id(config.PRIVACY_PRIVATE)

    calls = push(
        ["new text"], [{"id": 1, "entry": "old text", "page": None, "privacy_id": 1}]
    )

    assert sent_privacy_ids(calls) == [3]
    assert any("delete_reading_journal" in query for query, _ in calls)


@pytest.mark.parametrize(
    ("setting", "old", "expected"), [(1, 3, 3), (1, 2, 2), (2, 3, 3), (3, 1, 3)]
)
def test_edited_entry_is_never_made_more_visible(plugin, setting, old, expected):
    config, lists = plugin
    config.set_journal_privacy_id(setting)
    row = {
        "id": 1,
        "book_id": 7,
        "event": "note",
        "entry": "old text",
        "metadata": {},
        "privacy_setting_id": old,
    }
    calls = []

    def execute(query, variables, _timeout):
        calls.append((query, variables))
        if "privacy_setting_id" in query and "reading_journals(" in query:
            return {"reading_journals": [] if variables["offset"] else [row]}
        return {"me": [{"id": 1}]}

    client = lists.HardcoverListsClient(api_key="test")
    client.client.execute = execute
    client.push_journals(
        "note", [{"book_id": 7, "desired": [("new text", None)], "_book": {}}]
    )

    assert sent_privacy_ids(calls) == [expected]


def test_setting_changed_during_a_push_applies_to_the_rest(plugin):
    config, lists = plugin
    calls = []

    def execute(query, variables, _timeout):
        calls.append((query, variables))
        config.set_journal_privacy_id(config.PRIVACY_PRIVATE)
        return {}

    client = lists.HardcoverListsClient(api_key="test")
    client.client.execute = execute
    client._insert_journals(
        [{"book_id": 7, "event": "note", "entry": f"note {n}"} for n in range(6)]
    )

    assert sent_privacy_ids(calls) == [1] * 5 + [3]
