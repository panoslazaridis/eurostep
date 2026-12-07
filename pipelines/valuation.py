"""Pipeline D — market value model (weekly).

python -m pipelines.valuation

value = production × age_factor × competition_weight × reliability × scarcity

The core is a pure function (compute_valuation) of explicit inputs and the
calibration file, so any published value can be reproduced from its stored
inputs_json. Full explanation lives on the site's methodology page.
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

import yaml

from pipelines.lib import db
from pipelines.lib.identity import load_nba_pedigree_minutes
from pipelines.lib.qa_gates import run_gates

CALIBRATION_PATH = Path(__file__).resolve().parents[1] / "model" / "calibration.yaml"

EURO_GAME_MINUTES = 40.0
NBA_GAME_MINUTES = 48.0


@dataclass
class SeasonInput:
    season_id: str
    competition: str  # E | U | N
    pir_per36: float
    minutes: float
    minutes_share: float  # of a full-time role


@dataclass
class PlayerInputs:
    player_id: str
    age: int | None
    position: str | None
    seasons: list[SeasonInput] = field(default_factory=list)
    position_mean_pir36: float = 10.0
    # Career NBA minutes across all seasons (pedigree), not limited to the
    # three-year production window.
    nba_career_minutes: float = 0.0


@dataclass
class ValuationRow:
    value_eur: int
    value_low: int
    value_high: int
    signal: float
    factors: dict


def load_calibration() -> dict:
    return yaml.safe_load(CALIBRATION_PATH.read_text())


def age_factor(age: int | None, cal: dict) -> float:
    curve = {int(k): float(v) for k, v in cal["age_curve"].items()}
    if age is None:
        return min(curve.values())  # unknown age: be conservative
    knots = sorted(curve)
    if age <= knots[0]:
        base = curve[knots[0]]
    elif age >= knots[-1]:
        base = curve[knots[-1]]
    else:
        lo = max(k for k in knots if k <= age)
        hi = min(k for k in knots if k >= age)
        base = curve[lo] if lo == hi else (
            curve[lo] + (curve[hi] - curve[lo]) * (age - lo) / (hi - lo)
        )
    if age < 23:
        base *= float(cal["youth_premium_under_23"])
    return base


def nba_adapter_factor(best_euro: float, nba_career_minutes: float, cal: dict) -> float:
    """Premium for players with a real NBA resume who also produce in Europe.

    Pure tourists (NBA minutes, no Euro production) get 1.0. Thin Euro
    samples get a partial boost; stars who adapted get the full premium.
    """
    cfg = cal.get("nba_adapter") or {}
    if not cfg:
        return 1.0
    min_mins = float(cfg["min_career_minutes"])
    if nba_career_minutes < min_mins or best_euro <= 0:
        return 1.0
    floor = float(cfg["min_euro_signal"])
    full = float(cfg["full_boost_euro_signal"])
    if best_euro < floor:
        return 1.0
    # Linear ramp from floor → full signal maps onto 1.0 → max_boost.
    span = max(full - floor, 1e-6)
    t = min(1.0, (best_euro - floor) / span)
    boost = 1.0 + t * (float(cfg["max_boost"]) - 1.0)
    if nba_career_minutes >= float(cfg.get("deep_career_minutes", 1e18)):
        boost *= float(cfg.get("deep_career_extra", 1.0))
    return boost


def compute_valuation(inputs: PlayerInputs, cal: dict) -> ValuationRow | None:
    seasons = [s for s in inputs.seasons if s.minutes > 0][:3]
    if not seasons:
        return None

    comp_weights = cal["competition_weights"]
    shrink_min = float(cal["shrinkage_minutes"])

    # Per-season production signal, shrunk toward the position mean when the
    # sample is thin (10-minute wonders don't top lists).
    signals = []
    best_euro = 0.0
    for s in seasons:
        reliability = min(1.0, s.minutes / shrink_min)
        pir36 = reliability * s.pir_per36 + (1 - reliability) * inputs.position_mean_pir36
        # a thin sample also says nothing about role size — pull the
        # minutes share toward a bench-role prior as well
        share = reliability * s.minutes_share + (1 - reliability) * 0.3
        signal = pir36 * share * float(comp_weights[s.competition])
        signals.append((s, signal))
        if s.competition in ("E", "U"):
            best_euro = max(best_euro, signal)

    # NBA garbage-time cap: NBA season signals can't exceed a multiple of the
    # player's best European season.
    if best_euro > 0:
        cap = best_euro * float(cal["nba_signal_cap_vs_best_euro"])
        signals = [
            (s, min(sig, cap) if s.competition == "N" else sig) for s, sig in signals
        ]

    weights = [float(w) for w in cal["blend_weights"]][: len(signals)]
    total_w = sum(weights)
    blended = sum(w * sig for w, (_, sig) in zip(weights, signals)) / total_w

    a_factor = age_factor(inputs.age, cal)
    scarcity = float(cal["scarcity"].get(inputs.position or "", 1.0))
    adapter = nba_adapter_factor(best_euro, inputs.nba_career_minutes, cal)
    signal = max(0.0, blended) * a_factor * scarcity * adapter

    raw = float(cal["scale_eur"]) * (signal ** float(cal["gamma"]))
    value = int(min(max(raw, float(cal["min_value_eur"])), float(cal["max_value_eur"])))
    band = float(cal["band_pct"])
    return ValuationRow(
        value_eur=value,
        value_low=int(value * (1 - band)),
        value_high=int(value * (1 + band)),
        signal=round(signal, 3),
        factors={
            "blended_production": round(blended, 3),
            "age_factor": round(a_factor, 3),
            "scarcity": scarcity,
            "nba_adapter": round(adapter, 3),
            "nba_career_minutes": round(inputs.nba_career_minutes, 1),
            "best_euro_signal": round(best_euro, 3),
            "seasons_used": [s.season_id for s, _ in signals],
        },
    )


# ---- IO / orchestration ---------------------------------------------------


def pseudo_pir_total(row) -> float | None:
    """PIR for rows that have it (Euroleague); NBA rows get an approximation
    from available box stats (no fouls-drawn/blocks-against in NBA totals)."""
    if row["pir"] is not None:
        return float(row["pir"])
    needed = ("pts", "reb", "ast", "stl", "blk", "tov", "fg2m", "fg2a", "fg3m", "fg3a", "ftm", "fta")
    if any(row[k] is None for k in needed):
        return None
    missed = (row["fg2a"] - row["fg2m"]) + (row["fg3a"] - row["fg3m"]) + (row["fta"] - row["ftm"])
    return (
        row["pts"] + row["reb"] + row["ast"] + row["stl"] + row["blk"]
        - row["tov"] - missed - (row["pf"] or 0)
    )


def latest_stat_year(conn) -> int | None:
    return conn.execute(
        """SELECT MAX(s.start_year) FROM player_season_stats pss
           JOIN seasons s ON s.season_id = pss.season_id
           WHERE pss.source = 'euroleague' AND pss.minutes > 0"""
    ).fetchone()[0]


def build_inputs(conn, player, anchor_year: int, position_means: dict) -> PlayerInputs:
    rows = conn.execute(
        """SELECT pss.*, s.competition, s.start_year
           FROM player_season_stats pss JOIN seasons s ON s.season_id = pss.season_id
           WHERE pss.player_id = ? AND s.start_year > ? AND s.start_year <= ?
           ORDER BY s.start_year DESC,
                    CASE s.competition WHEN 'E' THEN 0 WHEN 'U' THEN 1 ELSE 2 END""",
        (player["player_id"], anchor_year - 3, anchor_year),
    ).fetchall()

    seasons: list[SeasonInput] = []
    seen_years = set()
    for r in rows:
        if r["start_year"] in seen_years:  # one season per year: EL > EC > NBA
            continue
        minutes = r["minutes"] or 0
        games = r["games"] or 0
        pir_total = pseudo_pir_total(r)
        if minutes <= 0 or games <= 0 or pir_total is None:
            continue
        seen_years.add(r["start_year"])
        game_len = NBA_GAME_MINUTES if r["competition"] == "N" else EURO_GAME_MINUTES
        seasons.append(SeasonInput(
            season_id=r["season_id"],
            competition=r["competition"],
            pir_per36=pir_total * 36 / minutes,
            minutes=minutes,
            minutes_share=min(1.0, (minutes / games) / game_len),
        ))

    # Career NBA minutes (full history) feed the adapter premium even when
    # those seasons fall outside the three-year production window. Pedigree
    # overrides cover the gap when nba_enrich cannot reach stats.nba.com.
    nba_career_minutes = conn.execute(
        """SELECT COALESCE(SUM(minutes), 0) FROM player_season_stats
           WHERE player_id = ? AND source = 'nba' AND minutes > 0""",
        (player["player_id"],),
    ).fetchone()[0] or 0.0
    nba_career_minutes = max(
        float(nba_career_minutes),
        float(load_nba_pedigree_minutes().get(player["player_id"], 0.0)),
    )

    age = None
    if player["birth_date"]:
        born = dt.date.fromisoformat(player["birth_date"])
        today = dt.date.today()
        age = today.year - born.year - ((today.month, today.day) < (born.month, born.day))

    return PlayerInputs(
        player_id=player["player_id"],
        age=age,
        position=player["position"],
        seasons=seasons,
        position_mean_pir36=position_means.get(player["position"], 10.0),
        nba_career_minutes=float(nba_career_minutes),
    )


def compute_position_means(conn, anchor_year: int) -> dict:
    means = {}
    for row in conn.execute(
        """SELECT p.position, SUM(pss.pir) * 36.0 / SUM(pss.minutes) AS mean_pir36
           FROM player_season_stats pss
           JOIN players p ON p.player_id = pss.player_id
           JOIN seasons s ON s.season_id = pss.season_id
           WHERE pss.source = 'euroleague' AND pss.minutes >= 300
             AND s.start_year = ? AND p.position IS NOT NULL
           GROUP BY p.position""",
        (anchor_year,),
    ):
        means[row["position"]] = row["mean_pir36"]
    return means


def main() -> None:
    today = dt.date.today().isoformat()
    scratch = db.scratch_copy()
    conn = db.connect(scratch)
    db.migrate(conn)

    cal = load_calibration()
    anchor_year = latest_stat_year(conn)
    if anchor_year is None:
        print("no stats in DB yet; nothing to value")
        return
    position_means = compute_position_means(conn, anchor_year)

    # Eligible: minutes in the anchor (most recent stats) season, or a
    # valuation within the last 12 months.
    players = conn.execute(
        """SELECT DISTINCT p.* FROM players p
           WHERE EXISTS (
             SELECT 1 FROM player_season_stats pss
             JOIN seasons s ON s.season_id = pss.season_id
             WHERE pss.player_id = p.player_id AND pss.minutes > 0
               AND s.start_year = ? AND pss.source = 'euroleague'
           ) OR EXISTS (
             SELECT 1 FROM valuations v
             WHERE v.player_id = p.player_id
               AND v.valuation_date >= date('now', '-12 months')
           )""",
        (anchor_year,),
    ).fetchall()

    written = 0
    for player in players:
        inputs = build_inputs(conn, player, anchor_year, position_means)
        result = compute_valuation(inputs, cal)
        if result is None:
            continue
        db.upsert(
            conn, "valuations",
            ["player_id", "valuation_date", "model_version"],
            {
                "player_id": player["player_id"],
                "valuation_date": today,
                "value_eur": result.value_eur,
                "value_low": result.value_low,
                "value_high": result.value_high,
                "model_version": str(cal["model_version"]),
                "inputs_json": json.dumps(
                    {"inputs": asdict(inputs), "factors": result.factors},
                    sort_keys=True,
                ),
            },
        )
        written += 1

    conn.commit()
    failures = run_gates(conn, baseline_path=db.DB_PATH)
    if failures:
        for f in failures:
            print(f"QA GATE FAILED [{f.gate}] {f.detail}", file=sys.stderr)
        sys.exit(1)

    conn.close()
    db.promote(scratch)
    print(f"ok: {written} valuations written for {today} (model {cal['model_version']}, anchor {anchor_year})")


if __name__ == "__main__":
    main()
