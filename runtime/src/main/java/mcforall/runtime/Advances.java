package mcforall.runtime;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;
import net.fabricmc.loader.api.FabricLoader;
import net.fabricmc.loader.api.ModContainer;
import net.minecraft.advancements.AdvancementHolder;
import net.minecraft.advancements.AdvancementProgress;
import net.minecraft.advancements.CriterionProgress;
import net.minecraft.resources.Identifier;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.entity.player.Player;

import java.io.Reader;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/** Advancements that somebody gets for a number, or because something in a mod gives them ({@code earn=}). They are those of the game, from the data of the mod; the game itself gives none of them. */
public final class Advances {
    private static final int EVERY = 5;                    // ticks
    private static final Set<Identifier> TOLD = new HashSet<>();
    private static final List<String> STEPS = new ArrayList<>();

    /** {@code counts}: the number whose way up players see, one criterion for each step, or null. */
    private record Counted(Identifier id, String when, String counts) {}

    private static List<Counted> all = List.of();

    private Advances() {}

    static Runnable read() {
        List<Counted> out = new ArrayList<>();
        for (ModContainer mod : FabricLoader.getInstance().getAllMods()) {
            Path file = Live.find(mod, "mcforall/advancements.json").orElse(null);
            if (file == null) continue;
            try (Reader in = Files.newBufferedReader(file)) {
                for (JsonElement e : JsonParser.parseReader(in).getAsJsonArray()) {
                    JsonObject o = e.getAsJsonObject();
                    out.add(new Counted(Identifier.parse(Deed.text(o, "id")), Deed.text(o, "when"), Deed.text(o, "counts")));
                }
            } catch (Exception e) {
                throw new IllegalStateException("Cannot read the MCForAll advancements of mod " + mod.getMetadata().getId(), e);
            }
        }
        return () -> all = List.copyOf(out);
    }

    static void register() {
        read().run();
        if (all.isEmpty() && !Live.on()) return;
        ServerTickEvents.END_SERVER_TICK.register(server -> {
            if (server.getTickCount() % EVERY == 0) for (ServerPlayer p : server.getPlayerList().getPlayers()) for (Counted c : all) look(server, p, c);
        });
    }

    private static void look(MinecraftServer server, ServerPlayer p, Counted c) {
        AdvancementHolder it = server.getAdvancements().get(c.id);
        if (it == null) return;
        AdvancementProgress has = p.getAdvancements().getOrStartProgress(it);
        if (has.isDone()) return;
        if (Scores.holds(server, c.when, p)) {
            earn(p, c.id);
        } else if (c.counts != null) {
            int n = Scores.get(server, c.counts, p);
            for (int i = 0; i < n && i < it.value().criteria().size(); i++) {
                CriterionProgress step = has.getCriterion(step(i));
                if (step == null || !step.isDone()) p.getAdvancements().award(it, step(i));
            }
        }
    }

    /** The name of the criterion for a number, as in {@code export/advancements.py}. */
    private static String step(int i) {
        while (STEPS.size() <= i) STEPS.add(String.format(java.util.Locale.ROOT, "n%03d", STEPS.size()));
        return STEPS.get(i);
    }

    /** All of it at once. Nothing for null. */
    public static void earn(Player who, Identifier id) {
        if (id == null || !(who instanceof ServerPlayer p)) return;
        AdvancementHolder it = p.level().getServer().getAdvancements().get(id);
        if (it == null) {
            if (TOLD.add(id)) McForAll.LOGGER.error("[MCForAll] There is no advancement {} in this game", id);
            return;
        }
        List<String> left = new ArrayList<>();
        p.getAdvancements().getOrStartProgress(it).getRemainingCriteria().forEach(left::add);
        for (String name : left) p.getAdvancements().award(it, name);
    }
}
