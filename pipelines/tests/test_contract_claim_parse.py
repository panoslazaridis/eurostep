from pipelines.lib.claim_parse import parse_claim_headline
from pipelines.lib.contract_parse import parse_contract_headline


def test_contract_until_year():
    p = parse_contract_headline("Paris signs Rodrigue Beaubois until 2028 - Eurohoops")
    assert p is not None
    assert p.name == "Rodrigue Beaubois"
    assert p.end_year == 2028


def test_contract_without_year_dropped():
    assert parse_contract_headline("Paris signs veteran guard Rodrigue Beaubois") is None


def test_claim_interest():
    p = parse_claim_headline(
        "D'Angelo Russell leaves China, offered to EuroLeague teams - Eurohoops"
    )
    # May or may not extract depending on pattern; interest/offered
    # Prefer: offered-to style on a name
    p2 = parse_claim_headline("Kevin Love emerges as a potential target for EuroLeague clubs")
    assert p2 is not None
    assert p2.claim_type == "interest"


def test_claim_skips_injury_report():
    assert parse_claim_headline("EuroLeague injury report Round 15 - Eurohoops") is None
