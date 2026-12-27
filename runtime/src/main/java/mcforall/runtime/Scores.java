package mcforall.runtime;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import mcforall.runtime.behavior.Memory;
import mcforall.runtime.behavior.Words;
import net.fabricmc.loader.api.FabricLoader;
import net.fabricmc.loader.api.ModContainer;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.Identifier;
import net.minecraft.server.MinecraftServer;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.scores.Objective;
import net.minecraft.world.scores.PlayerTeam;
import net.minecraft.world.scores.ReadOnlyScoreInfo;
import net.minecraft.world.scores.ScoreHolder;
import net.minecraft.world.scores.Scoreboard;
import net.minecraft.world.scores.criteria.ObjectiveCriteria;

import java.io.IOException;
import java.io.Reader;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Map;
import java.util.TreeMap;

/**
 * Numbers that do not belong to one creature: "score.my_mod.tasks" of a player, "team.my_mod.points" of their team and "world.my_mod.bosses" of the server. They are scores of the game,
 * so they stay, a side of the screen can show them on both platforms, and /scoreboard reads and changes them. They start at 0.
 */
public final class Scores {
    private static final String WORLD = "world";

    /** When something may happen, what it adds to and sets, all of it with names as above, what it says then, the advancement that it gives and the screen that it opens. {@code when}: or null for always. */
    public record Change(String when, Map<String, Integer> set, Map<String, Integer> add, JsonElement say, Identifier earn, Identifier opens) {
        static Change of(JsonObject o) {
            return new Change(Deed.text(o, "when"), numbers(o, "set"), numbers(o, "add"), o.get("say"), Deed.id(o, "earn"), Deed.id(o, "opens"));
        }

        boolean may(MinecraftServer server, Player who) {
            return holds(server, when, who);
        }

        void run(MinecraftServer server, Player who) {
            world(server);
            player(server, who);
            Words.tell(say, who, who);
            Advances.earn(who, earn);
            if (opens != null) Menus.ask(who, opens);
        }

        /** Whether it changes or says nothing at all. */
        boolean nothing() {
            return set.isEmpty() && add.isEmpty() && (say == null || say.isJsonNull()) && earn == null && opens == null;
        }

        /** Only those of the world, once for whatever number of players. */
        void world(MinecraftServer server) {
            change(server, null, true);
        }

        /** Only those of a player and their team. */
        void player(MinecraftServer server, Player who) {
            change(server, who, false);
        }

        private void change(MinecraftServer server, Player who, boolean world) {
            set.forEach((name, n) -> {
                if (name.startsWith("world.") == world) Scores.set(server, name, n, who);
            });
            add.forEach((name, n) -> {
                if (name.startsWith("world.") == world) Scores.add(server, name, n, who);
            });
        }
    }

    private Scores() {}

    public static Map<String, Integer> numbers(JsonObject json, String key) {
        Map<String, Integer> out = new TreeMap<>();
        if (json.has(key) && json.get(key).isJsonObject()) json.getAsJsonObject(key).entrySet().forEach(e -> out.put(e.getKey(), e.getValue().getAsInt()));
        return out;
    }

    /** Whether this name is of a player, team or world, and not something that a creature remembers. */
    public static boolean is(String name) {
        return name.startsWith("score.") || name.startsWith("team.") || name.startsWith("world.");
    }

    public static boolean holds(MinecraftServer server, String when, Player who) {
        return Memory.holds(when, flag -> false, name -> get(server, name, who));
    }

    /** 0 when there is nobody whose number it could be. */
    public static int get(MinecraftServer server, String name, Player who) {
        ScoreHolder of = of(name, who);
        Objective o = of == null || server == null ? null : server.getScoreboard().getObjective(objective(name));
        ReadOnlyScoreInfo score = o == null ? null : server.getScoreboard().getPlayerScoreInfo(of, o);
        return score == null ? 0 : score.value();
    }

    public static void set(MinecraftServer server, String name, int value, Player who) {
        ScoreHolder of = of(name, who);
        if (of != null && server != null) server.getScoreboard().getOrCreatePlayerScore(of, made(server, objective(name))).set(value);
    }

    public static void add(MinecraftServer server, String name, int more, Player who) {
        set(server, name, (int) Math.clamp((long) get(server, name, who) + more, -1_000_000_000L, 1_000_000_000L), who);
    }

    /** "my_mod.tasks", and for a team or the world "my_mod.tasks.team": each a list of its own, so that a side of the screen shows only what belongs together. */
    private static String objective(String name) {
        int dot = name.indexOf('.');
        String scope = name.substring(0, dot), rest = name.substring(dot + 1);
        return scope.equals("score") ? rest : rest + "." + scope;
    }

    private static ScoreHolder of(String name, Player who) {
        if (name.startsWith("world.")) return ScoreHolder.forNameOnly(WORLD);
        if (who == null) return null;
        PlayerTeam team = name.startsWith("team.") ? who.getTeam() instanceof PlayerTeam t ? t : null : null;
        return team == null ? who : ScoreHolder.forNameOnly(team.getName());                // without a team somebody is one alone
    }

    /** The list that a name is kept in, made when it is not there yet. */
    static Objective made(MinecraftServer server, String objective) {
        Scoreboard all = server.getScoreboard();
        Objective there = all.getObjective(objective);
        if (there != null) return there;
        String[] parts = objective.split("\\.");
        return all.addObjective(objective, ObjectiveCriteria.DUMMY, Component.literal(parts[Math.min(1, parts.length - 1)].replace('_', ' ')), ObjectiveCriteria.RenderType.INTEGER, true, null);
    }

    /** All that the mods use are there from the start, so that /scoreboard knows them before anything has happened. */
    static void begin(MinecraftServer server) {
        for (ModContainer mod : FabricLoader.getInstance().getAllMods()) {
            Path file = Live.find(mod, "mcforall/scores.json").orElse(null);
            if (file == null) continue;
            try (Reader in = Files.newBufferedReader(file)) {
                JsonParser.parseReader(in).getAsJsonArray().forEach(e -> made(server, objective(e.getAsString())));
            } catch (IOException e) {
                McForAll.LOGGER.warn("[MCForAll] Cannot read the scores of mod {}: {}", mod.getMetadata().getId(), e.toString());
            }
        }
    }
}
