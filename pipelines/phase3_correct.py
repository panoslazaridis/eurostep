"""One-time Phase 3 correction of stored derived rows.

Does not delete source data files and does not rewrite valuation history.
"""
from __future__ import annotations

import sys

from pipelines.lib import db
from pipelines.lib.claim_parse import parse_claim_headlines
from pipelines.lib.resolve import build_scan_phrases
from pipelines.roster_diff import reconcile_movements


def reparse_claims(conn) -> tuple[int, int]:
    phrases = build_scan_phrases(conn)
    before = conn.execute("SELECT COUNT(*) FROM claims").fetchone()[0]
    rows = [dict(row) for row in conn.execute("SELECT * FROM claims")]
    conn.execute("DELETE FROM claims")
    kept = 0
    for row in rows:
        claims = parse_claim_headlines(row["summary"], phrases)
        match = next((claim for claim in claims if claim.player_id == row["player_id"]), None)
        if match is None and len(claims) == 1:
            match = claims[0]
        if match is None:
            continue
        conn.execute(
            """INSERT INTO claims
               (player_id, claim_type, summary, status, source_outlet, source_url,
                published_at, ingested_at, language, confidence, trending)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                match.player_id,
                match.claim_type,
                row["summary"],
                "reported" if match.claim_type in ("agreement", "signing") else "rumour",
                row["source_outlet"],
                row["source_url"],
                row["published_at"],
                row["ingested_at"],
                row["language"],
                row["confidence"],
                row["trending"],
            ),
        )
        kept += 1
        for claim in claims:
            if claim.player_id == match.player_id:
                continue
            conn.execute(
                """INSERT OR IGNORE INTO claims
                   (player_id, claim_type, summary, status, source_outlet, source_url,
                    published_at, ingested_at, language, confidence, trending)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    claim.player_id,
                    claim.claim_type,
                    row["summary"],
                    "reported" if claim.claim_type in ("agreement", "signing") else "rumour",
                    row["source_outlet"],
                    row["source_url"],
                    row["published_at"],
                    row["ingested_at"],
                    row["language"],
                    row["confidence"],
                    row["trending"],
                ),
            )
            kept += 1
    after = conn.execute("SELECT COUNT(*) FROM claims").fetchone()[0]
    print(f"claims {before} -> {after} (kept writes {kept})", file=sys.stderr)
    return before, after


def main() -> None:
    conn = db.connect()
    db.migrate(conn)
    before = conn.execute("SELECT COUNT(*) FROM movements").fetchone()[0]
    reconcile_movements(conn)
    after = conn.execute("SELECT COUNT(*) FROM movements").fetchone()[0]
    print(f"movements {before} -> {after}", file=sys.stderr)
    reparse_claims(conn)
    conn.commit()
    conn.close()


if __name__ == "__main__":
    main()
