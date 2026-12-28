package mcforall.runtime.fx;

import net.fabricmc.fabric.api.entity.event.v1.ServerLivingEntityEvents;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;
import net.fabricmc.fabric.api.networking.v1.ServerPlayConnectionEvents;
import net.fabricmc.fabric.api.networking.v1.ServerPlayNetworking;
import net.minecraft.resources.Identifier;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.tags.DamageTypeTags;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.phys.Vec3;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.function.Predicate;

/**
 * What players are in the middle of, as far as the server has to know it: where a camera of ours is now, because they see and hear from there; who cannot be hurt; and what
 * goes on with a camera, for who comes in halfway. All of it is only in memory: after a restart everybody is simply themselves again.
 */
public final class Scenes {
    /** The name in a {@link PartPayload} that gives everything back, instead of beginning something. */
    static final Identifier RELEASE = Identifier.fromNamespaceAndPath("mcforall", "release");
    /** The same for the time on the server, in {@code on}: every {@link #BEAT_EVERY} ticks to who has something on their screen, and 0 when that is over. So a camera does not run ahead of a slow server. */
    public static final Identifier BEAT = Identifier.fromNamespaceAndPath("mcforall", "beat");
    /** And for a new scene that takes over: what the old one held is let go, and its picture stays until the new one has its own. */
    public static final Identifier TAKE = Identifier.fromNamespaceAndPath("mcforall", "take");
    private static final int BEAT_EVERY = 2;
    private static final float SETTLED = 1;              // seconds after coming in: then a client has its world, and we know what it understands

    /** The camera of one player. {@code off}: from the entity that it goes along with to the place of the effect. */
    private record Film(ServerPlayer player, ServerLevel level, Part.Camera camera, Vec3 at, Vec3 off, Entity on, CameraPath.Pose from, float yaw, float scale, long since) {}

    private record Safe(ServerLevel level, long until) {}

    /**
     * Who takes part in an effect with {@link Part.Safe}: whoever was near when that began, and who came in halfway. From then on it is about them, wherever they are: who only walks by sees no
     * black between two shots of a camera that they do not have. A player who died is another one, and is out of it.
     */
    static final class Cast {
        private final Set<ServerPlayer> in = new HashSet<>();
        private boolean closed;

        void begin() {
            closed = true;
        }

        void add(ServerPlayer player) {
            in.add(player);
        }

        /** Null: ask how far away they are. */
        Boolean has(ServerPlayer player, Part.Screen part) {
            return closed && part.radius() > 0 && lasts(part) > 0 ? in.contains(player) && player.isAlive() : null;
        }
    }

    /** A part that began for everybody around, of an effect with a camera. {@code yaw}: which way ahead is, or NaN for away from the player. {@code turn}: see {@link #turn}. */
    record Begun(ServerLevel level, EffectDefinition effect, int index, Part.Screen part, Vec3 at, float yaw, float scale, Entity on, Predicate<ServerPlayer> to, Cast cast, long since, long turn) {}

    private static final Map<UUID, Film> FILMS = new HashMap<>();
    private static final Map<UUID, Safe> SAFE = new HashMap<>();
    private static final Map<UUID, Long> RELEASED = new HashMap<>();
    private static final Map<UUID, Long> WATCHING = new HashMap<>();     // until which tick there is something on their screen
    private static final List<Begun> BEGUN = new ArrayList<>();
    private static long turns;

    private Scenes() {}

    static void register() {
        ServerLivingEntityEvents.ALLOW_DAMAGE.register((entity, source, amount) -> !(entity instanceof ServerPlayer p && safe(p)) || source.is(DamageTypeTags.BYPASSES_INVULNERABILITY));
        ServerTickEvents.END_SERVER_TICK.register(Scenes::beat);
        ServerPlayConnectionEvents.JOIN.register((handler, sender, server) -> {
            ServerPlayer player = handler.getPlayer();
            if (player.level() instanceof ServerLevel level) Effects.later(level, SETTLED, () -> join(player, level));
        });
        ServerPlayConnectionEvents.DISCONNECT.register((handler, server) -> {
            FILMS.remove(handler.getPlayer().getUUID());
            WATCHING.remove(handler.getPlayer().getUUID());
            SAFE.remove(handler.getPlayer().getUUID());
        });
    }

    /** The server stopped. The next one in the same game begins with nobody in a scene. */
    static void clear() {
        FILMS.clear();
        SAFE.clear();
        RELEASED.clear();
        WATCHING.clear();
        BEGUN.clear();
    }

    private static long now(ServerLevel level) {
        return level.getServer().getTickCount();
    }

    // ---- one clock for the server and the screens

    private static void beat(MinecraftServer server) {
        long now = server.getTickCount();
        if (WATCHING.isEmpty() || now % BEAT_EVERY != 0) return;
        WATCHING.entrySet().removeIf(e -> {
            ServerPlayer player = server.getPlayerList().getPlayer(e.getKey());
            if (player == null) return true;
            tell(player, BEAT, now < e.getValue() ? (int) now : 0);
            return now >= e.getValue();
        });
    }

    private static void tell(ServerPlayer player, Identifier what, int tick) {
        ServerPlayNetworking.send(player, new PartPayload(what, 0, Vec3.ZERO, 0, 1, 0, tick, 0));
    }

    /** Something begins on the screen of a Java player that lasts so many seconds. */
    static void watches(ServerPlayer player, float seconds) {
        if (seconds <= 0 || !(player.level() instanceof ServerLevel level)) return;
        if (WATCHING.merge(player.getUUID(), now(level) + (long) Math.ceil(seconds * 20), Math::max) != null) tell(player, BEAT, (int) now(level));
    }

    /** A new scene begins for this player. What another one still held or wanted to do is over. */
    static void take(ServerPlayer player, long turn) {
        UUID id = player.getUUID();
        if (!FILMS.containsKey(id) && !SAFE.containsKey(id)) return;
        RELEASED.merge(id, turn, Math::max);
        SAFE.remove(id);
        if (Effects.plays(player)) tell(player, TAKE, 0);
        else if (Effects.other().knows(player)) Effects.other().take(player);
    }

    /** Where the camera of this player was when their film began. */
    public static CameraPath.Pose from(ServerPlayer player) {
        Film f = FILMS.get(player.getUUID());
        return f == null ? eyes(player) : f.from;
    }

    // ---- where they look from

    static void film(ServerPlayer player, Part.Camera camera, Vec3 at, float yaw, float scale, Entity on, float late) {
        if (!(player.level() instanceof ServerLevel level)) return;
        Entity along = camera.ofViewer() ? player : on;
        Vec3 origin = camera.ofViewer() ? player.position() : at;
        FILMS.put(player.getUUID(), new Film(player, level, camera, origin, along == null ? Vec3.ZERO : origin.subtract(along.position()), along, view(player), yaw, scale, now(level) - Math.round(late * 20)));
    }

    private static CameraPath.Pose eyes(ServerPlayer player) {
        return new CameraPath.Pose(player.getEyePosition(), player.getYRot(), player.getXRot());
    }

    /** Where this player looks from and hears now: the camera of an effect, else their own eyes. */
    public static CameraPath.Pose view(ServerPlayer player) {
        CameraPath.Pose eyes = eyes(player);
        Film f = FILMS.get(player.getUUID());
        if (f == null) return eyes;
        Vec3 origin = f.camera.follow() && f.on != null && !f.on.isRemoved() ? f.on.position().add(f.off) : f.at;
        CameraPath.Pose now = f.player != player || f.level != player.level() || !player.isAlive() ? null
                : CameraPath.at(f.camera, (now(f.level) - f.since) / 20f, origin, f.yaw, f.scale, f.from, eyes, null, player);
        if (now == null) FILMS.remove(player.getUUID());
        return now == null ? eyes : now;
    }

    /** How far this player is from a place, with their body or with a camera of ours: the nearest of the two. */
    public static double away(ServerPlayer player, Vec3 at) {
        double body = player.getEyePosition().distanceTo(at);
        return FILMS.containsKey(player.getUUID()) ? Math.min(body, view(player).at().distanceTo(at)) : body;
    }

    // ---- who cannot be hurt

    static void protect(ServerPlayer player, float seconds) {
        if (!(player.level() instanceof ServerLevel level)) return;
        Safe old = SAFE.get(player.getUUID());
        long until = now(level) + Math.round(seconds * 20);
        SAFE.put(player.getUUID(), new Safe(level, old != null && old.level == level ? Math.max(old.until, until) : until));
    }

    /** Whether nothing can hurt this player now. */
    public static boolean safe(ServerPlayer player) {
        Safe s = SAFE.get(player.getUUID());
        if (s == null) return false;
        if (s.level == player.level() && now(s.level) < s.until) return true;
        SAFE.remove(player.getUUID());
        return false;
    }

    // ---- to stop, and to come in halfway

    /** The order in which effects began. What is older than the last time that somebody was released does nothing more to them. */
    static long turn() {
        return ++turns;
    }

    static boolean released(ServerPlayer player, long turn) {
        return RELEASED.getOrDefault(player.getUUID(), 0L) > turn;
    }

    /** Gives a player everything back at once: camera, controls, screen. What effects still wanted to do on their screen does not come any more. */
    public static void release(ServerPlayer player) {
        UUID id = player.getUUID();
        RELEASED.put(id, turn());
        FILMS.remove(id);
        SAFE.remove(id);
        WATCHING.remove(id);
        FogZones.unveil(player);
        if (Effects.plays(player)) ServerPlayNetworking.send(player, new PartPayload(RELEASE, -1, Vec3.ZERO, 0, 1, 0, 0, 0));
        else if (Effects.other().knows(player)) Effects.other().release(player);
    }

    static void began(Begun part) {
        long now = now(part.level);
        BEGUN.removeIf(b -> b.level.getServer() != part.level.getServer() || over(b, now));
        if (part.part.radius() > 0 && lasts(part.part) > 0) BEGUN.add(part);
    }

    private static boolean over(Begun b, long now) {
        return now - b.since >= lasts(b.part) * 20;
    }

    /** How long a player who comes in later can still be part of it. 0 is for what only is a moment. */
    static float lasts(Part.Screen part) {
        return switch (part) {
            case Part.Camera c -> c.scene() + c.back();
            case Part.Fade f -> f.into() + f.hold() + f.out();
            case Part.View v -> v.seconds();
            case Part.Lock l -> l.seconds();
            case Part.Hide h -> h.seconds();
            case Part.Haze h -> h.seconds();
            case Part.Safe s -> s.seconds();
            default -> 0;
        };
    }

    private static void join(ServerPlayer player, ServerLevel level) {
        if (player.hasDisconnected() || player.level() != level) return;
        long now = now(level);
        for (Begun b : List.copyOf(BEGUN)) {
            if (b.level != level || over(b, now) || released(player, b.turn) || !b.to.test(player) || player.getEyePosition().distanceTo(b.at) > b.part.radius() * Math.max(b.scale, 0.1)) continue;
            if (b.part instanceof Part.Safe) b.cast.add(player);
            Stage.begin(level, player, b.effect, b.index, b.part, b.at, b.yaw, b.scale, 1, b.on, (now - b.since) / 20f);
        }
    }
}
