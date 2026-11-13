from tools.collation import sort_key


def test_slovenian_letters_sort_after_their_base_letter():
    words = ["Žagar", "zupan", "Čuk", "Cvet", "Ćosić", "Dolenc", "Đurić",
             "Šuštar", "Sever", "Tomc", "čebulj"]
    assert sorted(words, key=sort_key) == [
        "Cvet", "čebulj", "Čuk", "Ćosić", "Dolenc", "Đurić",
        "Sever", "Šuštar", "Tomc", "zupan", "Žagar"]


def test_case_and_accents_are_secondary():
    assert sorted(["Óra", "Oblak", "ana", "Ana"], key=sort_key) == [
        "ana", "Ana", "Oblak", "Óra"]


def test_none_sorts_as_empty():
    assert sort_key(None) == sort_key("")
