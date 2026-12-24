package mcforall.runtime;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import mcforall.runtime.behavior.Words;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;
import net.fabricmc.fabric.api.networking.v1.ServerPlayConnectionEvents;
import net.fabricmc.loader.api.FabricLoader;
import net.fabricmc.loader.api.ModContainer;
import net.minecraft.network.chat.Component;
import net.minecraft.network.chat.numbers.BlankFormat;
import net.minecraft.network.protocol.game.ClientboundResetScorePacket;
import net.minecraft.network.protocol.game.ClientboundSetDisplayObjectivePacket;
import net.minecraft.network.protocol.game.ClientboundSetObjectivePacket;
import net.minecraft.network.protocol.game.ClientboundSetScorePacket;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerBossEvent;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.BossEvent;
import net.minecraft.world.scores.DisplaySlot;
import net.minecraft.world.scores.Objective;
import net.minecraft.world.scores.Scoreboard;
import net.minecraft.world.scores.criteria.ObjectiveCriteria;

import java.io.Reader;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;

/**
 * What players see of tasks and games all the time: a list at the side ({@code rule.board}) and bars at the top ({@code rule.bar}), each player their own. They are those of the game, told to
 * one player by packets, so Bedrock players see them too and the scoreboard of the server stays as it is.
 */
public final class Boards {
    private static final int EVERY = 5;                    // ticks
    private static final String NAME = "mcforall.board";

    private record Line(JsonElement text, String when) {}

    private record Board(JsonElement title, String when, List<Line> lines) {}

    /** {@code most}: what is full, a number or the name of one. */
    private record Bar(JsonElement text, String value, String most, BossEvent.BossBarColor color, BossEvent.BossBarOverlay parts, String when) {}

    /** What one player sees now. {@code lines}: null without a list. {@code below}: what the server itself shows at that place. */
    private static final class Seen {
        ServerPlayer who;
        String title;
        List<String> lines;
        Objective below;
        final Map<Bar, ServerBossEvent> bars = new HashMap<>();
    }

    private static List<Board> boards = List.of();
    private static List<Bar> bars = List.of();
    private static final Map<UUID, Seen> SEEN = new HashMap<>();

    private Boards() {}

    static Runnable read() {
        List<Board> lists = new ArrayList<>();
        List<Bar> all = new ArrayList<>();
        for (ModContainer mod : FabricLoader.getInstance().getAllMods()) {
            Path file = Live.find(mod, "mcforall/boards.json").orElse(null);
            if (file == null) continue;
            try (Reader in = Files.newBufferedReader(file)) {
                for (JsonElement e : JsonParser.parseReader(in).getAsJsonArray()) {
                    JsonObject o = e.getAsJsonObject();
                    if (o.has("value")) {
                        int parts = o.get("parts").getAsInt();
                        all.add(new Bar(o.get("text"), Deed.text(o, "value"), Deed.text(o, "most"), BossEvent.BossBarColor.valueOf(Deed.text(o, "color").toUpperCase(Locale.ROOT)),
                                parts <= 1 ? BossEvent.BossBarOverlay.PROGRESS : BossEvent.BossBarOverlay.valueOf("NOTCHED_" + parts), Deed.text(o, "when")));
                        continue;
                    }
                    List<Line> lines = new ArrayList<>();
                    o.getAsJsonArray("steps").forEach(l -> lines.add(new Line(l.getAsJsonObject().get("text"), Deed.text(l.getAsJsonObject(), "when"))));
                    lists.add(new Board(o.get("title"), Deed.text(o, "when"), List.copyOf(lines)));
                }
            } catch (Exception e) {
                throw new IllegalStateException("Cannot read the MCForAll boards of mod " + mod.getMetadata().getId(), e);
            }
        }
        return () -> {
            SEEN.values().forEach(seen -> {
                hide(seen);
                seen.bars.values().forEach(ServerBossEvent::removeAllPlayers);
            });
            SEEN.clear();
            boards = List.copyOf(lists);
            bars = List.copyOf(all);
        };
    }

    static void register() {
        read().run();
        if (boards.isEmpty() && bars.isEmpty() && !Live.on()) return;
        ServerTickEvents.END_SERVER_TICK.register(server -> {
            if (server.getTickCount() % EVERY == 0 && !(boards.isEmpty() && bars.isEmpty())) for (ServerPlayer p : server.getPlayerList().getPlayers()) show(server, p);
        });
        ServerPlayConnectionEvents.DISCONNECT.register((handler, server) -> {
            Seen seen = SEEN.remove(handler.getPlayer().getUUID());
            if (seen != null) seen.bars.values().forEach(ServerBossEvent::removeAllPlayers);
        });
        ServerLifecycleEvents.SERVER_STOPPED.register(server -> SEEN.clear());
    }

    private static void show(MinecraftServer server, ServerPlayer p) {
        Seen seen = SEEN.computeIfAbsent(p.getUUID(), id -> new Seen());
        if (seen.who != p) {                               // after dying somebody is another one, with the same screen
            seen.bars.values().forEach(ServerBossEvent::removeAllPlayers);
            seen.bars.clear();
            seen.who = p;
        }
        String title = null;
        List<String> lines = null;
        for (Board b : boards) {
            if (!Scores.holds(server, b.when, p)) continue;
            List<String> own = b.lines.stream().filter(l -> Scores.holds(server, l.when, p)).map(l -> Words.of(l.text, p).getString()).toList();
            if (own.isEmpty()) continue;
            title = Words.of(b.title, p).getString();
            lines = own;
            break;
        }
        board(server, p, seen, title, lines);
        for (Bar b : bars) {
            ServerBossEvent there = seen.bars.get(b);
            if (!Scores.holds(server, b.when, p)) {
                if (there != null) seen.bars.remove(b).removeAllPlayers();
                continue;
            }
            Component text = Words.of(b.text, p);
            if (there == null) {
                //? if >=26.1
                there = new ServerBossEvent(UUID.randomUUID(), text, b.color, b.parts);
                //? else
                //~ there = new ServerBossEvent(text, b.color, b.parts);
                //? end
                seen.bars.put(b, there);
            }
            double most = b.most.indexOf('.') > 0 ? Scores.get(server, b.most, p) : Integer.parseInt(b.most);
            there.setName(text);
            there.setProgress(most <= 0 ? 0f : (float) Math.clamp(Scores.get(server, b.value, p) / most, 0.0, 1.0));
            there.addPlayer(p);
        }
    }

    private static void board(MinecraftServer server, ServerPlayer p, Seen seen, String title, List<String> lines) {
        Objective below = server.getScoreboard().getDisplayObjective(DisplaySlot.SIDEBAR);
        if (lines == null) {
            if (seen.lines != null) hide(seen);
            return;
        }
        Objective ours = new Objective(new Scoreboard(), NAME, ObjectiveCriteria.DUMMY, Component.literal(title), ObjectiveCriteria.RenderType.INTEGER, false, BlankFormat.INSTANCE);
        boolean fresh = seen.lines == null;
        if (fresh || !title.equals(seen.title)) p.connection.send(new ClientboundSetObjectivePacket(ours, fresh ? 0 : 2));
        int before = fresh ? 0 : seen.lines.size();
        for (int i = 0; i < lines.size(); i++) {
            // The highest is on top, so with another number of lines all of them move
            if (before == lines.size() && lines.get(i).equals(seen.lines.get(i))) continue;
            p.connection.send(new ClientboundSetScorePacket(owner(i), NAME, lines.size() - i, Optional.of(Component.literal(lines.get(i))), Optional.of(BlankFormat.INSTANCE)));
        }
        for (int i = lines.size(); i < before; i++) p.connection.send(new ClientboundResetScorePacket(owner(i), NAME));
        if (fresh || below != seen.below) p.connection.send(new ClientboundSetDisplayObjectivePacket(DisplaySlot.SIDEBAR, ours));
        seen.title = title;
        seen.lines = lines;
        seen.below = below;
    }

    private static String owner(int line) {
        return "mcforall." + (char) ('a' + line);
    }

    /** Away with the list, and back to what the server shows there. */
    private static void hide(Seen seen) {
        if (seen.who == null) return;
        if (seen.lines != null) {
            Objective ours = new Objective(new Scoreboard(), NAME, ObjectiveCriteria.DUMMY, Component.empty(), ObjectiveCriteria.RenderType.INTEGER, false, null);
            seen.who.connection.send(new ClientboundSetObjectivePacket(ours, 1));
            Objective below = seen.who.level().getServer().getScoreboard().getDisplayObjective(DisplaySlot.SIDEBAR);
            if (below != null) seen.who.connection.send(new ClientboundSetDisplayObjectivePacket(DisplaySlot.SIDEBAR, below));
        }
        seen.lines = null;
        seen.title = null;
    }
}
