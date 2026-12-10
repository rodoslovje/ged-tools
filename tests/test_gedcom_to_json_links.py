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
# Arolsen Archives: document, archival unit (personal file) and name search
# ---------------------------------------------------------------------------

_AROLSEN = "https://collections.arolsen-archives.org"
_AROLSEN_FILE = f"{_AROLSEN}/en/archive/1-1-6-2_01010602-047-482"
_AROLSEN_DOC = f"{_AROLSEN}/en/document/130432394"
_AROLSEN_SEARCH = f"{_AROLSEN}/en/search?s=Fettich%20Otto"


def test_arolsen_source_pages_are_person_links_in_gedcom_order(no_http):
    persons = _persons(f"""\
        0 HEAD
        0 @S1@ SOUR
        1 TITL Arolsen Archives - Online Archive
        1 PUBL {_AROLSEN}/
        0 @I1@ INDI
        1 NAME Otto /Fettich/
        1 BIRT
        2 DATE 1 JUN 1885
        2 PLAC Ljubljana
        2 NOTE Kraj rojstva v viru: Laibach
        1 DEAT
        2 DATE 27 JAN 1945
        2 PLAC Dachau
        1 SOUR @S1@
        2 PAGE {_AROLSEN_FILE}
        1 SOUR @S1@
        2 PAGE {_AROLSEN_DOC}
        1 SOUR @S1@
        2 PAGE {_AROLSEN_SEARCH}
        0 TRLR
    """)
    assert [p["id"] for p in persons] == ["@I1@"]
    assert persons[0]["links"] == [_AROLSEN_FILE, _AROLSEN_DOC, _AROLSEN_SEARCH]
    assert persons[0]["birth"] == {"date": "1 JUN 1885", "place": "Ljubljana"}
    assert no_http == []


def test_arolsen_link_keeps_person_without_any_event(no_http):
    """A list entry with a name only: the link is all there is, and it keeps the person."""
    persons = _persons(f"""\
        0 HEAD
        0 @S1@ SOUR
        1 TITL Arolsen Archives - Online Archive
        0 @I1@ INDI
        1 NAME Ana /Primer/
        1 SOUR @S1@
        2 PAGE {_AROLSEN}/en/document/123456
        0 TRLR
    """)
    assert [p["id"] for p in persons] == ["@I1@"]
    assert persons[0]["links"] == [f"{_AROLSEN}/en/document/123456"]
    assert no_http == []


def test_arolsen_url_in_note(no_http):
    persons = _persons(f"""\
        0 HEAD
        0 @I1@ INDI
        1 NAME Otto /Fettich/
        1 SEX M
        1 NOTE Osebni dosje iz Dachaua ({_AROLSEN_FILE}).
        0 TRLR
    """)
    assert persons[0]["links"] == [_AROLSEN_FILE]
    assert no_http == []


@pytest.mark.parametrize(
    "text, links",
    [
        (_AROLSEN_FILE, [_AROLSEN_FILE]),
        (f"Vir: {_AROLSEN_DOC}, Arolsen Archives", [_AROLSEN_DOC]),
        (f"{_AROLSEN}/de/document/10042438", [f"{_AROLSEN}/de/document/10042438"]),
        (f"{_AROLSEN_FILE} in {_AROLSEN_DOC}.", [_AROLSEN_FILE, _AROLSEN_DOC]),
        (f"{_AROLSEN_DOC} {_AROLSEN_DOC}", [_AROLSEN_DOC]),
        (_AROLSEN_SEARCH, [_AROLSEN_SEARCH]),
        (f"{_AROLSEN}/en/search?s=%C5%BDu%C5%BEek%20%C4%8Crt", [f"{_AROLSEN}/en/search?s=%C5%BDu%C5%BEek%20%C4%8Crt"]),
        # the archive itself and its pages that show no record or search result
        (f"{_AROLSEN}/", []),
        (f"{_AROLSEN}/en/archive", []),
        (f"{_AROLSEN}/en/search", []),
        (f"{_AROLSEN}/en/help", []),
        ("https://arolsen-archives.org/en/search-explore/", []),
    ],
)
def test_find_all_links_arolsen(text, links):
    assert _find_all_links(text) == links


@pytest.mark.parametrize("url", [_AROLSEN_FILE, _AROLSEN_DOC, _AROLSEN_SEARCH])
def test_arolsen_link_type_is_not_fetched(url, no_http):
    assert _determine_link_type(url) == []
    assert no_http == []


def test_arolsen_name_search_sorts_last_and_records_keep_their_order():
    dlib = "https://www.dlib.si/details/URN:NBN:SI:DOC-ABC123"
    # file and documents sort with other sources, in the order given; the search goes after everything
    assert _dedup_links([_AROLSEN_SEARCH, _AROLSEN_FILE, dlib, _AROLSEN_DOC, _SBI, _MATRICULA]) == [
        _MATRICULA, _SBI, _AROLSEN_FILE, dlib, _AROLSEN_DOC, _AROLSEN_SEARCH,
    ]


# The archive's pages exist in German and English: /de/… and /en/… are the same record.

_AROLSEN_FILE_DE = f"{_AROLSEN}/de/archive/1-1-6-2_01010602-047-482/"
_AROLSEN_DOC_DE = f"{_AROLSEN}/de/document/130432394"
_AROLSEN_SEARCH_DE = f"{_AROLSEN}/de/search?s=Fettich%20Otto"


@pytest.mark.parametrize("url", [
    _AROLSEN_FILE_DE,
    _AROLSEN_DOC_DE,
    _AROLSEN_SEARCH_DE,
    f"{_AROLSEN}/fr/document/130432394",          # a language the archive may add later
    "http://collections.arolsen-archives.org/de/document/130432394",
])
def test_arolsen_any_language_is_recognised_and_not_fetched(url, no_http):
    assert _find_all_links(f"Vir: {url} (Arolsen Archives)") == [url]
    assert _determine_link_type(url) == []
    assert no_http == []


@pytest.mark.parametrize(
    "links, kept",
    [
        # the same record in two languages is one link; the last occurrence is kept
        ([_AROLSEN_DOC, _AROLSEN_DOC_DE], [_AROLSEN_DOC_DE]),
        ([_AROLSEN_DOC_DE, _AROLSEN_DOC], [_AROLSEN_DOC]),
        ([_AROLSEN_FILE_DE, _AROLSEN_FILE], [_AROLSEN_FILE]),          # also with a trailing slash
        ([_AROLSEN_SEARCH, _AROLSEN_SEARCH_DE], [_AROLSEN_SEARCH_DE]),
        (["http://collections.arolsen-archives.org/de/document/130432394", _AROLSEN_DOC], [_AROLSEN_DOC]),
        # different records stay apart, in the order given, whatever their language
        ([_AROLSEN_FILE_DE, _AROLSEN_DOC, f"{_AROLSEN}/de/document/9926297"],
         [_AROLSEN_FILE_DE, _AROLSEN_DOC, f"{_AROLSEN}/de/document/9926297"]),
        # a German name search still goes last
        ([_AROLSEN_SEARCH_DE, _AROLSEN_DOC_DE, _AROLSEN_FILE], [_AROLSEN_DOC_DE, _AROLSEN_FILE, _AROLSEN_SEARCH_DE]),
    ],
)
def test_arolsen_language_variants_are_one_link(links, kept):
    assert _dedup_links(links) == kept


def test_arolsen_language_variants_on_one_person(no_http):
    persons = _persons(f"""\
        0 HEAD
        0 @S1@ SOUR
        1 TITL Arolsen Archives - Online Archive
        0 @I1@ INDI
        1 NAME Otto /Fettich/
        1 BIRT
        2 DATE 1 JUN 1885
        1 SOUR @S1@
        2 PAGE {_AROLSEN_FILE_DE}
        1 SOUR @S1@
        2 PAGE {_AROLSEN_SEARCH_DE}
        1 NOTE Osebni dosje: {_AROLSEN_FILE}
        0 TRLR
    """)
    links = persons[0]["links"]
    assert len(links) == 2
    assert links[0] in (_AROLSEN_FILE, _AROLSEN_FILE_DE)
    assert links[1] == _AROLSEN_SEARCH_DE
    assert no_http == []
