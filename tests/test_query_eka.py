import csv
import io
import subprocess
import sys
from pathlib import Path

GED = """0 HEAD
1 CHAR UTF-8
0 @I1@ INDI
1 NAME Luka /Renko/
1 SEX M
1 _STP Y
1 FAMC @F1@
0 @I2@ INDI
1 NAME Janez /Renko/
1 SEX M
1 BIRT
2 DATE 1950
1 FAMC @F2@
1 FAMS @F1@
0 @I3@ INDI
1 NAME Ana /Kovač/
1 SEX F
1 FAMC @F3@
1 FAMS @F1@
0 @I4@ INDI
1 NAME Jakob /Renka/
1 SEX M
1 BIRT
2 DATE ABT 1900
2 PLAC Ravna Gora
1 FAMS @F2@
1 FAMC @F4@
0 @I5@ INDI
1 NAME Marija /Novak/
1 SEX F
1 CHR
2 DATE 12 MAR 1920
2 PLAC Semič
1 FAMS @F3@
0 @I6@ INDI
1 NAME Adoptivni /Oče/
1 SEX M
1 FAMS @F4@
0 @I7@ INDI
1 NAME Eva /Sama/
1 SEX F
0 @F1@ FAM
1 HUSB @I2@
1 WIFE @I3@
1 CHIL @I1@
0 @F2@ FAM
1 HUSB @I4@
1 CHIL @I2@
0 @F3@ FAM
1 WIFE @I5@
1 CHIL @I3@
0 @F4@ FAM
1 HUSB @I6@
1 CHIL @I4@
0 TRLR
"""

ROOT = Path(__file__).resolve().parent.parent


def _run(tmp_path, *args):
    ged = tmp_path / "t.ged"
    # Jakob's FAMC to the adoptive father is marked PEDI adopted
    ged.write_text(GED.replace("1 FAMC @F4@", "1 FAMC @F4@\n2 PEDI adopted"),
                   encoding="utf-8")
    res = subprocess.run(
        [sys.executable, "tools/gedcom_query.py", str(ged), *args],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    return res.stdout


def test_home_person_default(tmp_path):
    out = _run(tmp_path, "--eka")
    assert out.splitlines() == [
        "Y-DNA  Jakob Renka *ABT 1900 Ravna Gora (2 gen.)",
        "mtDNA  Marija Novak *bapt. 12 MAR 1920 Semič (2 gen.)",
    ]


def test_csv_multiple_persons_and_female_without_father(tmp_path):
    out = _run(tmp_path, "--person", "@I1@", "@I7@", "--eka", "--csv", "--id")
    rows = list(csv.reader(io.StringIO(out)))
    assert rows[0] == ["Person", "Line", "ID", "Name", "Surname", "Birth",
                       "Place", "Generations"]
    assert rows[1:] == [
        ["Luka Renko", "Y-DNA", "@I4@", "Jakob", "Renka", "ABT 1900", "Ravna Gora", "2"],
        ["Luka Renko", "mtDNA", "@I5@", "Marija", "Novak", "bapt. 12 MAR 1920", "Semič", "2"],
        ["Eva Sama", "Y-DNA", "", "", "", "", "", ""],
        ["Eva Sama", "mtDNA", "@I7@", "Eva", "Sama", "", "", "0"],
    ]


def test_cycle_does_not_loop(tmp_path):
    ged = tmp_path / "c.ged"
    ged.write_text(
        "0 HEAD\n1 CHAR UTF-8\n"
        "0 @I1@ INDI\n1 NAME A /X/\n1 SEX M\n1 FAMC @F1@\n1 FAMS @F2@\n"
        "0 @I2@ INDI\n1 NAME B /X/\n1 SEX M\n1 FAMC @F2@\n1 FAMS @F1@\n"
        "0 @F1@ FAM\n1 HUSB @I2@\n1 CHIL @I1@\n"
        "0 @F2@ FAM\n1 HUSB @I1@\n1 CHIL @I2@\n0 TRLR\n",
        encoding="utf-8",
    )
    res = subprocess.run(
        [sys.executable, "tools/gedcom_query.py", str(ged), "--person", "@I1@", "--eka"],
        cwd=ROOT, capture_output=True, text=True, check=True, timeout=30,
    )
    assert res.stdout.splitlines()[0] == "Y-DNA  B X (1 gen.)"


def test_last_surname_skips_given_name_only_ancestors(tmp_path):
    ged = tmp_path / "s.ged"
    ged.write_text(
        "0 HEAD\n1 CHAR UTF-8\n"
        "0 @I1@ INDI\n1 NAME Zoran /Jekovec/\n1 SEX M\n1 FAMC @F1@\n"
        "0 @I2@ INDI\n1 NAME Ana /Kos/\n1 SEX F\n1 BIRT\n2 DATE 1900\n1 FAMC @F2@\n1 FAMS @F1@\n"
        "0 @I3@ INDI\n1 NAME Marija /NN/\n1 SEX F\n1 FAMC @F3@\n1 FAMS @F2@\n"
        "0 @I4@ INDI\n1 NAME Neža //\n1 SEX F\n1 FAMS @F3@\n"
        "0 @F1@ FAM\n1 WIFE @I2@\n1 CHIL @I1@\n"
        "0 @F2@ FAM\n1 WIFE @I3@\n1 CHIL @I2@\n"
        "0 @F3@ FAM\n1 WIFE @I4@\n1 CHIL @I3@\n0 TRLR\n",
        encoding="utf-8",
    )

    def run(*extra):
        return subprocess.run(
            [sys.executable, "tools/gedcom_query.py", str(ged),
             "--person", "@I1@", "--eka", *extra],
            cwd=ROOT, capture_output=True, text=True, check=True,
        ).stdout.splitlines()

    assert run()[1] == "mtDNA  Neža (3 gen.)"
    assert run("--last-surname")[1] == "mtDNA  Ana Kos *1900 (1 gen.)"


def test_whole_lines(tmp_path):
    out = _run(tmp_path, "--y-dna", "--mt-dna", "--id")
    assert out.splitlines() == [
        "Y-DNA line of Luka Renko:",
        "   0 @I1@ Luka Renko",
        "   1 @I2@ Janez Renko *1950",
        "   2 @I4@ Jakob Renka *ABT 1900 Ravna Gora",
        "",
        "mtDNA line of Luka Renko:",
        "   0 @I1@ Luka Renko",
        "   1 @I3@ Ana Kovač",
        "   2 @I5@ Marija Novak *bapt. 12 MAR 1920 Semič",
    ]


def test_whole_line_csv_and_female_without_father(tmp_path):
    out = _run(tmp_path, "--person", "@I7@", "@I3@", "--y-dna", "--csv")
    rows = list(csv.reader(io.StringIO(out)))
    assert rows == [
        ["Person", "Line", "Generation", "Name", "Surname", "Birth", "Place"],
        ["Ana Kovač", "Y-DNA", "", "", "", "", ""],
        ["Eva Sama", "Y-DNA", "", "", "", "", ""],
    ]
