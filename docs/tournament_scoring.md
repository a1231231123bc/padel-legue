# Tournament Scoring & Ranking

## round_robin
- Points: win = 3, loss = 0.
- Ranking: points desc, set/game diff desc, wins desc.

## doubles_matches
- Points: win = 3, loss = 0.
- Ranking: points desc, set/game diff desc, wins desc.

## single_elimination
- Points table is informational (win = 3, loss = 0) for completed matches.
- Main competitive outcome is bracket progression.

## americano
- Match points are normalized to `format_settings.points_per_match`.
- Split formula: `team_points = round(team_score / total_score * points_per_match)`.
- Ranking: points desc, wins desc, set/game diff desc.

## mexicano
- Match points equal raw scored points/games from submitted score.
- Ranking: points desc, wins desc, set/game diff desc.

## king_of_court
- Match points equal raw scored points/games from submitted score.
- Ranking: points desc, wins desc, set/game diff desc.
