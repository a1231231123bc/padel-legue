"""Leagues domain — multi-tenancy foundation.

A ``League`` is a tenant: an organization (padel club, coach, federation)
that runs competitions on the shared platform. Every tenant-scoped entity
(courts, tournaments, bookings, …) carries a ``league_id``.

Identity is global (one ``User`` = one person across all leagues), but
role / level / rating / stats live **per-league** on ``LeagueMembership`` —
a player can be a C-level organizer in one league and a D-level guest in
another.

Introduced 2026-07 during the pivot from a single Telegram Mini App to a
multi-league super-app (PWA + native).
"""
