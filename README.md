# Energy-Charts Prices for Home Assistant

Community integration with **day-ahead electricity prices** for 41 European
bidding zones. These are the wholesale prices set for each zone the day before
delivery, the ones dynamic tariffs are usually based on. They come from the
public API of [Energy-Charts](https://www.energy-charts.info) (Fraunhofer ISE).
No account or API key is needed.

- Today's and tomorrow's prices, in 15-minute steps where the market has them
- Your own tariff: supplier margin, surcharge, grid fee and VAT
- The cheapest window of the day, ready to use in automations
- An action that finds the cheapest time for an appliance

> This is an unofficial project, not affiliated with Fraunhofer ISE.

## Supported markets

| Region | Bidding zones |
| --- | --- |
| Central Europe | AT, CH, CZ, DE-LU, HU, PL, SI, SK |
| Western Europe | BE, FR, NL |
| Southern Europe | ES, GR, PT, IT (Calabria, Centre-North, Centre-South, North, Sardinia, Sicily, South) |
| South-Eastern Europe | BG, HR, ME, RO, RS |
| Nordics | DK1, DK2, FI, NO1–NO5, SE1–SE4 |
| Baltics | EE, LT, LV |

The integration reads Energy-Charts, not the power exchanges directly. While
Energy-Charts is down, it takes the same prices from
[SMARD.de](https://www.smard.de) (Bundesnetzagentur, CC BY 4.0). This backup
covers AT, BE, CH, CZ, DE-LU, DK1, DK2, FR, HU, IT-North, NL, NO2, PL and SI.
The `attribution` attribute of each sensor names the source in use.

<!-- ha-marketplace:exclude-start -->
## Installation

1. In Home Assistant go to *Settings → Marketplace*, search for
   **Energy-Charts Prices** and select *Install*.
2. Go to *Settings → Devices & services → Add integration*, search for
   **Energy-Charts Prices** and choose your bidding zone.

If the Marketplace does not find it yet, add it from a link first:

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=anzezupi&repository=ha-energy-charts-prices&category=integration)

Or select *Add from link* in the Marketplace and enter
`https://github.com/anzezupi/ha-energy-charts-prices`. This needs a connected
GitHub account.

The Marketplace is part of Home Assistant 2026.11 and later. On older versions
(2025.8 or later) install the integration through HACS and restart Home
Assistant before step 2.
<!-- ha-marketplace:exclude-end -->

## Tariff

```
final price = (market price + margin + surcharge + grid fee) × (1 + VAT)
```

Enter the amounts without VAT, in EUR/kWh. Leave everything at 0 to see the bare
market price. The margin is a percentage of the market price and is always
added, also when the market price is negative.

The grid fee is one amount for all hours. Grid fees that depend on the time of
day, such as the Slovenian time blocks, are not supported yet.

You can change the tariff later with **Configure** on the integration.

## Entities

| Entity | Meaning |
| --- | --- |
| Current price | Final price now. Attributes `today` and `tomorrow` hold all prices. |
| Market price | Price now without your tariff |
| Next price | Final price in the next interval |
| Lowest / Highest price today | With the attribute `start` |
| Average price today / tomorrow | Tomorrow is unknown until prices are published |
| Cheapest window start | Today's cheapest window; once it is over, tomorrow's. Attributes `end` and `average_price`. |
| Cheapest window (on/off) | On during the cheapest window |
| Tomorrow's prices available (on/off) | Usually on from the early afternoon |

For the Energy dashboard choose *Use an entity with current price* and select
**Current price**.

## Action

```yaml
action: energy_charts_prices.get_cheapest_window
data:
  duration: "02:00:00"
  latest_end: "2026-12-22 07:00:00"
response_variable: window
```

The response contains `start`, `end` and `average_price`.

## Chart

With [ApexCharts card](https://github.com/RomRider/apexcharts-card). Replace the
entity with your own **Current price** sensor; its ID can also contain the name of
an area:

```yaml
type: custom:apexcharts-card
graph_span: 2d
span:
  start: day
now:
  show: true
series:
  - entity: sensor.energy_charts_si_current_price
    type: column
    float_precision: 4
    data_generator: |
      return [...entity.attributes.today, ...entity.attributes.tomorrow]
        .map((p) => [new Date(p.start).getTime(), p.price]);
```

## Data and licence

Data: [Energy-Charts.info](https://www.energy-charts.info), Fraunhofer ISE. For
some zones (such as SI, AT and DE-LU) prices are published under CC BY 4.0, source
Bundesnetzagentur | SMARD.de. For others the API allows **private and internal
use only**. The attribute `data_license` of *Current price* shows the terms for
your zone.

The integration makes one small request every one to six hours, and every 15 minutes
only while it waits for tomorrow's prices. In an outage it tries again every few
minutes when it has nothing to show, and asks SMARD.de only when prices are missing.

The code is released under the [MIT licence](LICENSE).
