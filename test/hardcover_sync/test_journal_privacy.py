import pytest

PUBLIC, FOLLOWERS, PRIVATE = 1, 2, 3
BOOK_ID = 7


class FakeHardcover:
    """Answers the plugin's requests and records what it changes."""

    def __init__(self, notes=()):
        self.notes = [
            {
                "id": number,
                "book_id": BOOK_ID,
                "event": "note",
                "entry": text,
                "metadata": {},
                "privacy_setting_id": privacy_id,
            }
            for number, (text, privacy_id) in enumerate(notes, start=1)
        ]
        self.added = []  # privacy ids, one list per request
        self.deleted = []
        self.on_add = lambda: None

    def execute(self, query, variables, _timeout):
        if "insert_reading_journal" in query:
            self.added.append(
                [v for k, v in variables.items() if k.startswith("priv_")]
            )
            self.on_add()
            return {}
        if "delete_reading_journal" in query:
            self.deleted += variables.values()
            return {}
        if "reading_journals" in query:
            return {"reading_journals": [] if variables["offset"] else self.notes}
        return {"me": [{"id": 1}]}


@pytest.fixture
def push_notes(plugin):
    def push(hardcover, *texts):
        client = plugin.lists.HardcoverListsClient(api_key="test")
        client.client = hardcover
        desired = [(text, None) for text in texts]
        client.push_journals(
            "note", [{"book_id": BOOK_ID, "desired": desired, "_book": {}}]
        )

    return push


def test_new_entries_are_public_by_default(push_notes):
    hardcover = FakeHardcover()
    push_notes(hardcover, "a note")
    assert hardcover.added == [[PUBLIC]]


@pytest.mark.parametrize("privacy_id", [PUBLIC, FOLLOWERS, PRIVATE])
def test_new_entries_use_the_chosen_visibility(plugin, push_notes, privacy_id):
    plugin.config.set_journal_privacy_id(privacy_id)
    hardcover = FakeHardcover()
    push_notes(hardcover, "a note", "another note")
    assert hardcover.added == [[privacy_id, privacy_id]]


def test_setting_changed_during_a_push_applies_to_the_rest(plugin, push_notes):
    hardcover = FakeHardcover()
    hardcover.on_add = lambda: plugin.config.set_journal_privacy_id(PRIVATE)
    # Six entries are split over two requests.
    push_notes(hardcover, *[f"note {n}" for n in range(6)])
    assert hardcover.added == [[PUBLIC] * 5, [PRIVATE]]


@pytest.mark.parametrize("stored", [0, 4, None, "private"])
def test_unknown_stored_value_falls_back_to_public(plugin, stored):
    plugin.config.PLUGIN_PREFS["journal_privacy_id"] = stored
    assert plugin.config.get_journal_privacy_id() == PUBLIC


def test_unchanged_entries_are_left_alone(plugin, push_notes):
    plugin.config.set_journal_privacy_id(PRIVATE)
    hardcover = FakeHardcover([("a note", PUBLIC)])
    push_notes(hardcover, "a note")
    assert hardcover.added == []
    assert hardcover.deleted == []


@pytest.mark.parametrize(
    ("setting", "old", "expected"),
    [
        (PUBLIC, PRIVATE, PRIVATE),
        (PUBLIC, FOLLOWERS, FOLLOWERS),
        (FOLLOWERS, PRIVATE, PRIVATE),
        (PRIVATE, PUBLIC, PRIVATE),
    ],
)
def test_edited_entry_is_never_made_more_visible(
    plugin, push_notes, setting, old, expected
):
    plugin.config.set_journal_privacy_id(setting)
    hardcover = FakeHardcover([("old text", old)])
    push_notes(hardcover, "new text")
    assert hardcover.added == [[expected]]
    assert hardcover.deleted == [1]
