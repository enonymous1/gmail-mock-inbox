from gmail_mock.search import matches, parse_size, search

MSG = {
    "from_name": "Amazon",
    "from_email": "orders@amazon.example.com",
    "to": "demo.user@example.com",
    "subject": "Your order shipped",
    "snippet": "phone case",
    "body": "Your phone case shipped Tuesday.",
    "date": "2026-11-10T09:00:00Z",
    "read": False,
    "starred": True,
    "important": False,
    "labels": ["INBOX", "Amazon"],
    "has_attachment": True,
    "size_bytes": 6_000_000,
}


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


def test_parenthesised_or_groups():
    assert matches(MSG, "from:(amazon.example.com OR lowes.example.com)")
    assert not matches(MSG, "from:(lowes.example.com OR target.example.com)")
    assert matches(MSG, "(phone OR charger)")
    assert not matches(MSG, "(charger OR invoice)")
    assert matches(MSG, "subject:(order OR invoice)")


def test_has_word():
    assert matches(MSG, "has:unsubscribe") is False  # no 'unsubscribe' in MSG
    msg = dict(MSG, body="Click unsubscribe at the bottom.")
    assert matches(msg, "has:unsubscribe")
    assert matches(msg, "has:(unsubscribe OR invoice)")


def test_hook_string():
    # The tutorial's 0:00 hook string, against hook-shaped messages.
    hook = "from:(facebookmail.com OR twitter.com) has:unsubscribe -urgent larger:10M"
    fb = dict(
        MSG,
        from_name="Facebook",
        from_email="notifications@facebookmail.com",
        body="Click unsubscribe here.",
        size_bytes=12_000_000,
        subject="New comment",
    )
    tw = dict(
        MSG,
        from_name="Twitter",
        from_email="notifications@twitter.com",
        body="Unsubscribe any time.",
        size_bytes=11_000_000,
        subject="Highlights",
    )
    li = dict(
        MSG,
        from_name="LinkedIn",
        from_email="notifications@linkedin.com",
        body="Unsubscribe here.",
        size_bytes=12_000_000,
        subject="URGENT: verify",
    )
    assert matches(fb, hook)
    assert matches(tw, hook)
    assert not matches(li, hook)  # -urgent excludes it
    assert not matches(dict(fb, size_bytes=1_000), hook)  # too small


def test_parse_size():
    assert parse_size("5M") == 5 * 1024**2
    assert parse_size("500K") == 500 * 1024
    assert parse_size("1024") == 1024
    assert parse_size("nope") is None


def test_search_sorts_newest_first():
    older = dict(MSG, id="a", date="2026-11-01T09:00:00Z")
    newer = dict(MSG, id="b", date="2026-11-12T09:00:00Z")
    assert [m["id"] for m in search([older, newer], "")] == ["b", "a"]
