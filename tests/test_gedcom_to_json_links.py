import json
import os
import tempfile
import textwrap
import pytest
from tools import gedcom_to_json as g
from tools.gedcom_to_json import (
    _dedup_links,
    _determine_link_type,
    _find_all_links,
)


@pytest.fixture
def no_http(monkeypatch):
    """Record every HTTP request the converter tries to make (and fail it fast)."""
    requested = []

    def _urlopen(req, *args, **kwargs):
        requested.append(req.full_url)
        raise OSError("network access is not allowed in this test")

    monkeypatch.setattr(g.urllib.request, "urlopen", _urlopen)
    monkeypatch.setattr(g.time, "sleep", lambda seconds: None)
    return requested


def _persons(gedcom_str: str):
    """Run the full conversion and return the persons JSON."""
    with tempfile.TemporaryDirectory() as in_dir, tempfile.TemporaryDirectory() as out_dir:
        with open(os.path.join(in_dir, "Test.ged"), "w", encoding="utf-8") as f:
            f.write(textwrap.dedent(gedcom_str))
        g._process_one_file("Test.ged", True, {}, in_dir, out_dir)
        with open(os.path.join(out_dir, "Test-persons.json"), encoding="utf-8") as f:
            return json.load(f)


# ---------------------------------------------------------------------------
# Slovenska biografija: lexicon entry of a person (oseba) or family (rodbina)
# ---------------------------------------------------------------------------

_SBI = "https://www.slovenska-biografija.si/oseba/sbi686990/"
_MATRICULA = "https://data.matricula-online.eu/sl/slovenia/ljubljana/vrhnika/01234/?pg=12"


def test_slovenska_biografija_source_page_is_person_link(no_http):
    persons = _persons(f"""\
        0 HEAD
        0 @S1@ SOUR
        1 TITL Slovenska biografija
        1 PUBL Ljubljana, 2013-. https://www.slovenska-biografija.si/
        0 @I1@ INDI
        1 NAME Ivan /Cankar/
        1 SEX M
        1 BIRT
        2 DATE 10 MAY 1876
        2 PLAC Vrhnika
        1 SOUR @S1@
        2 PAGE {_SBI}
        0 TRLR
    """)
    assert [p["id"] for p in persons] == ["@I1@"]
    assert persons[0]["links"] == [_SBI]
    assert no_http == []


def test_slovenska_biografija_url_in_note(no_http):
    persons = _persons("""\
        0 HEAD
        0 @I1@ INDI
        1 NAME Karlina /Cankar/
        1 SEX F
        1 NOTE Omenjena pri geslu Cankar, Ivan (https://www.slovenska-biografija.si/oseba/sbi686990/).
        0 TRLR
    """)
    assert persons[0]["links"] == [_SBI]
    assert no_http == []


@pytest.mark.parametrize(
    "text, links",
    [
        (_SBI, [_SBI]),
        ("Vir: https://www.slovenska-biografija.si/rodbina/sbi1000010/, 2013",
         ["https://www.slovenska-biografija.si/rodbina/sbi1000010/"]),
        ("http://slovenska-biografija.si/oseba/sbi123724",
         ["http://slovenska-biografija.si/oseba/sbi123724"]),
        (f"{_SBI} in https://www.slovenska-biografija.si/oseba/sbi123724/",
         [_SBI, "https://www.slovenska-biografija.si/oseba/sbi123724/"]),
        (f"{_SBI} {_SBI}", [_SBI]),
        # the portal itself and its other pages are not a record of a person
        ("https://www.slovenska-biografija.si/", []),
        ("https://www.slovenska-biografija.si/iskanje/?q=Cankar", []),
        ("https://www.slovenska-biografija.si/oseba/", []),
    ],
)
def test_find_all_links_slovenska_biografija(text, links):
    assert _find_all_links(text) == links


@pytest.mark.parametrize("url", [
    _SBI,
    "https://www.slovenska-biografija.si/rodbina/sbi1000010/",
])
def test_slovenska_biografija_link_type_is_not_fetched(url, no_http):
    assert _determine_link_type(url) == []
    assert no_http == []


def test_slovenska_biografija_sorted_after_records_before_others():
    dlib = "https://www.dlib.si/details/URN:NBN:SI:DOC-ABC123"
    grave = "https://www.findagrave.com/memorial/12345/ivan-cankar"
    assert _dedup_links([dlib, _SBI, grave, _MATRICULA]) == [_MATRICULA, grave, _SBI, dlib]


# ---------------------------------------------------------------------------
# Fetching book pages: throttled, and stopped once the server refuses us
# ---------------------------------------------------------------------------

@pytest.fixture
def fetch_state(monkeypatch, tmp_path):
    """Fresh caches and fetch state, with the cache file kept out of the repo."""
    monkeypatch.setattr(g, "_URL_CACHE", {})
    monkeypatch.setattr(g, "_ERROR_CACHE", set())
    monkeypatch.setattr(g, "_BROKEN_CACHE", set())
    monkeypatch.setattr(
        g, "_FETCH_STATE", {"last": 0.0, "refused": 0, "stopped": False, "new": 0}
    )
    monkeypatch.setattr(g, "CACHE_FILE", str(tmp_path / "url.cache"))
    slept = []
    monkeypatch.setattr(g.time, "sleep", slept.append)
    return slept


def _book(n):
    return f"https://data.matricula-online.eu/sl/slovenia/ljubljana/vrhnika/{n:05d}/"


def _refusing(monkeypatch, code=403):
    requested = []

    def _urlopen(req, *args, **kwargs):
        requested.append(req.full_url)
        raise g.urllib.error.HTTPError(req.full_url, code, "Forbidden", {}, None)

    monkeypatch.setattr(g.urllib.request, "urlopen", _urlopen)
    return requested


def test_refused_request_is_not_retried(monkeypatch, fetch_state):
    requested = _refusing(monkeypatch)
    assert _determine_link_type(_book(1)) == []
    assert _determine_link_type(_book(1)) == []
    assert requested == [_book(1)]


def test_fetching_stops_after_refusals_in_a_row(monkeypatch, fetch_state):
    requested = _refusing(monkeypatch, 429)
    for n in range(1, 10):
        assert _determine_link_type(_book(n)) == []
    assert requested == [_book(n) for n in range(1, g.REFUSED_LIMIT + 1)]
    # Nothing unresolved is written to the cache, so the next run asks again.
    assert g._URL_CACHE == {}


def test_requests_are_spaced_out(monkeypatch, fetch_state):
    class _Page:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            return "<title>Krstna knjiga</title>".encode()

    monkeypatch.setattr(g.urllib.request, "urlopen", lambda *a, **k: _Page())
    monkeypatch.setattr(g.time, "monotonic", lambda: 100.0)
    assert _determine_link_type(_book(1)) == ["birth"]
    assert _determine_link_type(_book(2)) == ["birth"]
    assert fetch_state == [g.FETCH_INTERVAL]
    # A cached book costs no request and no wait.
    assert _determine_link_type(_book(1) + "?pg=4") == ["birth"]
    assert fetch_state == [g.FETCH_INTERVAL]
