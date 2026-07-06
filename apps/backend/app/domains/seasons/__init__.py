"""Seasons domain — league competition over time.

Sits on top of the existing tournament engine. A ``Season`` belongs to a
league and contains one or more ``Division``s (tiers). Players enrol into a
division via ``SeasonEntry``. Each round of play is a **matchday** — a normal
``Tournament`` linked to the season+division (``Tournament.season_id`` /
``division_id``), so the 8 tournament formats are reused verbatim.

The season-long ``Standing`` table is *derived* from completed matchdays by
``services.standings.recompute_division_standings`` — it is not authoritative
state, it is an aggregate that can always be rebuilt from match results.

Introduced 2026-07 for the multi-league pivot. See [[padel-league-pivot]].
"""
