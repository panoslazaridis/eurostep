from pipelines.lib.identity import match_nba, normalize_name


def test_normalize_strips_accents_and_reorders():
    assert normalize_name("MIROTIĆ, NIKOLA") == "nikola mirotic"
    assert normalize_name("Nikola Mirotić") == "nikola mirotic"
    assert normalize_name("DÖNTAY, ŞEHMUS") == "sehmus dontay"


def test_normalize_handles_punctuation():
    assert normalize_name("SHORTS, T.J.") == "t j shorts"
    assert normalize_name("T.J. Shorts") == "t j shorts"


def test_match_requires_name_and_birth_date():
    candidates = [
        {"person_id": 1, "name": "Nikola Mirotic", "birth_date": "1991-02-11"},
    ]
    status, pid = match_nba("MIROTIĆ, NIKOLA", "1991-02-11", candidates)
    assert (status, pid) == ("matched", 1)

    status, pid = match_nba("MIROTIĆ, NIKOLA", "1990-01-01", candidates)
    assert (status, pid) == ("no_match", None)


def test_missing_birth_date_never_matches():
    candidates = [{"person_id": 1, "name": "John Smith", "birth_date": "1990-05-05"}]
    assert match_nba("SMITH, JOHN", None, candidates) == ("no_match", None)


def test_two_identical_candidates_is_ambiguous():
    candidates = [
        {"person_id": 1, "name": "John Smith", "birth_date": "1990-05-05"},
        {"person_id": 2, "name": "John Smith", "birth_date": "1990-05-05"},
    ]
    assert match_nba("SMITH, JOHN", "1990-05-05", candidates) == ("ambiguous", None)
