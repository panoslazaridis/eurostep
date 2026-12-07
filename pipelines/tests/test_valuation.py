from pipelines.valuation import (
    PlayerInputs,
    SeasonInput,
    age_factor,
    compute_valuation,
    load_calibration,
    nba_adapter_factor,
)

CAL = load_calibration()


def season(season_id="E2025", comp="E", pir36=15.0, minutes=800, share=0.7):
    return SeasonInput(
        season_id=season_id, competition=comp, pir_per36=pir36,
        minutes=minutes, minutes_share=share,
    )


def value_of(inputs):
    result = compute_valuation(inputs, CAL)
    assert result is not None
    return result.value_eur


def test_star_lands_in_reported_top_range():
    star = PlayerInputs(
        player_id="STAR", age=28, position="Forward",
        seasons=[
            season(pir36=25, minutes=1100, share=0.8),
            season("E2024", pir36=24, minutes=1050, share=0.78),
            season("E2023", pir36=22, minutes=1000, share=0.75),
        ],
    )
    v = value_of(star)
    assert 2_500_000 <= v <= 6_000_000  # top EuroLeague players ~€4-5M


def test_eurocup_rotation_lands_in_reported_range():
    rotation = PlayerInputs(
        player_id="ROT", age=27, position="Guard",
        seasons=[
            season("U2025", comp="U", pir36=11, minutes=550, share=0.5),
            season("U2024", comp="U", pir36=10, minutes=500, share=0.48),
        ],
    )
    v = value_of(rotation)
    assert 100_000 <= v <= 500_000  # EuroCup rotation ~€150-400k


def test_veteran_decline_beats_same_stats_at_36():
    seasons = [season(pir36=18, minutes=900, share=0.7)]
    prime = PlayerInputs("A", age=27, position="Guard", seasons=seasons)
    veteran = PlayerInputs("B", age=36, position="Guard", seasons=seasons)
    assert value_of(prime) > value_of(veteran) * 1.5


def test_mild_drop_at_33_sharp_after_35():
    # 33 is only a slight step down from peak; 36 falls off a cliff.
    assert 0.88 <= age_factor(33, CAL) <= 0.92
    assert age_factor(36, CAL) < age_factor(35, CAL) * 0.75
    assert age_factor(36, CAL) < age_factor(33, CAL) * 0.6


def test_youth_premium_beats_plain_age_curve():
    seasons = [season(pir36=14, minutes=700, share=0.6)]
    young = PlayerInputs("A", age=20, position="Guard", seasons=seasons)
    # 20yo (0.85 × 1.10) beats a 34yo on the mild pre-cliff decline
    older = PlayerInputs("B", age=34, position="Guard", seasons=seasons)
    assert value_of(young) > value_of(older)


def test_low_minutes_shrink_toward_position_mean():
    # 60 fantastic minutes should NOT out-value a solid full season
    wonder = PlayerInputs(
        "W", age=26, position="Guard",
        seasons=[season(pir36=35, minutes=60, share=0.9)],
        position_mean_pir36=10.0,
    )
    solid = PlayerInputs(
        "S", age=26, position="Guard",
        seasons=[season(pir36=16, minutes=900, share=0.7)],
        position_mean_pir36=10.0,
    )
    assert value_of(solid) > value_of(wonder)


def test_eurocup_discount_applies():
    el = PlayerInputs("A", age=26, position="Guard",
                      seasons=[season(comp="E", pir36=15, minutes=800, share=0.7)])
    ec = PlayerInputs("B", age=26, position="Guard",
                      seasons=[season("U2025", comp="U", pir36=15, minutes=800, share=0.7)])
    assert value_of(el) > value_of(ec) * 1.4


def test_nba_cap_limits_nba_only_inflation():
    capped = PlayerInputs(
        "C", age=27, position="Guard",
        seasons=[
            season("E2025", comp="E", pir36=12, minutes=700, share=0.6),
            season("N2024", comp="N", pir36=30, minutes=1500, share=0.8),
        ],
    )
    uncapped_equivalent = PlayerInputs(
        "D", age=27, position="Guard",
        seasons=[
            season("E2025", comp="E", pir36=12, minutes=700, share=0.6),
            season("E2024", comp="E", pir36=30, minutes=1500, share=0.8),
        ],
    )
    assert value_of(capped) < value_of(uncapped_equivalent)


def test_nba_adapter_boosts_proven_euro_producers():
    seasons = [season(pir36=20, minutes=1000, share=0.75)]
    plain = PlayerInputs("A", age=30, position="Guard", seasons=seasons, nba_career_minutes=0)
    adapted = PlayerInputs(
        "B", age=30, position="Guard", seasons=seasons, nba_career_minutes=9000
    )
    assert value_of(adapted) > value_of(plain) * 1.2
    # No Euro production → no boost even with a long NBA career.
    assert nba_adapter_factor(0.0, 10000, CAL) == 1.0
    assert nba_adapter_factor(2.0, 10000, CAL) == 1.0


def test_no_seasons_returns_none():
    empty = PlayerInputs("E", age=25, position="Guard", seasons=[])
    assert compute_valuation(empty, CAL) is None


def test_age_factor_interpolates_and_clamps():
    assert age_factor(26, CAL) == 1.0
    assert age_factor(45, CAL) == age_factor(40, CAL)
    assert age_factor(30, CAL) < 1.0
    # unknown age is conservative, not flattering
    assert age_factor(None, CAL) <= 0.5


def test_bands_not_points():
    result = compute_valuation(
        PlayerInputs("A", age=26, position="Guard", seasons=[season()]), CAL
    )
    assert result.value_low < result.value_eur < result.value_high
