# Latecup feed coverage

Feed of 2026-11-30T23:22:42Z (`v1/nyc.json`). Written by `python -m latecup_data.report`; the weekly
Action run refreshes it.

**1173 places** close at 20:00 or later on at least one day. **869 have hours we confirmed** (74%); the rest carry the OpenStreetMap tag unconfirmed.

| Borough | Places |
|---|---|
| Manhattan | 472 |
| Brooklyn | 257 |
| Queens | 311 |
| Bronx | 79 |
| Staten Island | 54 |

| Latest closing of the week | Places | Independent | Chain | Confirmed |
|---|---|---|---|---|
| 20:00–20:59 | 298 | 77 | 221 | 220 |
| 21:00–21:59 | 453 | 72 | 381 | 367 |
| 22:00–22:59 | 194 | 79 | 115 | 120 |
| 23:00–23:59 | 85 | 40 | 45 | 59 |
| midnight or later | 84 | 48 | 36 | 54 |
| open 24 hours | 59 | 5 | 54 | 49 |

| Hours from (`src`) | Places |
|---|---|
| `shop`: the shop's own site, ordering page or official social account | 135 |
| `brand`: the chain's own store locator | 734 |
| `osm`: OpenStreetMap, unconfirmed | 304 (of these, 54 have an OSM check date of 2024 or later) |

| Kind | Places |
|---|---|
| Independent | 321 |
| Chain (a brand with 5+ New York locations) | 852 |
| Category `coffee` | 951 |
| Category `tea` | 107 |
| Category `dessert` | 115 |

Largest chains in the feed: dunkin 364, starbucks 250, paris-baguette 42, joe-and-the-juice 28, panera 22, kung-fu-tea 20, tous-les-jours 13, gong-cha 10, moge-tee 10, moka-and-co 10, krispy-kreme 9, daily-provisions 8.

## From OpenStreetMap to the feed

| Step | Count |
|---|---|
| Elements pulled | 3284 |
| Classified as a café, tea or dessert place | 2838 |
| Hours known, closes before 20:00 (not in the feed) | 913 |
| Hours unknown or not certain (to-confirm list) | 996 |
| Added by hand | 30 |
| In the feed | 1173 |

To-confirm list by reason: no opening_hours in OSM 947; late, but no street address 29; opening_hours not certain 15; opening_hours not believable 4; hours table is empty 1.
