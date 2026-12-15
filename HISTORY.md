# How Alexa Surface Manager started

The first prototype was called **FUCK ALEXA**. That gives you some idea
of how the troubleshooting was going.

The question behind it was simple. When two lights have similar names and an
Echo controls the wrong one, which part of the setup needs fixing? Home
Assistant knows which area each light belongs to. Alexa keeps its own list
of devices and rooms. Looking at either list in isolation only tells half
the story.

The first prototype put those lists side by side. Today, [Alexa Surface
Manager](README.md) also lets you preview a room change, apply it and read
the Alexa inventory again to check where the device ended up. That last
check can confirm a room assignment. Only a test at the Echo can tell you
how Alexa will interpret your words.

## From prototype to integration

The dates below come from the original private development history.

- **4 July 2026** — The first Home Assistant component compared areas with
  Alexa rooms. The same day saw previews, membership changes, a sidebar
  panel, a queue and rollback for supported changes.
- **5 July** — Inventory comparisons and checks after discovery made it
  possible to see which devices had actually appeared in Alexa. Proposed
  changes to YAML exposure could be reviewed before applying them.
- **12–13 July** — Alexa Surface Manager moved into a standalone repository
  with portability tests and adopted the `alexa_surface_manager` domain.
- **October** — Testing in a working home exposed two practical issues.
  A device can be in the wrong Alexa room even when its Home Assistant area
  is correct. A smart bulb behind a relay can also take time to reconnect
  after power returns. Both cases shaped the checks ASM performs today.

## The public beta

The original development files included installation-specific data. To
keep that information private, the public Git history starts with a
[clean source snapshot](https://github.com/zampix1/alexa-surface-manager/commit/1228dba3d01eaa5f0a4b1ebcd5e72b036e82a2fd)
dated **11 December 2026**.

- **11–12 December** — Tests on a clean Home Assistant installation
  [covered all 60 services](docs/MATRICE_SERVIZI_14A_IT.md), including
  permissions, rejected inputs and optional dependencies.
- **14 December** — Tests with temporary Alexa groups and a virtual switch
  covered queued renames, room moves and cleanup. The
  [validation record](docs/AI_HANDOFF.md) describes the observations and
  the limits of each check.
- **15 December** — [Beta 1](https://github.com/zampix1/alexa-surface-manager/releases/tag/0.1.0-beta.1)
  was the first public release. [Beta 2](https://github.com/zampix1/alexa-surface-manager/releases/tag/0.1.0-beta.2)
  aligned the Marketplace install with the manual ZIP and improved brightness
  and color verification on Matter lights after power returns.

For changes by version, see the [changelog](CHANGELOG.md).
