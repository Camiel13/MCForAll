package mcforall.runtime.geyser;

import mcforall.runtime.McForAll;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.level.Level;
import net.minecraft.world.phys.Vec3;
import org.geysermc.geyser.api.connection.GeyserConnection;

import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

/**
 * The bars of a boss at the top of the screen of a Bedrock player. Each belongs to a creature there, for which Geyser takes one that nobody sees. That game forgets all creatures on its way to another
 * world. Geyser then tells it about the bars again but not about those creatures, so of a bar that came too early only an empty place was left: that of whoever waits for a player right there. So
 * they get all of it once more when they have arrived, and when they are far from where it was.
 */
final class BedrockBars {
    private static final List<Integer> AGAIN = List.of(40, 120, 300);           // ticks after somebody came into a world: nobody tells when their game is done with it
    private static final int OFTEN = 40;
    private static final double FAR = 48;                                       // blocks

    private static final class Stay {
        Level level;
        Vec3 at;
        int ticks;
    }

    private final Map<UUID, Stay> stays = new HashMap<>();
    private Method cache, add, remove;                                          // of Geyser itself
    private Field bars;
    private boolean broken;

    BedrockBars() {
        ServerTickEvents.END_SERVER_TICK.register(server -> {
            if (broken) return;
            stays.keySet().removeIf(id -> server.getPlayerList().getPlayer(id) == null);
            for (ServerPlayer p : server.getPlayerList().getPlayers()) {
                GeyserConnection c = BedrockEffects.connection(p);
                if (c != null) follow(p, c);
            }
        });
    }

    private void follow(ServerPlayer p, GeyserConnection c) {
        Stay s = stays.computeIfAbsent(p.getUUID(), id -> new Stay());
        if (s.level != p.level()) {
            s.level = p.level();
            s.at = p.position();
            s.ticks = 0;
        }
        s.ticks++;
        if (!AGAIN.contains(s.ticks) && (s.ticks % OFTEN != 0 || s.at.distanceToSqr(p.position()) < FAR * FAR)) return;
        s.at = p.position();
        BedrockEffects.inItsLoop(c, () -> again(c));
    }

    private void again(GeyserConnection c) {
        try {
            if (cache == null) cache = c.getClass().getMethod("getEntityCache");
            Object all = cache.invoke(c);
            if (bars == null) {
                bars = all.getClass().getDeclaredField("bossBars");
                bars.setAccessible(true);
            }
            for (Object bar : List.copyOf(((Map<?, ?>) bars.get(all)).values())) {
                if (add == null) {
                    remove = bar.getClass().getMethod("removeBossBar");
                    add = bar.getClass().getMethod("addBossBar");
                }
                remove.invoke(bar);
                add.invoke(bar);
            }
        } catch (ReflectiveOperationException | LinkageError | RuntimeException e) {
            if (!broken) McForAll.LOGGER.warn("[MCForAll] this Geyser does not let us show a bar again ({}): of a boss that waits in another world Bedrock players may see no bar", e.toString());
            broken = true;
        }
    }
}
