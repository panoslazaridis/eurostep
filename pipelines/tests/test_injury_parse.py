from pipelines.lib.injury_parse import parse_injury_text


def test_ruled_out_list():
    text = "Berk Ugurlu and Wenyen Gabriel are ruled out for Besiktas's game against Panathinaikos."
    rows, _ = parse_injury_text(text)
    by = {r.name: r.status for r in rows}
    assert by["Berk Ugurlu"] == "out"
    assert by["Wenyen Gabriel"] == "out"


def test_available_overrides_prior_out_in_later_sentence():
    text = (
        "Jaylen Nowell has been ruled out since Round 11, "
        "but he is listed as available for Round 15."
    )
    rows, rnd = parse_injury_text(text)
    by = {r.name: r.status for r in rows}
    # Final state for the name should be available (last write wins)
    assert by["Jaylen Nowell"] == "available"
    assert rnd == 11 or rnd == 15


def test_does_not_capture_medical_fields():
    text = "Wenyen Gabriel suffered an ACL injury in Round 13 and is ruled out."
    rows, _ = parse_injury_text(text)
    assert all(r.status in ("out", "available", "questionable") for r in rows)
    assert all("ACL" not in r.name for r in rows)
