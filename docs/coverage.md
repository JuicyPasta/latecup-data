# Latecup feed coverage

Feed of 2026-11-30T09:29:59Z (`v1/nyc.json`). Written by `python -m latecup_data.report`; the weekly
Action run refreshes it.

**929 places** close at 20:00 or later on at least one day. **578 have hours we confirmed** (62%); the rest carry the OpenStreetMap tag unconfirmed.

| Borough | Places |
|---|---|
| Manhattan | 394 |
| Brooklyn | 217 |
| Queens | 246 |
| Bronx | 31 |
| Staten Island | 41 |

| Latest closing of the week | Places | Independent | Chain | Confirmed |
|---|---|---|---|---|
| 20:00–20:59 | 187 | 80 | 107 | 100 |
| 21:00–21:59 | 303 | 76 | 227 | 202 |
| 22:00–22:59 | 204 | 84 | 120 | 117 |
| 23:00–23:59 | 86 | 43 | 43 | 56 |
| midnight or later | 90 | 49 | 41 | 55 |
| open 24 hours | 59 | 5 | 54 | 48 |

| Hours from (`src`) | Places |
|---|---|
| `shop`: the shop's own site, ordering page or official social account | 135 |
| `brand`: the chain's own store locator | 443 |
| `osm`: OpenStreetMap, unconfirmed | 351 (of these, 68 have an OSM check date of 2024 or later) |

| Kind | Places |
|---|---|
| Independent | 337 |
| Chain (a brand with 5+ New York locations) | 592 |
| Category `coffee` | 754 |
| Category `tea` | 107 |
| Category `dessert` | 68 |

Largest chains in the feed: dunkin 283, starbucks 185, kung-fu-tea 20, paris-baguette 14, gong-cha 10, moge-tee 10, moka-and-co 10, vivi 7, joe-and-the-juice 6, tim-hortons 6, heytea 6, prince-tea-house 6.

## From OpenStreetMap to the feed

| Step | Count |
|---|---|
| Elements pulled | 3284 |
| Classified as a café, tea or dessert place | 2839 |
| Hours known, closes before 20:00 (not in the feed) | 856 |
| Hours unknown or not certain (to-confirm list) | 1041 |
| Added by hand | 26 |
| In the feed | 929 |

To-confirm list by reason: no opening_hours in OSM 999; late, but no street address 20; opening_hours not certain 16; opening_hours not believable 5; hours table is empty 1.
