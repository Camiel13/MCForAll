package mcforall.runtime.fx;

import net.fabricmc.fabric.api.networking.v1.PlayerLookup;
import net.minecraft.core.BlockPos;
import net.minecraft.network.protocol.Packet;
import net.minecraft.network.protocol.game.ClientboundBlockUpdatePacket;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.level.ChunkPos;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.LightBlock;
import net.minecraft.world.phys.Vec3;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Iterator;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.WeakHashMap;

/**
 * Light that effects and creatures throw on the world. Players are told that there is a light block; the world itself does
 * not change, so nothing can stay behind. It works for every kind of client.
 *
 * <p>Every change makes each client work out its light again, so a world sends at most {@link #BUDGET} per tick. What does
 * not fit waits: new light first, close to players first, then the places that go dark.
 */
public final class LightSpots {
    /** Changes per tick and world: every one makes each client work out its light again. */
    public static final int BUDGET = 24;
    private static final double SEEN = 96;
    private static final int REPEAT = 60;                // ticks: for players who came near after it was lit
    private static final int LOOK = 10;                  // ticks between two looks at who has the land by now
    private static final Set<Integer> AGAIN = Set.of(20, 60, 140, 300, 600);      // ticks after somebody got the land: see fresh()

    private static final Map<ServerLevel, World> WORLDS = new WeakHashMap<>();

    /** A light for a moment. */
    private record Spot(BlockPos pos, int strength, long from, long until, boolean fades) {}

    /** A light that moves along with something. */
    private static final class Lamp {
        BlockPos pos;
        int strength;
        long until, changed;
    }

    private static final class World {
        final List<Spot> spots = new ArrayList<>();
        final Map<Object, Lamp> lamps = new HashMap<>();
        final Map<BlockPos, Integer> shown = new HashMap<>();
        final Map<BlockPos, Map<UUID, Integer>> seen = new HashMap<>();
        int sent, most, waiting;
    }

    private LightSpots() {}

    /** Light of {@code strength} (1 to 15) at a place for a number of ticks. Only air can light up; it looks a little higher too. */
    public static void shine(ServerLevel level, Vec3 at, int strength, int ticks, boolean fades) {
        BlockPos pos = air(level, at);
        if (pos == null) return;
        long now = level.getGameTime();
        WORLDS.computeIfAbsent(level, l -> new World()).spots.add(new Spot(pos, Math.clamp(strength, 1, 15), now, now + ticks, fades));
    }

    /**
     * A light that moves along. Call it again and again; without a call for half a second it goes out. {@code key}: whose
     * light it is. {@code every}: least number of ticks between two changes.
     */
    public static void lamp(ServerLevel level, Object key, Vec3 at, int strength, int every) {
        if (level.players().stream().noneMatch(p -> p.distanceToSqr(at) < SEEN * SEEN)) return;
        World world = WORLDS.computeIfAbsent(level, l -> new World());
        Lamp lamp = world.lamps.get(key);
        long now = level.getGameTime();
        if (lamp == null) {
            BlockPos pos = air(level, at);
            if (pos == null) return;
            world.lamps.put(key, lamp = new Lamp());
            lamp.pos = pos;
            lamp.strength = Math.clamp(strength, 1, 15);
            lamp.changed = now;
        } else if (now - lamp.changed >= every) {
            // On the edge between two blocks it stays where it was
            boolean near = level.getBlockState(lamp.pos).isAir() && Math.abs(at.x - lamp.pos.getX() - 0.5) < 0.8
                    && Math.abs(at.y - lamp.pos.getY() - 0.5) < 0.8 && Math.abs(at.z - lamp.pos.getZ() - 0.5) < 0.8;
            BlockPos pos = near ? lamp.pos : air(level, at);
            int now15 = Math.clamp(strength, 1, 15);
            if (pos != null && (!pos.equals(lamp.pos) || now15 != lamp.strength)) {
                lamp.pos = pos;
                lamp.strength = now15;
                lamp.changed = now;
            }
        }
        lamp.until = now + 10;
    }

    private static BlockPos air(ServerLevel level, Vec3 at) {
        BlockPos pos = BlockPos.containing(at);
        for (int i = 0; i < 4 && level.isLoaded(pos) && !level.getBlockState(pos).isAir(); i++) pos = pos.above();
        return level.isLoaded(pos) && level.getBlockState(pos).isAir() ? pos.immutable() : null;
    }

    /** Call once per tick. */
    public static void tick(ServerLevel level) {
        World world = WORLDS.get(level);
        if (world == null) return;
        long now = level.getGameTime();
        Map<BlockPos, Integer> wanted = new HashMap<>();
        for (Iterator<Spot> i = world.spots.iterator(); i.hasNext(); ) {
            Spot s = i.next();
            if (now >= s.until()) {
                i.remove();
                continue;
            }
            int strength = s.strength();
            if (s.fades()) {                           // in three steps, not every tick
                int step = (int) (3 * (now - s.from()) / Math.max(1, s.until() - s.from()));
                strength = Math.max(1, strength - step * strength / 4);
            }
            wanted.merge(s.pos(), strength, Math::max);
        }
        world.lamps.values().removeIf(l -> l.until < now);
        for (Lamp l : world.lamps.values()) wanted.merge(l.pos, l.strength, Math::max);
        if (wanted.isEmpty() && world.shown.isEmpty()) {
            world.sent = world.waiting = 0;
            return;
        }
        List<BlockPos> change = new ArrayList<>(), dark = new ArrayList<>();
        wanted.forEach((pos, strength) -> {
            if (!strength.equals(world.shown.get(pos))) change.add(pos);
        });
        for (BlockPos pos : world.shown.keySet()) if (!wanted.containsKey(pos)) dark.add(pos);
        if (change.size() + dark.size() > BUDGET) {
            change.sort(Comparator.<BlockPos>comparingInt(p -> world.shown.containsKey(p) ? 1 : 0).thenComparingDouble(p -> nearest(level, p)));
        }
        int left = BUDGET;
        for (BlockPos pos : change) {
            if (left-- <= 0) break;
            world.shown.put(pos, wanted.get(pos));
            send(level, pos, light(pos, wanted.get(pos)));
        }
        for (BlockPos pos : dark) {
            if (left-- <= 0) break;
            world.shown.remove(pos);
            send(level, pos, new ClientboundBlockUpdatePacket(level, pos));
        }
        world.sent = BUDGET - Math.max(left, 0);
        world.most = Math.max(world.most, world.sent);
        world.waiting = Math.max(0, change.size() + dark.size() - BUDGET);
        if (now % LOOK == 0) fresh(level, world);
        // A client that already knows it does nothing with these
        world.shown.forEach((pos, strength) -> {
            if (Math.floorMod(now + pos.hashCode(), REPEAT) == 0) send(level, pos, light(pos, strength));
        });
    }

    /**
     * The land comes to a player with its own light, which the client puts in place a while later: over ours, when that was quicker. Telling it about the same block again does nothing, so for whoever
     * just got the land the block goes away and comes back. Both are there before the client works out its light, so nobody sees it. How late that light is hangs on the client, which does a few chunks per
     * picture: half a second on most computers, and ten on one that draws five pictures per second.
     */
    private static void fresh(ServerLevel level, World world) {
        world.seen.keySet().retainAll(world.shown.keySet());
        world.shown.forEach((pos, strength) -> {
            Map<UUID, Integer> has = world.seen.computeIfAbsent(pos, p -> new HashMap<>());
            Set<UUID> here = new HashSet<>();
            for (ServerPlayer player : PlayerLookup.tracking(level, pos)) {
                if (player.connection.chunkSender.isPending(ChunkPos.pack(pos))) continue;
                here.add(player.getUUID());
                int ticks = has.merge(player.getUUID(), LOOK, Integer::sum);
                if (!AGAIN.contains(ticks)) continue;
                player.connection.send(new ClientboundBlockUpdatePacket(level, pos));
                player.connection.send(light(pos, strength));
            }
            has.keySet().retainAll(here);
        });
    }

    /** For {@code /mcfa status}: lights that players see, changes in the last tick, the most ever in one tick, and how many wait. */
    public static int[] state(ServerLevel level) {
        World w = WORLDS.get(level);
        return w == null ? new int[4] : new int[]{w.shown.size(), w.sent, w.most, w.waiting};
    }

    private static double nearest(ServerLevel level, BlockPos pos) {
        double best = Double.MAX_VALUE;
        for (ServerPlayer p : level.players()) best = Math.min(best, p.distanceToSqr(pos.getX() + 0.5, pos.getY() + 0.5, pos.getZ() + 0.5));
        return best;
    }

    private static Packet<?> light(BlockPos pos, int strength) {
        return new ClientboundBlockUpdatePacket(pos, Blocks.LIGHT.defaultBlockState().setValue(LightBlock.LEVEL, strength));
    }

    private static void send(ServerLevel level, BlockPos pos, Packet<?> packet) {
        for (ServerPlayer player : PlayerLookup.around(level, pos, SEEN * 1.3)) player.connection.send(packet);
    }
}
