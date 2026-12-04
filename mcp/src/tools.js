// Every tool of the server, defined once: the stdio package (cli.js) and the Worker (worker/index.js) register this
// list, the Worker without the local-only tools (Unciv reads and writes files and runs a local server). A tool is
// {name, title, description, input(z) → zod shape, local?, write?, open? (reaches the internet), run(ctx, args)}; ctx = {bi(lang), games(lang),
// unciv?}.
import { LEVELS } from "./places.js";

const lang = (z) => z.enum(["es", "en"]).default("es").describe("Language of names and texts (the site's Spanish or English).");
const level = (z) => z.enum(LEVELS).describe("hex (10 km), municipality, province, community (autonomous community), city (one of the 86 urban areas) or spain.");
// Every string and list has a bound: the Worker takes calls from anyone, and nothing here needs more.
const id = (z) => z.string().max(64);
const token = (z) => z.string().min(1).max(4000).describe("The token the previous call returned.");
const place = (z) => z.string().min(1).max(200).describe("A place: a name («Soria», «A Coruña», «Comunidad de Madrid»), optionally with its level («municipio:Soria», «province:Soria»), an INE code (5 digits a municipality, 2 a province), «hex:12345», «lat,lon» or «España».");

export const TOOLS = [
  // --- pillar 2: the map as a data source ----------------------------------------------------------------------
  {
    name: "list_datasets", title: "List datasets",
    description: "Lists every dataset of the spainciv map (the lenses the website paints plus the Padrón by municipality) with its unit, source, publisher, licence, date, the level it is given at when known, and how it adds up over several hexes. Also lists the series by year. Start here.",
    input: (z) => ({ group: z.string().max(64).optional().describe("Only this group id (people, prosperity, hacienda, knowledge, life, ...)."),
      search: z.string().max(200).optional().describe("Only datasets whose id, name, unit, description or source mention this text."), lang: lang(z) }),
    run: (ctx, a) => ctx.bi(a.lang).listDatasets(a),
  },
  {
    name: "describe_dataset", title: "Describe a dataset",
    description: "One dataset in full: the description and note the website shows (its caveats), categories, Spain's published figure and how it was worked out, the level the source gives it at (hex, province or community: finer levels only repeat it), and the spread of its hex values.",
    input: (z) => ({ dataset: id(z).describe("Dataset id from list_datasets."), lang: lang(z) }),
    run: (ctx, a) => ctx.bi(a.lang).describeDataset(a.dataset),
  },
  {
    name: "find_place", title: "Find a place",
    description: "Resolves a place name, code or coordinates to the map's places, with its level, province, community, number of hexes and residents. A bare name that is several places («Cuenca») returns the biggest and the others as alternatives.",
    input: (z) => ({ query: place(z), level: level(z).optional(), lang: lang(z) }),
    run: (ctx, a) => ctx.bi(a.lang).findPlace(a.query, a.level),
  },
  {
    name: "get_values", title: "Values at places",
    description: "The figures of one or more datasets at one or more places, each with Spain's figure, the ratio to Spain, the place's percentile among the places of its level, how the figure was put together (a hex's own value, the hex of a municipality's main town, a sum, a mean weighted by residents...) and its coverage. Use it to compare a place with the country or places with each other.",
    input: (z) => ({ places: z.array(place(z)).min(1).max(20), datasets: z.array(id(z)).min(1).max(20),
      level: level(z).optional().describe("Force every place to this level."), lang: lang(z) }),
    run: (ctx, a) => ctx.bi(a.lang).getValues(a),
  },
  {
    name: "query_places", title: "Filter and rank places",
    description: "Every place of a level (inside another place if given) with the figures of the datasets asked, kept by conditions and ranked: «provinces where income > 16000 and age < 44 by income», «the 10 hexes of Andalucía with most castles», «communities by bachelors». Refuses a level finer than the dataset's own (a provincial figure is not ranked by hex).",
    input: (z) => ({
      level: level(z), datasets: z.array(id(z)).min(1).max(10).describe("Datasets to show in each row."),
      where: z.array(z.object({ dataset: id(z), op: z.enum([">", ">=", "<", "<=", "=", "between", "in", "not_in"]),
        value: z.union([z.number(), z.string().max(200), z.array(z.union([z.number(), z.string().max(200)])).max(50)]).describe("A number in the dataset's unit; [min, max] for between; category names for in / not_in.") })).max(10).default([]),
      order_by: id(z).optional().describe("Dataset to rank by."), order: z.enum(["desc", "asc"]).default("desc"),
      within: place(z).optional().describe("Only places inside this one."), limit: z.number().int().min(1).max(200).default(20), lang: lang(z),
    }),
    run: (ctx, a) => ctx.bi(a.lang).queryPlaces(a),
  },
  {
    name: "cross_datasets", title: "Cross datasets",
    description: "Joins two to six datasets at one level and says how they move together: each one's quantiles, Pearson and Spearman correlations, a fitted line with its outliers for the first pair, how the places fall around the medians, and the places most extreme in the directions given («high»/«low» per dataset), e.g. high hospital distance and high age. Correlations are between places, not people; the answer says so.",
    input: (z) => ({ datasets: z.array(id(z)).min(2).max(6), level: z.enum(["hex", "municipality", "city", "province", "community"]).default("province"),
      within: place(z).optional(), directions: z.array(z.enum(["high", "low"])).max(6).optional().describe("One per dataset, for the extremes; all «high» by default."),
      weight: z.enum(["places", "residents"]).default("places"), limit: z.number().int().min(1).max(50).default(10), lang: lang(z) }),
    run: (ctx, a) => ctx.bi(a.lang).crossDatasets(a),
  },
  {
    name: "timeseries", title: "Series by year",
    description: "A series by year at a place: residents (Padrón 2016-2025, by hex up), gdp_per_capita (INE, by province up), strike_days (Ministry of Labour, by province up) or population_projection (INE 2026-2041, by province up). Says how a community's figure was put together and refuses levels the source does not publish.",
    input: (z) => ({ series: z.enum(["residents", "gdp_per_capita", "strike_days", "population_projection"]), place: place(z), level: level(z).optional(), lang: lang(z) }),
    run: (ctx, a) => ctx.bi(a.lang).timeseries(a),
  },

  // --- pillar 1: the website's games -------------------------------------------------------------------------------
  {
    name: "hex_game_start", title: "Start «Adivina el hexágono»",
    description: "Starts the daily hex-guessing game of the website: today's puzzle (or another day's number), or a free game from an integer seed for tournaments (every agent with the same seed gets the same hex). Returns the first clue and a token to pass to hex_game_guess and hex_game_clue. Open book: the data tools may be used to read the clues, as a person uses the map's lenses; a closed-book tournament leaves them out.",
    input: (z) => ({ day: z.number().int().optional().describe("Puzzle number (1 = 27 Nov 2026); default today's (the machine's calendar day; Spain's on the remote server). A day not yet begun anywhere is refused."),
      seed: z.number().int().optional().describe("Instead of a day: a seeded free game."), mode: z.enum(["normal", "one"]).default("normal").describe("one: a single clue, no more."), lang: lang(z) }),
    run: (ctx, a) => ctx.games(a.lang).hexStart(a),
  },
  {
    name: "hex_game_guess", title: "Guess the hex",
    description: "One guess: a hex id, «lat,lon» or a municipality (its main town's hex). Returns the distance and compass direction to the answer, the share square, the clues now shown, and at the end the answer, the points and the share text.",
    input: (z) => ({ token: token(z), guess: z.string().min(1).max(200), lang: lang(z) }),
    run: (ctx, a) => ctx.games(a.lang).hexGuess(a),
  },
  {
    name: "hex_game_clue", title: "Buy a clue",
    description: "Shows the next clue of a hex game (10 points each after the first).",
    input: (z) => ({ token: token(z), lang: lang(z) }),
    run: (ctx, a) => ctx.games(a.lang).hexClue(a),
  },
  {
    name: "tres_ciudades_start", title: "Start «Tres ciudades»",
    description: "Starts the website's city-building game: found three cities on the real map and grow them for ten turns (Padrón 2016-2025), scoring real jobs and residents. Daily mode plays the day's autonomous community (the same for everyone: a tournament), free mode all of Spain. Returns the state, the advisors' suggested sites and a token.",
    input: (z) => ({ mode: z.enum(["daily", "free"]).default("daily"), day: z.number().int().optional(), lang: lang(z) }),
    run: (ctx, a) => ctx.games(a.lang).partidaStart(a),
  },
  {
    name: "tres_ciudades_play", title: "Play «Tres ciudades»",
    description: "Applies moves in order and returns the new state and token: {found: hex}, {pick: {city, hex}} (a border hex for city 0-2 this turn), {explore: hex}, {govern: land|economy|knowledge|culture|people} (an advisor plays the rest), {end_turn: true}. Stops at the first move the rules refuse and says why. When the game is over: the score, the share of the best game the search found, and a link that opens it on the website.",
    input: (z) => ({ token: token(z), moves: z.array(z.object({
      found: z.union([z.string().max(200), z.number()]).optional(), pick: z.object({ city: z.number().int().min(0).max(2), hex: z.union([z.string().max(200), z.number()]) }).optional(),
      explore: z.union([z.string().max(200), z.number()]).optional(), govern: z.enum(["land", "economy", "knowledge", "culture", "people"]).optional(),
      end_turn: z.boolean().optional() })).min(1).max(40), lang: lang(z) }),
    run: (ctx, a) => ctx.games(a.lang).partidaPlay(a),
  },
  {
    name: "tres_ciudades_state", title: "«Tres ciudades» state",
    description: "The state of a «Tres ciudades» game from its token or from a game code shared on the website (#partida=...).",
    input: (z) => ({ token: token(z), lang: lang(z) }),
    run: (ctx, a) => ctx.games(a.lang).partidaState(a),
  },
  {
    name: "game_link", title: "Website link for a game",
    description: "The website link for a game token (a finished «Tres ciudades» opens as it was played; the hex game only plays today's), or every game's link without a token.",
    input: (z) => ({ token: token(z).optional(), lang: lang(z) }),
    run: (ctx, a) => ctx.games(a.lang).gameLink(a),
  },

  // --- pillar 3: Unciv with the spainciv mod (local only: Java, files and a local server) ----------------------------
  {
    name: "unciv_setup", title: "Set up Unciv", local: true, write: true, open: true,
    description: "Puts Unciv's engine in place for the agent: downloads the pinned Unciv.jar (SHA-256 checked; or uses $UNCIV_JAR), extracts its rulesets, installs the Spainciv-Unciv mod (from GitHub, or from a local zip), compiles the bridge with javac, and returns the agent's Unciv user id. Needs a JDK 17+. Idempotent.",
    input: (z) => ({ mod_zip: z.string().max(1024).optional().describe("Path to a local Spainciv-Unciv.zip instead of GitHub."), refresh_mod: z.boolean().default(false) }),
    run: (ctx, a) => ctx.unciv.setup(a),
  },
  {
    name: "unciv_server", title: "Local Unciv server", local: true, write: true,
    description: "Starts, checks or stops a local Unciv multiplayer server (Unciv's own protocol, ports 9255-9264) over the folder where the agent's games live, so a person can play the same game from Unciv on a computer or phone (Options › Multiplayer › Server).",
    input: (z) => ({ action: z.enum(["start", "status", "stop"]).default("start"), port: z.number().int().min(9255).max(9264).default(9255),
      host: z.enum(["127.0.0.1", "0.0.0.0"]).default("127.0.0.1").describe("0.0.0.0 lets other devices on the network in, as Unciv's own server does: without passwords, so anyone on that network can read and replace the games. Use it on a network you trust.") }),
    run: (ctx, a) => ctx.unciv.server(a),
  },
  {
    name: "unciv_new_game", title: "New Unciv game", local: true, write: true,
    description: "Creates a game on the spainciv map (the España map of the mod, Civ V - Gods & Kings rules plus the mod) with Unciv's own game starter. The agent plays `civ` (an autonomous community: Andalucía, Aragón, Asturias, Illes Balears, Canarias, Cantabria, Castilla y León, Castilla-La Mancha, Cataluña (Catalunya), Comunitat Valenciana, Extremadura, Galicia, Madrid, Murcia, Navarra, Euskadi (País Vasco), La Rioja); people join with their Unciv user id; `ai` lists the AI's civilizations.",
    input: (z) => ({ civ: id(z), ai: z.array(id(z)).max(20).default([]), humans: z.array(z.object({ civ: id(z), user_id: id(z) })).max(20).default([]),
      difficulty: z.enum(["Settler", "Chieftain", "Warlord", "Prince", "King", "Emperor", "Immortal", "Deity"]).default("Prince"),
      city_states: z.number().int().min(0).max(2).default(2).describe("Ceuta and Melilla."),
      server_url: z.string().url().max(200).regex(/^https?:\/\//).optional().describe("The server Unciv clients use for this game; default the running unciv_server's.") }),
    run: (ctx, a) => ctx.unciv.newGame(a),
  },
  {
    name: "unciv_games", title: "Unciv games", local: true,
    description: "The games in the local server folder: turn, whose turn, players, and whether the agent is to play.",
    input: () => ({}),
    run: (ctx) => ctx.unciv.games(),
  },
  {
    name: "unciv_state", title: "Unciv game state", local: true,
    description: "A game as the agent's civilization sees it: its gold, technologies, cities (population, queue, buildings, worked tiles) and units, the other civilizations only where it has explored; and, on its turn, what Unciv says it can do now: techs it can research, what each city can build, each city's yields and its worked tiles' yields, each unit's position, movement and available actions.",
    input: (z) => ({ game_id: z.string().uuid() }),
    run: (ctx, a) => ctx.unciv.state(a),
  },
  {
    name: "unciv_play_turn", title: "Play an Unciv turn", local: true, write: true,
    description: "The agent's turn: applies orders in order and ends the turn with Unciv's own engine (the AI civilizations then play until the next person). Orders: {order:\"research\", tech}, {order:\"build\", city, item}, {order:\"move\", unit, to:[x,y]} (Unciv paths it there over the turns), {order:\"action\", unit, type} with a type from unciv_state's unit actions (FoundCity, Fortify, Automate, Explore, Sleep, Skip...). Any refused order stops the turn before it ends.",
    input: (z) => ({ game_id: z.string().uuid(), orders: z.array(z.object({ order: z.enum(["research", "build", "move", "action"]), tech: id(z).optional(),
      city: id(z).optional(), item: id(z).optional(), unit: z.number().int().optional(), to: z.array(z.number().int()).length(2).optional(),
      type: id(z).optional() })).max(100).default([]) }),
    run: (ctx, a) => ctx.unciv.play(a),
  },
];

/** The tools a context serves: all of them locally, the read-only portable ones in the Worker. */
export const toolsFor = ({ local }) => TOOLS.filter((t) => local || !t.local);
