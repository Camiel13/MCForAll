package mcforall.runtime.fx;

import com.google.gson.JsonParser;
import com.mojang.serialization.Codec;
import com.mojang.serialization.codecs.RecordCodecBuilder;
import mcforall.runtime.Live;
import mcforall.runtime.lab.Guest;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;
import net.fabricmc.fabric.api.networking.v1.PayloadTypeRegistry;
import net.fabricmc.fabric.api.networking.v1.ServerPlayConnectionEvents;
import net.fabricmc.fabric.api.networking.v1.ServerPlayNetworking;
import net.fabricmc.loader.api.FabricLoader;
import net.fabricmc.loader.api.ModContainer;
import net.minecraft.core.BlockPos;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.util.datafix.DataFixTypes;
import net.minecraft.world.level.saveddata.SavedData;
import net.minecraft.world.level.saveddata.SavedDataType;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;

import java.io.Reader;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.TreeMap;
import java.util.UUID;
import java.util.WeakHashMap;
import java.util.stream.Stream;

/**
 * Areas with their own fog: boxes that are saved with the world ({@link #place}), and balls that go along with a creature
 * ({@link #around}). The server keeps track of who is in which one. In overlapping zones the smallest wins.
 */
public final class FogZones {
    /** Fogs between clear air and the whole fog in a Bedrock pack; the same number as in export/effects.py. */
    public static final int STEPS = 12;
    private static final int EVERY = 5, MIST_EVERY = 40, CELL = 14;
    private static final double MIST_SEEN = 26;

    public static final int STAYS = 20;                    // ticks that the fog around something stays when nobody says again that it is there
    private static final Map<Identifier, FogDefinition> ALL = new TreeMap<>();
    private static final Map<ServerLevel, Map<Object, Ball>> BALLS = new WeakHashMap<>();
    private static final Map<UUID, Identifier> INSIDE = new HashMap<>();

    public record Zone(String name, Identifier fog, BlockPos from, BlockPos to) {
        static final Codec<Zone> CODEC = RecordCodecBuilder.create(i -> i.group(
                Codec.STRING.fieldOf("name").forGetter(Zone::name), Identifier.CODEC.fieldOf("fog").forGetter(Zone::fog),
                BlockPos.CODEC.fieldOf("from").forGetter(Zone::from), BlockPos.CODEC.fieldOf("to").forGetter(Zone::to)).apply(i, Zone::new));

        AABB box() {
            return new AABB(Math.min(from.getX(), to.getX()), Math.min(from.getY(), to.getY()), Math.min(from.getZ(), to.getZ()),
                    Math.max(from.getX(), to.getX()) + 1, Math.max(from.getY(), to.getY()) + 1, Math.max(from.getZ(), to.getZ()) + 1);
        }
    }

    /** A fog that one player sees wherever they are. */
    private record Veil(Identifier fog, ServerLevel level, long until) {}

    private static final Map<UUID, Veil> VEILS = new HashMap<>();

    private record Ball(Identifier fog, Vec3 at, double radius, long until) {}

    /** The placed zones of one world. */
    private static final class Saved extends SavedData {
        static final SavedDataType<Saved> TYPE = new SavedDataType<>(Identifier.fromNamespaceAndPath("mcforall", "fog_zones"), () -> new Saved(List.of()),
                Zone.CODEC.listOf().xmap(Saved::new, s -> List.copyOf(s.zones.values())), DataFixTypes.SAVED_DATA_COMMAND_STORAGE);
        final Map<String, Zone> zones = new TreeMap<>();

        Saved(List<Zone> list) {
            list.forEach(z -> zones.put(z.name(), z));
        }
    }

    private FogZones() {}

    static Runnable read() {
        Map<Identifier, FogDefinition> all = new TreeMap<>();
        for (ModContainer mod : FabricLoader.getInstance().getAllMods()) {
            Path dir = Live.find(mod, "mcforall/fogs").orElse(null);
            if (dir == null) continue;
            try (Stream<Path> files = Files.list(dir)) {
                for (Path file : files.filter(f -> f.toString().endsWith(".json")).sorted().toList()) {
                    try (Reader in = Files.newBufferedReader(file)) {
                        FogDefinition d = FogDefinition.parse(JsonParser.parseReader(in).getAsJsonObject());
                        all.put(d.id(), d);
                    }
                }
            } catch (Exception e) {
                throw new IllegalStateException("Cannot read the MCForAll fogs of mod " + mod.getMetadata().getId(), e);
            }
        }
        return () -> {
            ALL.clear();
            ALL.putAll(all);
        };
    }

    public static void register() {
        PayloadTypeRegistry.clientboundPlay().register(FogPayload.TYPE, FogPayload.CODEC);
        ServerPlayConnectionEvents.DISCONNECT.register((handler, server) -> {
            INSIDE.remove(handler.getPlayer().getUUID());
            VEILS.remove(handler.getPlayer().getUUID());
        });
        ServerTickEvents.END_LEVEL_TICK.register(FogZones::tick);
    }

    public static Map<Identifier, FogDefinition> all() {
        return Collections.unmodifiableMap(ALL);
    }

    public static FogDefinition get(Identifier id) {
        return ALL.get(id);
    }

    /** Put a box of fog in the world, or replace the one with this name. */
    public static void place(ServerLevel level, String name, Identifier fog, BlockPos from, BlockPos to) {
        Saved saved = level.getDataStorage().computeIfAbsent(Saved.TYPE);
        saved.zones.put(name, new Zone(name, fog, from, to));
        saved.setDirty();
    }

    public static boolean remove(ServerLevel level, String name) {
        Saved saved = level.getDataStorage().computeIfAbsent(Saved.TYPE);
        if (saved.zones.remove(name) == null) return false;
        saved.setDirty();
        return true;
    }

    public static Collection<Zone> zones(ServerLevel level) {
        return Collections.unmodifiableCollection(level.getDataStorage().computeIfAbsent(Saved.TYPE).zones.values());
    }

    /** A ball of fog that moves along. Call it again and again; without a call for a second it is gone. */
    public static void around(ServerLevel level, Object key, Identifier fog, Vec3 at, double radius) {
        BALLS.computeIfAbsent(level, l -> new HashMap<>()).put(key, new Ball(fog, at, radius, level.getGameTime() + STAYS));
    }

    /** A fog before the eyes of one player for so many seconds, wherever they go. */
    static void veil(ServerPlayer player, Identifier fog, float seconds) {
        if (ALL.containsKey(fog) && player.level() instanceof ServerLevel level) VEILS.put(player.getUUID(), new Veil(fog, level, level.getGameTime() + Math.round(seconds * 20)));
    }

    static void unveil(ServerPlayer player) {
        VEILS.remove(player.getUUID());
    }

    /** The fog that this player is in, or null. */
    public static Identifier inside(ServerPlayer player) {
        return INSIDE.get(player.getUUID());
    }

    private static void tick(ServerLevel level) {
        long now = level.getGameTime();
        if (now % EVERY != 0 || ALL.isEmpty()) return;
        Map<Object, Ball> balls = BALLS.getOrDefault(level, Map.of());
        if (!balls.isEmpty()) balls.values().removeIf(b -> b.until() < now);
        Collection<Zone> zones = zones(level);
        for (ServerPlayer player : level.players()) {
            Veil veil = VEILS.get(player.getUUID());
            if (veil != null && (veil.level() != level || veil.until() < now || !player.isAlive())) VEILS.remove(player.getUUID(), veil);
            Identifier fog = VEILS.containsKey(player.getUUID()) ? veil.fog() : at(player.getEyePosition(), zones, balls.values());
            Identifier old = INSIDE.get(player.getUUID());
            if (java.util.Objects.equals(fog, old)) continue;
            if (fog == null) INSIDE.remove(player.getUUID());
            else INSIDE.put(player.getUUID(), fog);
            if (Guest.hears(player, FogPayload.TYPE)) ServerPlayNetworking.send(player, new FogPayload(Optional.ofNullable(fog)));
            else Effects.other().fog(player, old == null ? null : ALL.get(old), fog == null ? null : ALL.get(fog));
        }
        if (now % MIST_EVERY == 0) mist(level, zones, balls.values());
    }

    private static Identifier at(Vec3 eye, Collection<Zone> zones, Collection<Ball> balls) {
        Identifier found = null;
        double smallest = Double.MAX_VALUE;
        for (Zone z : zones) {
            AABB box = z.box();
            double size = box.getXsize() * box.getYsize() * box.getZsize();
            if (size < smallest && box.contains(eye) && ALL.containsKey(z.fog())) {
                smallest = size;
                found = z.fog();
            }
        }
        for (Ball b : balls) {
            double size = 4.19 * b.radius() * b.radius() * b.radius();
            if (size < smallest && b.at().distanceToSqr(eye) < b.radius() * b.radius() && ALL.containsKey(b.fog())) {
                smallest = size;
                found = b.fog();
            }
        }
        return found;
    }

    /** Clouds over the floor of zones, only close to players, and once for players who stand together. */
    private static void mist(ServerLevel level, Collection<Zone> zones, Collection<Ball> balls) {
        for (Zone z : zones) {
            FogDefinition d = ALL.get(z.fog());
            if (d != null && d.mist() != null) mist(level, d.mist(), z.box(), null);
        }
        for (Ball b : balls) {
            FogDefinition d = ALL.get(b.fog());
            if (d != null && d.mist() != null) mist(level, d.mist(), AABB.ofSize(b.at(), b.radius() * 2, b.radius() * 2, b.radius() * 2), b);
        }
    }

    private static void mist(ServerLevel level, Identifier effect, AABB box, Ball ball) {
        Set<Vec3> places = new HashSet<>();
        int nx = Math.max(1, (int) Math.round(box.getXsize() / CELL)), nz = Math.max(1, (int) Math.round(box.getZsize() / CELL));
        double sx = box.getXsize() / nx, sz = box.getZsize() / nz;
        for (ServerPlayer p : level.players()) {
            int i0 = Math.max(0, (int) Math.floor((p.getX() - MIST_SEEN - box.minX) / sx)), i1 = Math.min(nx - 1, (int) Math.floor((p.getX() + MIST_SEEN - box.minX) / sx));
            int k0 = Math.max(0, (int) Math.floor((p.getZ() - MIST_SEEN - box.minZ) / sz)), k1 = Math.min(nz - 1, (int) Math.floor((p.getZ() + MIST_SEEN - box.minZ) / sz));
            for (int i = i0; i <= i1; i++) for (int k = k0; k <= k1; k++) places.add(new Vec3(box.minX + (i + 0.5) * sx, box.minY, box.minZ + (k + 0.5) * sz));
        }
        for (Vec3 at : new ArrayList<>(places)) {
            Vec3 floor = floor(level, at.x, at.z, Math.min(box.maxY, (ball == null ? box.maxY : ball.at().y + 2)), box.minY);
            if (floor != null) Effects.play(level, effect, floor, new Vec3(0, 1, 0), 1f, null);
        }
    }

    /** The highest ground inside the zone at this place that has air above it. */
    private static Vec3 floor(ServerLevel level, double x, double z, double top, double bottom) {
        BlockPos.MutableBlockPos pos = new BlockPos.MutableBlockPos((int) Math.floor(x), (int) Math.floor(top - 1e-6), (int) Math.floor(z));
        if (!level.isLoaded(pos)) return null;
        for (; pos.getY() >= Math.max(bottom - 1, level.getMinY()); pos.move(0, -1, 0)) {
            if (!level.getBlockState(pos).getCollisionShape(level, pos).isEmpty()) return new Vec3(x, pos.getY() + 1.05, z);
        }
        return new Vec3(x, bottom, z);
    }
}
