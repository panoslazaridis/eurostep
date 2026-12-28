/** Valued-player rows for the Players directory. Ages and changes come from stored player files. */
import { getPlayer, getPlayerIndex, getTeamsByValue } from "./exports.ts";
import { displayName } from "./format.ts";
import { age, clubsForTeamId, trend90 } from "./view.ts";

type DirectoryPlayer = {
  id: string;
  name: string;
  team: string | null;
  team_id: string | null;
  position: string | null;
  league: "E" | "U" | "";
  age: number | null;
  value_eur: number;
  low: number;
  high: number;
  change_90d_pct: number | null;
  change_90d_date: string | null;
};

export function directoryPlayers(): DirectoryPlayer[] {
  const leagues = new Map(
    getTeamsByValue().map((team) => [
      team.id,
      team.competitions.includes("E") ? "E" : team.competitions.includes("U") ? "U" : "",
    ]),
  );
  return getPlayerIndex()
    .filter((player) => player.valuation)
    .map((player) => {
      const full = getPlayer(player.id);
      const change = trend90(full.valuation_history ?? []);
      return {
        id: player.id,
        name: displayName(player.name),
        team: clubsForTeamId(player.team_id).map((club) => club.name).join(" · ") || player.team,
        team_id: player.team_id,
        position: player.position,
        league: (clubsForTeamId(player.team_id).map((club) => leagues.get(club.id)).find(Boolean) || "") as DirectoryPlayer["league"],
        age: age(full.birth_date),
        value_eur: player.valuation!.value_eur,
        low: player.valuation!.low,
        high: player.valuation!.high,
        change_90d_pct: change?.pct ?? null,
        change_90d_date: change?.comparedTo ?? null,
      };
    })
    .sort((a, b) => b.value_eur - a.value_eur);
}
