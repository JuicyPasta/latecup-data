# Latecup feed coverage

Feed of 2026-12-07T09:44:14Z (`v1/nyc.json`). Written by `python -m latecup_data.report`; the weekly
Action run refreshes it.

**1213 places** close at 20:00 or later on at least one day. **908 have hours we confirmed** (75%); the rest carry the OpenStreetMap tag unconfirmed.

| Borough | Places |
|---|---|
| Manhattan | 482 |
| Brooklyn | 260 |
| Queens | 336 |
| Bronx | 79 |
| Staten Island | 56 |

| Latest closing of the week | Places | Independent | Chain | Confirmed |
|---|---|---|---|---|
| 20:00–20:59 | 305 | 76 | 229 | 226 |
| 21:00–21:59 | 452 | 71 | 381 | 366 |
| 22:00–22:59 | 203 | 79 | 124 | 129 |
| 23:00–23:59 | 92 | 40 | 52 | 66 |
| midnight or later | 91 | 50 | 41 | 61 |
| open 24 hours | 70 | 5 | 65 | 60 |

| Hours from (`src`) | Places |
|---|---|
| `shop`: the shop's own site, ordering page or official social account | 136 |
| `brand`: the chain's own store locator | 772 |
| `osm`: OpenStreetMap, unconfirmed | 305 (of these, 54 have an OSM check date of 2024 or later) |

| Kind | Places |
|---|---|
| Independent | 321 |
| Chain (a brand with 5+ New York locations) | 892 |
| Category `coffee` | 984 |
| Category `tea` | 114 |
| Category `dessert` | 115 |

Largest chains in the feed: dunkin 380, starbucks 268, paris-baguette 42, joe-and-the-juice 27, kung-fu-tea 20, panera 20, tous-les-jours 13, gong-cha 10, moge-tee 10, moka-and-co 10, krispy-kreme 9, daily-provisions 8.

## From OpenStreetMap to the feed

| Step | Count |
|---|---|
| Elements pulled | 3295 |
| Classified as a café, tea or dessert place | 2848 |
| Hours known, closes before 20:00 (not in the feed) | 922 |
| Hours unknown or not certain (to-confirm list) | 967 |
| Added by hand | 52 |
| In the feed | 1213 |

To-confirm list by reason: no opening_hours in OSM 939; opening_hours not certain 14; late, but no street address 13; hours table is empty 1.
