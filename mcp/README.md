# spainciv-mcp

npm: [`@djinnfoundry/spainciv-mcp`](https://www.npmjs.com/package/@djinnfoundry%2Fspainciv-mcp)

An [MCP](https://modelcontextprotocol.io) server for [spainciv](https://spainciv.djinnfoundry.com), Spain drawn as a
strategy-game map from public data. It lets an AI agent:

- query the map's data and cross it: every lens of the website plus the Padrón by municipality, at hex, municipality,
  province, autonomous community, urban area or Spain level, with each figure's source, date, licence and caveats;
- play the website's games, «Adivina el hexágono» and «Tres ciudades», with seeds for tournaments;
- play [Unciv](https://github.com/yairm210/Unciv) on the spainciv map with the Spainciv-Unciv mod, turn by turn, with
  Unciv's own engine, in a game a person can join from Unciv.

The data are the website's own published files, downloaded and cached on your machine; the sums use the website's own
code (`web/js` of the repository, bundled in). Nothing runs on a server of ours.

## Connect

Node 22 or newer.

Claude Code:

```bash
claude mcp add spainciv -- npx -y @djinnfoundry/spainciv-mcp
```

Claude Desktop (`claude_desktop_config.json`), or any client that starts a stdio server:

```json
{ "mcpServers": { "spainciv": { "command": "npx", "args": ["-y", "@djinnfoundry/spainciv-mcp"] } } }
```

From a checkout of the repository, without npm: `cd mcp && npm ci`, then
`claude mcp add spainciv -- node /path/to/spainciv/mcp/src/cli.js`.

Clients that only take a URL (claude.ai connectors, ChatGPT) use the Cloudflare Worker in `worker/`, which serves the
same tools except Unciv's at `https://<worker>/mcp` (Streamable HTTP, `POST` only, no session; 60 calls a minute per
address). It is not deployed yet.

### Environment

| Variable | Default | What |
|---|---|---|
| `SPAINCIV_SITE` | `https://spainciv.djinnfoundry.com` | Where the data come from and the links point |
| `SPAINCIV_DATA` | | A local folder of data files instead (`sites/es/data` in the repository) |
| `SPAINCIV_CACHE` | `~/.cache/spainciv-mcp` | The download cache (revalidated with the ETag once per run; used as is offline) |
| `SPAINCIV_UNCIV_HOME` | `~/.local/share/spainciv-mcp/unciv` | Unciv's engine, the agent's games and its Unciv user id |
| `UNCIV_JAR` | | A Unciv.jar to use instead of downloading 5.0.4 |
| `SPAINCIV_UNCIV_MOD` | | A local Spainciv-Unciv.zip instead of the GitHub repository |

## Tools

Every tool takes `lang` (`es`, the default, or `en`) for names and texts.

### Data

| Tool | What it does |
|---|---|
| `list_datasets` | The datasets with unit, source, licence, date, how each adds up, and the series by year; `search` matches words |
| `describe_dataset` | One dataset in full: the website's description and note, categories, Spain's published figure, the level its source gives it at, the spread of its hex values |
| `find_place` | Resolves a name («Cuenca», «municipio:Cuenca»), an INE code, «hex:12345», «lat,lon» or «España» |
| `get_values` | Datasets at places, each with Spain's figure, the ratio to it, the percentile among places of the same level, how it was made and its coverage |
| `query_places` | Filter and rank the places of a level, optionally inside another place |
| `cross_datasets` | Two to six datasets joined at one level: quantiles, Pearson and Spearman, a line with its outliers, quadrants, and the places most extreme in the directions given |
| `timeseries` | `residents` (2016-2025), `gdp_per_capita`, `strike_days`, `population_projection` (2026-2041) |

How a figure is put together, and what the server refuses:

- The map's unit is a 10 km hex. A municipality's figure is that of the hex holding its main town, which it often
  shares (4311 of the 8132 municipalities own no hex); the answer says so. Only `residents` and `residents_change`
  (the Padrón) go by municipality.
- Over several hexes a lens is summed (counts of things on the map), averaged by land (density, land cover, wildlife),
  averaged weighted by each hex's residents (rates, incomes, ages), or split by category. Spain's figure computed this
  way sits beside the one the website publishes.
- A dataset whose source gives one figure per province or community is detected from the data; ranking or crossing it
  at a finer level is refused, and `get_values` adds a note.
- A series is refused at a level its source does not publish (GDP below the province).

### The website's games

| Tool | What it does |
|---|---|
| `hex_game_start` | «Adivina el hexágono»: today's puzzle, an earlier day's, or a free game from an integer `seed` |
| `hex_game_guess` | A guess (hex id, «lat,lon» or municipality): distance, direction, square; at the end the answer, points and share text |
| `hex_game_clue` | The next clue, 10 points each after the first |
| `tres_ciudades_start` | «Tres ciudades», the day's community (the same for everyone) or all of Spain |
| `tres_ciudades_play` | Moves: `found`, `pick`, `explore`, `govern`, `end_turn`; at the end, the share of the best game found and a link |
| `tres_ciudades_state` | A game from its token or from a code shared on the website |
| `game_link` | The website's link for a game |

Games keep nothing on the server: each answer carries a token for the next call. A token is not signed (it holds no
secret: the answer follows from the day or seed with the website's public code), so points are what the agent
reports. The hex game is open book: the data tools can read its clues, as a person reads the map's lenses; a
closed-book tournament leaves them out. «Today» is the machine's calendar day (Spain's on the Worker); a day is
refused only before it has begun anywhere.

### Unciv (local only)

| Tool | What it does |
|---|---|
| `unciv_setup` | Downloads Unciv.jar 5.0.4 (SHA-256 checked), extracts its rulesets, installs the mod, compiles the bridge |
| `unciv_server` | A local Unciv multiplayer server (ports 9255-9264) over the agent's games |
| `unciv_new_game` | A game on the mod's España map; the agent plays one community, people join with their Unciv user id |
| `unciv_games` | The games, whose turn it is |
| `unciv_state` | The game as the agent's civilization sees it (fog of war), and what Unciv says it can do this turn |
| `unciv_play_turn` | Orders (`research`, `build`, `move`, `action`) and the end of the turn; the AI then plays |

Unciv has no API. The bridge (`src/unciv/UncivBridge.java`) runs Unciv's own engine headless the way Unciv's
`--creategame` does, so every rule is Unciv's. What is fragile:

- It needs a JDK 17+ (`java`, `javac`, `jar`).
- It calls Unciv's internal classes, pinned to 5.0.4; another version may not compile or may behave differently.
- The orders cover research, production, movement and the unit actions Unciv lists (found a city, fortify, automate,
  explore...). Diplomacy, policies, religion, trade and combat targeting are not orders yet: the engine still plays
  them for the AI, and an agent can `Automate` a unit.
- `unciv_state` reads the save itself for the summary; Unciv's save format can gain fields between versions.

To play against the agent: start `unciv_server` with host `0.0.0.0` (on a network you trust: like Unciv's own server
without passwords, anyone on it can read and replace the games), install the mod in Unciv (Mods › Spainciv-Unciv),
set Options › Multiplayer › Server to `http://<this machine>:9255`, copy your user id there, create the game with
`unciv_new_game` and `humans: [{civ, user_id}]`, then Multiplayer › Add game with its id.

## Develop

```bash
cd mcp && npm ci
npm test                                   # node:test, on the repository's sites/es/data
UV_FROZEN=1 uv run python tests/par.py mcp # the same, from the repository's test runner
npm run build                              # dist/cli.js, the npm bundle
npm run worker:check                       # wrangler's dry-run build of the Worker
node scripts/demo.js                       # records demo/transcript.json on the published data
npm run release                            # builds dist/ and publishes; a bare `npm publish` skips the build where npm runs with ignore-scripts
```

`UNCIV_JAR=… npm test` also plays a real Unciv turn.

## Licence

MIT, like spainciv (the bundle includes code of spainciv and of usaciv by Andrej Karpathy). The package has no
dependencies: the MCP SDK and zod are bundled from the exact versions of `package-lock.json`, and
`THIRD_PARTY_LICENSES` carries their licences. Unciv is MPL 2.0 and is downloaded from its own releases, never
bundled. The data keep their sources' licences, which every answer names.
