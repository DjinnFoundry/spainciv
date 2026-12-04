// spainciv's bridge to Unciv's own engine (https://github.com/yairm210/Unciv, MPL 2.0), run headless on the classpath of a
// released Unciv.jar, the way Unciv's DesktopLauncher --creategame and ConsoleLauncher run it: a console-mode UncivGame,
// rulesets read from ./jsons and ./mods of the working directory. The MCP server (engine.js, beside this file) compiles it once with
// javac and calls it per command; every game rule stays Unciv's. Built against Unciv 5.0.4: it calls Unciv's internal
// classes, which can change between releases, so the version is pinned (engine.js).
//
//   create <config.json> <dir>         a new game from {gameParameters, mapParameters, map}: a map file of a mod
//                                      (map: "mods/Spainciv Unciv/maps/España") or a generated one; writes the game
//                                      and its preview into <dir> as Unciv's multiplayer server stores them
//   inspect <dir> <gameId> <civID>     what that civ can do now: techs, constructions, unit actions, city yields
//   play <dir> <gameId> <civID> <orders.json>
//                                      applies the civ's orders, ends its turn with GameInfo.nextTurn (the AI civs
//                                      play until the next human), and writes game and preview back
//
// Every command prints one line of JSON on stdout: {"ok": true, ...} or {"ok": false, "error": "..."}.

import com.badlogic.gdx.files.FileHandle;
import com.badlogic.gdx.utils.JsonReader;
import com.badlogic.gdx.utils.JsonValue;
import com.badlogic.gdx.utils.Json;
import com.unciv.UncivGame;
import com.unciv.json.UncivJsonKt;
import com.unciv.logic.GameInfo;
import com.unciv.logic.GameStarter;
import com.unciv.logic.city.City;
import com.unciv.logic.city.CityConstructions;
import com.unciv.logic.civilization.Civilization;
import com.unciv.logic.files.MapSaver;
import com.unciv.logic.files.UncivFiles;
import com.unciv.logic.map.HexCoord;
import com.unciv.logic.map.MapParameters;
import com.unciv.logic.map.mapunit.MapUnit;
import com.unciv.logic.map.mapunit.actions.UnitActions;
import com.unciv.logic.map.tile.Tile;
import com.unciv.models.UnitAction;
import com.unciv.models.UnitActionType;
import com.unciv.models.metadata.GameParameters;
import com.unciv.models.metadata.GameSettings;
import com.unciv.models.metadata.GameSetupInfo;
import com.unciv.models.ruleset.Building;
import com.unciv.models.ruleset.Ruleset;
import com.unciv.models.ruleset.RulesetCache;
import com.unciv.models.ruleset.unit.BaseUnit;
import com.unciv.models.stats.Stat;
import com.unciv.models.stats.Stats;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.ArrayList;
import java.util.Iterator;
import java.util.List;

public class UncivBridge {
    public static void main(String[] args) {
        try {
            UncivGame game = new UncivGame(true);
            UncivGame.Companion.setCurrent(game);
            game.setSettings(new GameSettings());
            RulesetCache.INSTANCE.loadRulesets(true, false);
            String out;
            switch (args[0]) {
                case "create": out = create(args[1], args[2]); break;
                case "inspect": out = inspect(load(args[1], args[2]), args[3]); break;
                case "play": out = play(args[1], args[2], args[3], args[4]); break;
                default: throw new IllegalArgumentException("unknown command " + args[0]);
            }
            System.out.println(out);
            System.exit(0);
        } catch (Throwable e) {
            System.out.println("{\"ok\":false,\"error\":" + q(e.getClass().getSimpleName() + ": " + e.getMessage()) + "}");
            System.exit(1);
        }
    }

    // --- files: the game and its preview, as the multiplayer server keeps them (both gzip + base64) ---------------
    static GameInfo load(String dir, String gameId) throws Exception {
        String text = Files.readString(Path.of(dir, gameId), StandardCharsets.UTF_8);
        return UncivFiles.Companion.gameInfoFromString(text);
    }

    static void save(String dir, GameInfo gi) throws Exception {
        // The game before its preview, as Unciv's own upload does, so a client that sees the new preview finds the game.
        write(Path.of(dir, gi.getGameId()), UncivFiles.Companion.gameInfoToString(gi, true, true));
        write(Path.of(dir, gi.getGameId() + "_Preview"), UncivFiles.Companion.gameInfoToString(gi.asPreview()));
    }

    static void write(Path p, String text) throws Exception {
        Path tmp = p.resolveSibling(p.getFileName() + ".tmp");
        Files.writeString(tmp, text, StandardCharsets.UTF_8);
        Files.move(tmp, p, StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
    }

    // --- create -----------------------------------------------------------------------------------------------------
    static String create(String configPath, String dir) throws Exception {
        Json json = UncivJsonKt.json();
        JsonValue root = new JsonReader().parse(new FileHandle(configPath));
        GameParameters gp = json.readValue(GameParameters.class, root.get("gameParameters"));
        MapParameters mp = root.has("mapParameters") ? json.readValue(MapParameters.class, root.get("mapParameters")) : new MapParameters();
        GameSetupInfo setup = new GameSetupInfo(gp, mp);
        String map = root.getString("map", "");
        if (!map.isEmpty()) {
            FileHandle file = new FileHandle(map);
            if (!file.exists()) throw new IllegalArgumentException("no map file " + map);
            // A pre-made map: its own parameters, named so GameStarter loads it instead of generating one.
            MapParameters own = MapSaver.INSTANCE.loadMapParameters(file);
            own.setName(file.name());
            setup = new GameSetupInfo(gp, own);
            setup.setMapFile(file);
        }
        GameInfo gi = GameStarter.Companion.startNewGame(setup);
        gi.getGameParameters().setVictoryTypes(new ArrayList<>(gi.getRuleset().getVictories().keySet()));
        save(dir, gi);
        return "{\"ok\":true,\"gameId\":" + q(gi.getGameId()) + ",\"turn\":" + gi.getTurns() + ",\"currentPlayer\":" + q(gi.getCurrentPlayer())
            + ",\"mods\":" + arr(new ArrayList<>(gi.getGameParameters().getMods())) + ",\"baseRuleset\":" + q(gi.getGameParameters().getBaseRuleset()) + "}";
    }

    // --- inspect ----------------------------------------------------------------------------------------------------
    static String inspect(GameInfo gi, String civID) {
        Civilization civ = gi.getCivilization(civID);
        Ruleset rs = gi.getRuleset();
        StringBuilder s = new StringBuilder("{\"ok\":true,\"civ\":").append(q(civID)).append(",\"turn\":").append(gi.getTurns())
            .append(",\"currentPlayer\":").append(q(gi.getCurrentPlayer()));
        List<String> techs = new ArrayList<>();
        for (String t : rs.getTechnologies().keySet())
            if (!civ.getTech().isResearched(t) && civ.getTech().canBeResearched(t)) techs.add(t);
        s.append(",\"researchable\":").append(arr(techs)).append(",\"researching\":").append(q(civ.getTech().currentTechnologyName()));
        s.append(",\"cities\":[");
        boolean first = true;
        for (City c : civ.getCities()) {
            if (!first) s.append(',');
            first = false;
            CityConstructions cc = c.getCityConstructions();
            List<String> can = new ArrayList<>();
            for (BaseUnit u : rs.getUnits().values()) if (cc.canAddToQueue(u, cc.getConstructionQueue()) && u.isBuildable(cc)) can.add(u.getName());
            for (Building b : rs.getBuildings().values()) if (cc.canAddToQueue(b, cc.getConstructionQueue()) && b.isBuildable(cc)) can.add(b.getName());
            s.append("{\"name\":").append(q(c.getName())).append(",\"at\":").append(xy(c.getLocation()))
                .append(",\"population\":").append(c.getPopulation().getPopulation())
                .append(",\"yields\":").append(stats(c.getCityStats().getCurrentCityStats()))
                .append(",\"producing\":").append(q(cc.currentConstructionName()))
                .append(",\"queue\":").append(arr(new ArrayList<>(cc.getConstructionQueue())))
                .append(",\"can_build\":").append(arr(can))
                .append(",\"worked_tiles\":[");
            boolean f2 = true;
            for (HexCoord h : workedTiles(c)) {
                Tile t = gi.getTileMap().get(h);
                if (!f2) s.append(',');
                f2 = false;
                s.append("{\"at\":").append(xy(t.getPosition())).append(",\"yields\":").append(stats(t.getStats().getTileStats(c, civ))).append('}');
            }
            s.append("]}");
        }
        s.append("],\"units\":[");
        first = true;
        for (Iterator<MapUnit> it = civ.getUnits().getCivUnits().iterator(); it.hasNext();) {
            MapUnit u = it.next();
            if (!first) s.append(',');
            first = false;
            List<String> acts = new ArrayList<>();
            for (Iterator<UnitAction> a = UnitActions.INSTANCE.getUnitActions(u, u.getTile()).iterator(); a.hasNext();) {
                UnitAction ua = a.next();
                if (ua.getAction() != null && !acts.contains(ua.getType().name())) acts.add(ua.getType().name());
            }
            s.append("{\"id\":").append(u.getId()).append(",\"name\":").append(q(u.getName())).append(",\"at\":").append(xy(u.getCurrentTile().getPosition()))
                .append(",\"movement\":").append(u.getCurrentMovement()).append(",\"health\":").append(u.getHealth())
                .append(",\"actions\":").append(arr(acts)).append('}');
        }
        return s.append("]}").toString();
    }

    // --- play: the civ's orders, then the end of its turn -------------------------------------------------------------
    static String play(String dir, String gameId, String civID, String ordersPath) throws Exception {
        GameInfo gi = load(dir, gameId);
        if (!civID.equals(gi.getCurrentPlayer())) throw new IllegalStateException("it is " + gi.getCurrentPlayer() + "'s turn, not " + civID + "'s");
        Civilization civ = gi.getCivilization(civID);
        JsonValue orders = new JsonReader().parse(new FileHandle(ordersPath));
        List<String> done = new ArrayList<>();
        for (JsonValue o = orders.child; o != null; o = o.next) {
            String kind = o.getString("order");
            switch (kind) {
                case "research": {
                    String tech = o.getString("tech");
                    if (!civ.getTech().canBeResearched(tech)) throw new IllegalArgumentException("cannot research " + tech + " now");
                    civ.getTech().getTechsToResearch().clear();
                    civ.getTech().getTechsToResearch().add(tech);
                    break;
                }
                case "build": {
                    City c = city(civ, o.getString("city"));
                    String item = o.getString("item");
                    CityConstructions cc = c.getCityConstructions();
                    Ruleset rs = gi.getRuleset();
                    com.unciv.models.ruleset.IConstruction what = rs.getUnits().containsKey(item) ? rs.getUnits().get(item) : rs.getBuildings().get(item);
                    if (what == null || !cc.canAddToQueue(what, cc.getConstructionQueue())) throw new IllegalArgumentException(c.getName() + " cannot build " + item);
                    cc.setCurrentConstruction(item);
                    cc.setCurrentConstructionIsUserSet(true);
                    break;
                }
                case "move": {
                    MapUnit u = unit(civ, o.getInt("unit"));
                    Tile to = gi.getTileMap().get(o.get("to").getInt(0), o.get("to").getInt(1));
                    u.getMovement().headTowards(to);
                    break;
                }
                case "action": {
                    MapUnit u = unit(civ, o.getInt("unit"));
                    UnitActionType type = UnitActionType.valueOf(o.getString("type"));
                    if (!UnitActions.INSTANCE.invokeUnitAction(u, type, null)) throw new IllegalArgumentException("unit " + u.getId() + " cannot " + type.name() + " now");
                    break;
                }
                default: throw new IllegalArgumentException("unknown order " + kind);
            }
            done.add(kind);
        }
        gi.nextTurn(null, true);
        save(dir, gi);
        return "{\"ok\":true,\"applied\":" + arr(done) + ",\"turn\":" + gi.getTurns() + ",\"currentPlayer\":" + q(gi.getCurrentPlayer()) + "}";
    }

    // City has both a `workedTiles` property and a getWorkedTiles() function, which Java cannot tell apart: the field.
    @SuppressWarnings("unchecked")
    static java.util.Set<HexCoord> workedTiles(City c) {
        try {
            java.lang.reflect.Field f = City.class.getDeclaredField("workedTiles");
            f.setAccessible(true);
            return (java.util.Set<HexCoord>) f.get(c);
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException("this Unciv has no City.workedTiles", e);
        }
    }

    static City city(Civilization civ, String name) {
        for (City c : civ.getCities()) if (c.getName().equals(name)) return c;
        throw new IllegalArgumentException("no city " + name + " of " + civ.getCivID());
    }

    static MapUnit unit(Civilization civ, int id) {
        for (Iterator<MapUnit> it = civ.getUnits().getCivUnits().iterator(); it.hasNext();) {
            MapUnit u = it.next();
            if (u.getId() == id) return u;
        }
        throw new IllegalArgumentException("no unit " + id + " of " + civ.getCivID());
    }

    // --- JSON out -------------------------------------------------------------------------------------------------------
    static String q(String s) {
        if (s == null) return "null";
        StringBuilder b = new StringBuilder("\"");
        for (char c : s.toCharArray()) {
            if (c == '"' || c == '\\') b.append('\\').append(c);
            else if (c < 0x20) b.append(String.format("\\u%04x", (int) c));
            else b.append(c);
        }
        return b.append('"').toString();
    }

    static String arr(List<String> xs) {
        StringBuilder b = new StringBuilder("[");
        for (int i = 0; i < xs.size(); i++) b.append(i > 0 ? "," : "").append(q(xs.get(i)));
        return b.append(']').toString();
    }

    static String xy(HexCoord h) { return "[" + h.getX() + "," + h.getY() + "]"; }

    static String stats(Stats st) {
        StringBuilder b = new StringBuilder("{");
        boolean first = true;
        for (Stat k : Stat.values()) {
            float v = st.get(k);
            if (v == 0f) continue;
            b.append(first ? "" : ",").append(q(k.name().toLowerCase())).append(':').append(v);
            first = false;
        }
        return b.append('}').toString();
    }
}
