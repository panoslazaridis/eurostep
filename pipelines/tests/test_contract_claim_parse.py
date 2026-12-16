from pipelines.lib.claim_parse import find_known_players, parse_claim_headline
from pipelines.lib.contract_parse import parse_contract_headline
from pipelines.lib.identity import normalize_name
from pipelines.lib.resolve import resolve_player


def test_contract_until_year():
    p = parse_contract_headline("Paris signs Rodrigue Beaubois until 2028 - Eurohoops")
    assert p is not None
    assert p.name == "Rodrigue Beaubois"
    assert p.end_year == 2028


def test_contract_without_year_dropped():
    assert parse_contract_headline("Paris signs veteran guard Rodrigue Beaubois") is None


def test_claim_interest():
    p2 = parse_claim_headline("Kevin Love emerges as a potential target for EuroLeague clubs")
    assert p2 is not None
    assert p2.claim_type == "interest"
    assert p2.name == "Kevin Love"


def test_claim_club_first_link():
    p = parse_claim_headline("Olympiacos linked with Kevin Love for next season - BasketNews")
    assert p is not None
    assert p.name == "Kevin Love"
    assert p.claim_type == "interest"


def test_claim_set_to_sign():
    p = parse_claim_headline("Mike James set to sign with Monaco extension - Eurohoops")
    assert p is not None
    assert p.claim_type == "signing"


def test_claim_skips_injury_report():
    assert parse_claim_headline("EuroLeague injury report Round 15 - Eurohoops") is None


def test_dorsey_paok_denial_via_name_scan():
    phrases = [(normalize_name("Tyler Dorsey"), "009849")]
    p = parse_claim_headline(
        "Olympiacos denies talks about negotiations with PAOK for Tyler Dorsey - Eurohoops",
        phrases=phrases,
    )
    assert p is not None
    assert p.claim_type == "denial"
    assert "Dorsey" in p.name or "dorsey" in normalize_name(p.name)


def test_dorsey_transfer_rumors_via_name_scan():
    phrases = [(normalize_name("Tyler Dorsey"), "009849")]
    p = parse_claim_headline(
        "Olympiacos categorically deny Tyler Dorsey transfer rumors",
        phrases=phrases,
    )
    assert p is not None
    assert normalize_name(p.name) == "tyler dorsey"


def test_dorsey_pursuit_via_name_scan():
    phrases = [(normalize_name("Tyler Dorsey"), "009849")]
    p = parse_claim_headline(
        "Reports suggest progress in PAOK's pursuit of Tyler Dorsey from Olympiacos",
        phrases=phrases,
    )
    assert p is not None
    assert p.claim_type in ("interest", "talks")


def test_find_known_players_longest_first():
    phrases = [
        ("tyler dorsey", "009849"),
        ("mike james", "1"),
    ]
    hits = find_known_players(
        "Olympiacos deny Tyler Dorsey transfer rumors", phrases
    )
    assert hits and hits[0][1] == "009849"


def test_resolve_unique_surname_fallback():
    index = {"nikola mirotic": ["P1"], "dangelo russell": ["P5"]}
    surnames = {
        "mirotic": [("P1", "nikola mirotic")],
        "james": [("P2", "lebron james"), ("P3", "mike james")],
        "russell": [
            ("P4", "angelo russell"),
            ("P5", "dangelo russell"),
            ("P6", "daron russell"),
        ],
    }
    assert resolve_player("Nikola Mirotic", index, surnames) == "P1"
    assert resolve_player("Niko Mirotic", index, surnames) is None
    assert resolve_player("LeBron James", index, surnames) == "P2"
    assert resolve_player("Dangelo Russell", index, surnames) == "P5"
    assert resolve_player("D'Angelo Russell", {}, surnames) == "P5"
    assert resolve_player("Angelo Russell", {}, surnames) == "P4"
    assert (
        resolve_player("D'Angelo Russell", {}, {"russell": [("P6", "daron russell")]})
        is None
    )


def test_claim_curly_apostrophe_name():
    p = parse_claim_headline(
        "D\u2019Angelo Russell leaves China, offered to EuroLeague teams - Eurohoops"
    )
    assert p is not None
    assert p.name == "D'Angelo Russell"
