# PeekLab

Progress reports and training plans for CS2, from your own FACEIT demos: every 10 to 20 games, what got better,
what got worse and what to practise, in movement, position, utility and aim. Work in progress:
[the plan](docs/progress-report-plan.md).

- **Get your demos:** `py -3.14 -I tools\faceit_fetch.py --nickname NAME --open` fetches your recent FACEIT demos,
  one click on Watch demo per match. Setup (FACEIT API key in `.env`): [FACEIT demos](docs/faceit-demos.md).
- **Analyse them:** the [shot report](docs/shot-report.md) over those demos; then `tools\progress_report.py` for the progress report.

These tools connect to FACEIT; cs-demo-ui doesn't.

## The HUD

The in-game panel and the launcher that plays demos and watch lists are
[cs-demo-ui](https://github.com/kauffinger/cs-demo-ui) by Konstantin Auffinger: download, guide and help are there.

## For developers

Building, tools and releases: [docs/development.md](docs/development.md).

## Credits and licence

MIT ([LICENSE](LICENSE)). A fork of [cs-demo-ui](https://github.com/kauffinger/cs-demo-ui) by Konstantin Auffinger.
Built on the CS2 plugin of [CS Demo Manager](https://github.com/akiver/cs-demo-manager) by AkiVer (MIT,
[plugin/LICENSE](plugin/LICENSE)). Font: Saira Semi Condensed, SIL Open Font License. Everything else:
[THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md). Line of sight uses [awpy](https://github.com/pnxenopoulos/awpy)
(MIT). Not made or endorsed by Valve or FACEIT.
