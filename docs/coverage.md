# Latecup feed coverage

Feed of 2026-11-30T10:20:04Z (`v1/nyc.json`). Written by `python -m latecup_data.report`; the weekly
Action run refreshes it.

**934 places** close at 20:00 or later on at least one day. **600 have hours we confirmed** (64%); the rest carry the OpenStreetMap tag unconfirmed.

| Borough | Places |
|---|---|
| Manhattan | 398 |
| Brooklyn | 217 |
| Queens | 246 |
| Bronx | 32 |
| Staten Island | 41 |

| Latest closing of the week | Places | Independent | Chain | Confirmed |
|---|---|---|---|---|
| 20:00–20:59 | 187 | 77 | 110 | 106 |
| 21:00–21:59 | 311 | 75 | 236 | 214 |
| 22:00–22:59 | 200 | 83 | 117 | 118 |
| 23:00–23:59 | 86 | 43 | 43 | 56 |
| midnight or later | 91 | 49 | 42 | 57 |
| open 24 hours | 59 | 5 | 54 | 49 |

| Hours from (`src`) | Places |
|---|---|
| `shop`: the shop's own site, ordering page or official social account | 138 |
| `brand`: the chain's own store locator | 462 |
| `osm`: OpenStreetMap, unconfirmed | 334 (of these, 61 have an OSM check date of 2024 or later) |

| Kind | Places |
|---|---|
| Independent | 332 |
| Chain (a brand with 5+ New York locations) | 602 |
| Category `coffee` | 759 |
| Category `tea` | 107 |
| Category `dessert` | 68 |

Largest chains in the feed: dunkin 284, starbucks 187, kung-fu-tea 20, paris-baguette 14, gong-cha 10, moge-tee 10, moka-and-co 10, daily-provisions 8, vivi 7, joe-and-the-juice 6, tim-hortons 6, heytea 6.

## From OpenStreetMap to the feed

| Step | Count |
|---|---|
| Elements pulled | 3284 |
| Classified as a café, tea or dessert place | 2839 |
| Hours known, closes before 20:00 (not in the feed) | 858 |
| Hours unknown or not certain (to-confirm list) | 1040 |
| Added by hand | 30 |
| In the feed | 934 |

To-confirm list by reason: no opening_hours in OSM 998; late, but no street address 20; opening_hours not certain 16; opening_hours not believable 5; hours table is empty 1.
