from gmail_mock.search import matches, parse_size, search

MSG = {"from_name": "Amazon", "from_email": "orders@amazon.example.com",
       "to": "demo.user@example.com", "subject": "Your order shipped",
       "snippet": "phone case", "body": "Your phone case shipped Tuesday.",
       "date": "2026-11-10T09:00:00Z", "read": False, "starred": True,
       "important": False, "labels": ["INBOX", "Amazon"],
       "has_attachment": True, "size_bytes": 6_000_000}


def test_bare_term_and_from():
    assert matches(MSG, "phone")
    assert matches(MSG, "from:amazon.example.com")
    assert not matches(MSG, "from:lowes.example.com")


def test_negation_and_quotes():
    assert matches(MSG, '"phone case"')
    assert not matches(MSG, '"phone charger"')
    assert matches(MSG, "phone -charger")
    assert not matches(MSG, "phone -case")


def test_quoted_field_value():
    # label:"Home Depot" must stay one token; the naive split into
    # label:"Home + Depot" matched nothing (caught by live smoke test).
    msg = dict(MSG, labels=["INBOX", "Home Depot"])
    assert matches(msg, 'label:"Home Depot"')
    assert not matches(msg, 'label:"Lowes"')
    assert matches(msg, 'from:"orders@amazon.example.com"')
    assert matches(msg, 'subject:"order shipped"')


def test_operators():
    assert matches(MSG, "is:unread is:starred label:Amazon in:inbox has:attachment")
    assert not matches(MSG, "is:read")
    assert matches(MSG, "larger:5M")
    assert not matches(MSG, "larger:10M")
    assert matches(MSG, "smaller:10M")
    assert matches(MSG, "after:2026-11-01 before:2026-11-20")
    assert not matches(MSG, "after:2026-11-11")


def test_or_groups():
    assert matches(MSG, "from:lowes.example.com OR from:amazon.example.com")
    assert not matches(MSG, "from:lowes.example.com OR from:target.example.com")


def test_parse_size():
    assert parse_size("5M") == 5 * 1024 ** 2
    assert parse_size("500K") == 500 * 1024
    assert parse_size("1024") == 1024
    assert parse_size("nope") is None


def test_search_sorts_newest_first():
    older = dict(MSG, id="a", date="2026-11-01T09:00:00Z")
    newer = dict(MSG, id="b", date="2026-11-12T09:00:00Z")
    assert [m["id"] for m in search([older, newer], "")] == ["b", "a"]
