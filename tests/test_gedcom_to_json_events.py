import os
import tempfile
import textwrap
import pytest
from gedcom.parser import Parser
from tools.gedcom_to_json import (
    build_sources_dict,
    extract_year,
    get_event_data,
    _is_placeholder_family,
    _link_from_subelement,
)


def _roots(gedcom_str: str):
    fd, path = tempfile.mkstemp(suffix=".ged")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(textwrap.dedent(gedcom_str))
    try:
        parser = Parser()
        parser.parse_file(path, False)
        return list(parser.get_root_child_elements())
    finally:
        os.unlink(path)


def _fam(gedcom_str: str):
    return next(e for e in _roots(gedcom_str) if e.get_tag() == "FAM")


# ---------------------------------------------------------------------------
# EVEN / TYPE Marriage as MARR
# ---------------------------------------------------------------------------

def test_even_type_marriage_used_as_marr():
    fam = _fam("""\
        0 HEAD
        0 @F1@ FAM
        1 EVEN
        2 TYPE Marriage
        2 DATE 9 NOV 1840
        2 PLAC Surgern
        0 TRLR
    """)
    assert get_event_data(fam, "MARR")[:2] == ("9 NOV 1840", "Surgern")


def test_real_marr_wins_over_even_marriage():
    fam = _fam("""\
        0 HEAD
        0 @F1@ FAM
        1 EVEN
        2 TYPE Marriage
        2 DATE EST 8 MAY 1874
        1 MARR
        2 DATE ABT 8 FEB 1874
        0 TRLR
    """)
    assert get_event_data(fam, "MARR")[0] == "ABT 8 FEB 1874"


def test_empty_marr_skipped_for_even_marriage():
    fam = _fam("""\
        0 HEAD
        0 @F1@ FAM
        1 MARR Y
        1 EVEN
        2 TYPE Marriage
        2 DATE 9 OCT 1848
        2 PLAC Osilnica
        0 TRLR
    """)
    assert get_event_data(fam, "MARR")[:2] == ("9 OCT 1848", "Osilnica")


def test_other_even_types_ignored():
    fam = _fam("""\
        0 HEAD
        0 @F1@ FAM
        1 EVEN
        2 TYPE Oklici
        2 DATE 1 OCT 1848
        0 TRLR
    """)
    assert get_event_data(fam, "MARR") == ("", "", [])


# ---------------------------------------------------------------------------
# Source URLs: NOTE on the source record, citation URL precedence
# ---------------------------------------------------------------------------

_URL = "https://data.matricula-online.eu/sl/slovenia/maribor/mala-nedelja/01465/?pg="


def test_source_note_url_with_citation_page():
    roots = _roots(f"""\
        0 HEAD
        0 @I1@ INDI
        1 BIRT
        2 SOUR @S1@
        3 PAGE 78
        0 @S1@ SOUR
        1 TITL Matična krstna knjiga Mala Nedelja 1894
        1 NOTE {_URL}1
        0 TRLR
    """)
    sources = build_sources_dict(roots)
    cite = roots[1].get_child_elements()[0].get_child_elements()[0]
    assert _link_from_subelement(cite, sources) == [_URL + "78"]


def test_citation_url_wins_over_source_note_url():
    roots = _roots(f"""\
        0 HEAD
        0 @I1@ INDI
        1 BIRT
        2 SOUR @S1@
        3 PAGE {_URL}19
        0 @S1@ SOUR
        1 TITL Matična krstna knjiga
        1 NOTE https://data.matricula-online.eu/sl/slovenia/ljubljana/semic/02150/?pg=140
        0 TRLR
    """)
    sources = build_sources_dict(roots)
    cite = roots[1].get_child_elements()[0].get_child_elements()[0]
    assert _link_from_subelement(cite, sources) == [_URL + "19"]


# ---------------------------------------------------------------------------
# Marriage on a spouse's INDI (EVEN / TYPE MARR) as fallback for the FAM
# ---------------------------------------------------------------------------

def _marriage_of_f1(gedcom_str: str):
    """Run the full conversion and return the marriage of the @I1@ + @I2@ family."""
    import json
    from tools import gedcom_to_json as g
    with tempfile.TemporaryDirectory() as in_dir, tempfile.TemporaryDirectory() as out_dir:
        with open(os.path.join(in_dir, "Test.ged"), "w", encoding="utf-8") as f:
            f.write(textwrap.dedent(gedcom_str))
        g._process_one_file("Test.ged", True, {}, in_dir, out_dir)
        with open(os.path.join(out_dir, "Test-families.json"), encoding="utf-8") as f:
            fams = json.load(f)
    return next(r["marriage"] for r in fams if r["wife"]["id"] == "@I2@")


_INDI_MARR = """\
    0 HEAD
    0 @I1@ INDI
    1 NAME Janez /Novak/
    1 EVEN
    2 TYPE {type}
    2 DATE 3 FEB 1879
    2 PLAC Ig
    1 FAMS @F1@
    {extra_fams}
    0 @I2@ INDI
    1 NAME Marija /Kos/
    1 FAMS @F1@
    0 @F1@ FAM
    1 HUSB @I1@
    1 WIFE @I2@
    {fam_marr}
    0 @F2@ FAM
    1 HUSB @I1@
    0 TRLR
"""


def test_indi_marriage_used_when_single_family():
    marriage = _marriage_of_f1(_INDI_MARR.format(type="MARR", extra_fams="", fam_marr=""))
    assert marriage == {"date": "3 FEB 1879", "place": "Ig"}


def test_indi_marriage_poroka():
    marriage = _marriage_of_f1(_INDI_MARR.format(type="Poroka", extra_fams="", fam_marr=""))
    assert marriage["date"] == "3 FEB 1879"


def test_indi_marriage_ignored_when_several_families():
    marriage = _marriage_of_f1(_INDI_MARR.format(type="MARR", extra_fams="1 FAMS @F2@", fam_marr=""))
    assert marriage == {"date": "", "place": ""}


def test_fam_marriage_wins_over_indi_marriage():
    marriage = _marriage_of_f1(_INDI_MARR.format(
        type="MARR", extra_fams="", fam_marr="1 MARR\n    2 DATE 1 JAN 1880"))
    assert marriage["date"] == "1 JAN 1880"


def test_spouse_marriage_with_date_preferred():
    marriage = _marriage_of_f1("""\
        0 HEAD
        0 @I1@ INDI
        1 NAME Janez /Novak/
        1 EVEN
        2 TYPE MARR
        2 PLAC Ig
        1 FAMS @F1@
        0 @I2@ INDI
        1 NAME Marija /Kos/
        1 EVEN
        2 TYPE Marriage
        2 DATE 3 FEB 1879
        2 PLAC Ig
        1 FAMS @F1@
        0 @F1@ FAM
        1 HUSB @I1@
        1 WIFE @I2@
        0 TRLR
    """)
    assert marriage == {"date": "3 FEB 1879", "place": "Ig"}


# ---------------------------------------------------------------------------
# extract_year — GEDCOM date grammar
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "date, year",
    [
        ("5 JAN 1850", 1850),
        ("BEF 1850", 1850),
        ("ABT 1700/01", 1700),
        ("BET 1850 AND 1860", 1850),
        ("FROM 5 JAN 1850 TO 1860", 1850),
        ("INT 1850 (copied 1902)", 1850),
        ("@#DJULIAN@ 5 JAN 1850", 1850),
        ("@#DGREGORIAN@ 1850", 1850),
        ("ABT 850", 850),
        ("0850", 850),
        ("EST 1850 B.C.", -1850),
        ("850 BC", -850),
        ("ABT 0850 BCE", -850),
        ("@#DHEBREW@ 5 TSH 5600", None),
        ("@#DFRENCH R@ 1 VEND 0008", None),
        ("@#DUNKNOWN@ 1850", None),
        ("(died young)", None),
        ("", None),
        (None, None),
    ],
)
def test_extract_year(date, year):
    assert extract_year(date) == year


# ---------------------------------------------------------------------------
# Placeholder-only families (fam_partner_private keeps them redacted)
# ---------------------------------------------------------------------------

def _p(ptr, name, surname=""):
    return {"id": ptr, "name": name, "surname": surname, "sex": "", "date_of_birth": ""}


def _family(husband, wife, children=(), marriage=("", ""), **extra):
    record = {
        "husband": husband,
        "wife": wife,
        "marriage": {"date": marriage[0], "place": marriage[1]},
    }
    if children:
        record["children_list"] = list(children)
    record.update(extra)
    return record


PRIV_H = _p("@I1@", "<private>")
PRIV_W = _p("@I2@", "<private>")
NO_ONE = _p("", "")


@pytest.mark.parametrize("record", [
    _family(PRIV_H, PRIV_W),
    _family(PRIV_H, PRIV_W, [_p("@I3@", "<private>")], ("<private>", "<private>")),
    _family(PRIV_H, NO_ONE),
    _family(_p("@I1@", "NN"), PRIV_W),
])
def test_placeholder_family_dropped(record):
    assert _is_placeholder_family(record)


@pytest.mark.parametrize("record", [
    _family(_p("@I1@", "Janez", "Kovačič"), PRIV_W),
    _family(PRIV_H, PRIV_W, [_p("@I3@", "Marija", "Kovačič")]),
    _family(PRIV_H, PRIV_W, marriage=("1890", "")),
    _family(PRIV_H, PRIV_W, links=["https://data.matricula-online.eu/x"]),
    _family(_p("@I1@", "NN", "Kovačič"), PRIV_W),
])
def test_family_with_searchable_data_kept(record):
    assert not _is_placeholder_family(record)


# ---------------------------------------------------------------------------
# --persons-only: a source GEDCOM whose families only name a record's parents
# ---------------------------------------------------------------------------

_SOURCE_GED = """\
    0 HEAD
    0 @S1@ SOUR
    1 TITL Smrtne žrtve
    0 @O1@ INDI
    1 NAME Tomaž /Novak/
    1 SEX M
    1 FAMS @F1@
    0 @M1@ INDI
    1 NAME Marija /Kos/
    1 SEX F
    1 FAMS @F1@
    0 @I1@ INDI
    1 NAME Jože /Novak/
    1 SEX M
    1 DEAT
    2 DATE JUN 1945
    1 FAMC @F1@
    1 SOUR @S1@
    2 PAGE https://www.sistory.si/ww2/ABC
    0 @F1@ FAM
    1 HUSB @O1@
    1 WIFE @M1@
    1 CHIL @I1@
    0 TRLR
"""


def test_persons_only_keeps_records_and_names_parents_without_id():
    import json
    from tools import gedcom_to_json as g
    with tempfile.TemporaryDirectory() as in_dir, tempfile.TemporaryDirectory() as out_dir:
        with open(os.path.join(in_dir, "SIstory-WW2-military.ged"), "w", encoding="utf-8") as f:
            f.write(textwrap.dedent(_SOURCE_GED))
        meta, _ = g._process_one_file(
            "SIstory-WW2-military.ged", True, {}, in_dir, out_dir, persons_only=True)
        assert sorted(os.listdir(out_dir)) == ["SIstory-WW2-military-persons.json"]
        with open(os.path.join(out_dir, "SIstory-WW2-military-persons.json"), encoding="utf-8") as f:
            persons = json.load(f)
    assert meta["contributor"] == "SIstory-WW2-military"
    assert meta["families_count"] == 0
    assert [p["id"] for p in persons] == ["@I1@"]
    assert persons[0]["links"] == ["https://www.sistory.si/ww2/ABC"]
    assert [(p["name"], p["surname"]) for p in persons[0]["parents_list"]] == [
        ("Tomaž", "Novak"), ("Marija", "Kos")]
    assert all("id" not in p for p in persons[0]["parents_list"])
