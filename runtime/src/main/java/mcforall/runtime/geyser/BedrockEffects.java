package mcforall.runtime.geyser;

import mcforall.runtime.McForAll;
import mcforall.runtime.fx.EffectDefinition;
import mcforall.runtime.fx.Effects;
import mcforall.runtime.fx.FogDefinition;
import mcforall.runtime.fx.FogZones;
import mcforall.runtime.fx.Part;
import mcforall.runtime.fx.PlainParticles;
import mcforall.runtime.fx.Surface;
import net.fabricmc.fabric.api.networking.v1.ServerPlayConnectionEvents;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.level.Level;
import net.minecraft.world.phys.Vec3;
import org.cloudburstmc.math.vector.Vector3f;
import org.geysermc.geyser.api.GeyserApi;
import org.geysermc.geyser.api.bedrock.camera.CameraFade;
import org.geysermc.geyser.api.connection.GeyserConnection;
import org.geysermc.geyser.api.entity.data.GeyserEntityDataTypes;
import org.geysermc.geyser.api.entity.type.GeyserEntity;

import java.awt.Color;
import java.lang.reflect.Constructor;
import java.lang.reflect.Method;
import java.util.HashMap;
import java.util.Locale;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * Effects for Bedrock players.
 *
 * <p>Geyser 2.12.2 exposes no public API for spawning custom resource-pack particles (nor for sending arbitrary Bedrock
 * packets). What happens on the screen goes by the public {@code GeyserConnection.camera()}, see {@link BedrockScreen}. For particles, the primary
 * route mirrors Geyser's own {@code ParticleMapping} by caching reflective handles to {@code SpawnParticleEffectPacket}
 * (checking shaded and unshaded package names), {@code DimensionUtils.javaToBedrock(GeyserSession)} (honoring custom
 * Nether dimension IDs), and {@code GeyserSession.sendUpstreamPacket(BedrockPacket)}.
 *
 * <p>If a Geyser update changes one of these, this logs one warning and shows vanilla particles instead, which Geyser
 * translates itself. One packet that fails (a player who is just leaving) does not switch the others off: only
 * {@link #MAX_FAILURES} in a row do.
 */
final class BedrockEffects implements Effects.Other {
    private static final String PACKETS = "org.cloudburstmc.protocol.bedrock.packet.";
    private static final String SHADED = "org.geysermc.geyser.shaded.";
    private static final int MAX_FAILURES = 5;
    /** Blocks before the eyes: nearer than any wall can be. */
    private static final double FLASH_AWAY = 0.35;
    private static final double EYES = 1.62;

    private boolean packetReady;
    private int failures;                                // in a row; effects are only shown from the server thread
    private final AtomicBoolean fallbackWarned = new AtomicBoolean();
    private final AtomicBoolean screenWarned = new AtomicBoolean();
    private final BedrockScreen screen = new BedrockScreen();
    private final AtomicBoolean fogWarned = new AtomicBoolean();
    private final Map<UUID, Integer> fogTurn = new HashMap<>();

    private Constructor<?> packetCtor;
    private Method setIdentifier, setPosition, setDimensionId, setUniqueEntityId, setMolangVariablesJson;
    private Method vectorFrom, sendUpstream, dimensionToBedrock;

    BedrockEffects() {
        new BedrockBars();
        ServerPlayConnectionEvents.DISCONNECT.register((handler, server) -> {
            fogTurn.remove(handler.getPlayer().getUUID());
            hang.keySet().removeIf(t -> t.player.equals(handler.getPlayer().getUUID()));
        });
        GeyserApi api = GeyserApi.api();
        if (api == null) {
            warnFallback("GeyserApi.api() returned null during initialization");
            return;
        }
        try {
            ClassLoader loader = api.getClass().getClassLoader();
            Class<?> packetClass = find(loader, PACKETS + "SpawnParticleEffectPacket");
            Class<?> basePacket = find(loader, PACKETS + "BedrockPacket");
            Class<?> sessionClass = Class.forName("org.geysermc.geyser.session.GeyserSession", true, loader);
            packetCtor = packetClass.getConstructor();
            vectorFrom = Class.forName("org.cloudburstmc.math.vector.Vector3f", true, loader).getMethod("from", float.class, float.class, float.class);
            sendUpstream = sessionClass.getMethod("sendUpstreamPacket", basePacket);
            setIdentifier = setter(packetClass, "setIdentifier");
            setPosition = setter(packetClass, "setPosition");
            setDimensionId = setter(packetClass, "setDimensionId");
            setUniqueEntityId = setter(packetClass, "setUniqueEntityId");
            setMolangVariablesJson = setter(packetClass, "setMolangVariablesJson");
            dimensionToBedrock = findOptionalDimensionResolver(loader, sessionClass);
            packetReady = true;
        } catch (ReflectiveOperationException | LinkageError e) {
            packetReady = false;
            warnFallback(e.toString());
        }
    }

    private static Class<?> find(ClassLoader loader, String name) throws ClassNotFoundException {
        try {
            return Class.forName(SHADED + name, true, loader);
        } catch (ClassNotFoundException e) {
            return Class.forName(name, true, loader);
        }
    }

    private static Method setter(Class<?> type, String name) throws NoSuchMethodException {
        for (Method m : type.getMethods()) {
            if (m.getName().equals(name) && m.getParameterCount() == 1) return m;
        }
        throw new NoSuchMethodException(type.getName() + "." + name);
    }

    /** Optional lookup for Geyser's dimension mapper so custom Nether dimension IDs work when enabled. */
    private static Method findOptionalDimensionResolver(ClassLoader loader, Class<?> sessionClass) {
        try {
            return Class.forName("org.geysermc.geyser.util.DimensionUtils", true, loader)
                    .getMethod("javaToBedrock", sessionClass);
        } catch (ReflectiveOperationException | LinkageError e) {
            return null;
        }
    }

    private int dimensionId(GeyserConnection connection, ServerPlayer player) {
        if (dimensionToBedrock != null) {
            try {
                if (dimensionToBedrock.invoke(null, connection) instanceof Integer id) return id;
            } catch (ReflectiveOperationException | LinkageError | RuntimeException e) {
                dimensionToBedrock = null;
            }
        }
        var dim = player.level().dimension();
        return dim == Level.NETHER ? 1 : dim == Level.END ? 2 : 0;
    }

    private void warnFallback(String reason) {
        if (fallbackWarned.compareAndSet(false, true)) {
            McForAll.LOGGER.warn("[MCForAll] Geyser custom particle transport is unavailable ({}); falling back to vanilla particles translated natively by Geyser.", reason);
        }
    }

    @Override
    public boolean knows(ServerPlayer player) {
        return connection(player) != null;
    }

    @Override
    public void show(ServerPlayer player, EffectDefinition effect, int emitter, Vec3 at, Vec3 forward, float scale, float length, float line) {
        if (player == null || effect == null || emitter < 0 || emitter >= effect.emitters().size()) return;
        if (!finite(at) || !finite(forward) || !Float.isFinite(scale) || !Float.isFinite(length)) return;
        GeyserApi api = GeyserApi.api();
        if (api == null) return;
        GeyserConnection connection = api.connectionByUuid(player.getUUID());
        if (connection == null) return;

        float safeScale = Math.clamp(scale, 0.05f, 20f);
        float safeLength = Math.max(0.05f, length);
        Vec3 dir = forward.lengthSqr() > 1e-6 ? forward.normalize() : new Vec3(0, 1, 0);

        if (send(connection, player, effect.id() + "_" + emitter, at, -1, variable("scale", safeScale), variable("time", safeLength), variable("line", line / 2), variable("fx", dir.x), variable("fy", dir.y), variable("fz", dir.z))) return;
        PlainParticles.show(player, effect, emitter, at, dir, safeScale, safeLength);
    }

    @Override
    public void lie(ServerPlayer player, EffectDefinition effect, int emitter, Surface.Face face, Vec3 at, Vec3 middle, float part, float scale) {
        GeyserConnection connection = connection(player);
        if (connection == null || !finite(at) || !finite(middle)) return;
        var box = face.box();
        double along = face.axis() == 0 ? box.getZsize() : box.getXsize(), across = face.axis() == 1 ? box.getZsize() : box.getYsize();
        send(connection, player, effect.id() + "_" + emitter + "_" + (face.axis() == 1 ? "top" : face.axis() == 0 ? "x" : "z"), at, -1, variable("scale", Math.clamp(scale, 0.05f, 20f)),
                variable("x", middle.x - at.x), variable("z", middle.z - at.z), variable("a", along / 2), variable("b", across / 2), variable("part", part));
    }

    @Override
    public void hang(ServerPlayer player, EffectDefinition effect, int emitter, int axis, net.minecraft.world.phys.AABB box, Vec3 at, Vec3 middle, float part, float scale) {
        GeyserConnection connection = connection(player);
        if (connection == null || !finite(at) || !finite(middle)) return;
        Vec3 way = middle.subtract(at);
        double along = axis == 0 ? box.getZsize() : box.getXsize(), across = axis == 1 ? box.getZsize() : box.getYsize();
        send(connection, player, effect.id() + "_" + emitter + "_" + (axis == 1 ? "top" : axis == 0 ? "wall_x" : "wall_z"), at, -1, variable("scale", Math.clamp(scale, 0.05f, 20f)),
                variable("x", axis == 0 ? way.z : way.x), variable("z", axis == 1 ? way.z : way.y), variable("a", along / 2), variable("b", across / 2), variable("part", part));
    }

    private record Told(UUID player, int who) {}

    private final Map<Told, Vec3> hang = new HashMap<>();                       // where they were told last that somebody hangs

    @Override
    public void hangs(ServerPlayer player, Entity who, Vec3 there) {
        Told key = new Told(player.getUUID(), who.getId());
        Vec3 last = hang.get(key);
        if (there == null ? last == null : !finite(there) || last != null && last.distanceToSqr(there) < 0.01) return;
        GeyserConnection connection = connection(player);
        GeyserEntity e = connection == null ? null : connection.entities().byJavaId(who.getId());
        if (there == null || e == null) hang.remove(key);
        else hang.put(key, there);
        // It counts from the eyes of a player there, and from the feet of anything else
        if (e != null) e.override(GeyserEntityDataTypes.SEAT_OFFSET, there == null ? null : Vector3f.from(there.x, there.y + (who instanceof Player ? EYES : 0), there.z));
    }

    /** Starts a particle of a pack. {@code on}: the id that Bedrock knows an entity by, from which {@code at} is then measured, or -1. Returns whether it went out. */
    private boolean send(GeyserConnection connection, ServerPlayer player, String name, Vec3 at, long on, String... variables) {
        if (!packetReady || player.hasDisconnected()) return false;
        try {
            Object p = packetCtor.newInstance();
            setIdentifier.invoke(p, name);
            setPosition.invoke(p, vectorFrom.invoke(null, (float) at.x, (float) at.y, (float) at.z));
            setDimensionId.invoke(p, dimensionId(connection, player));
            setUniqueEntityId.invoke(p, on);
            setMolangVariablesJson.invoke(p, Optional.of("[" + String.join(",", variables) + "]"));
            sendUpstream.invoke(connection, p);
            failures = 0;
            return true;
        } catch (ReflectiveOperationException | LinkageError | RuntimeException e) {
            if (player.hasDisconnected()) return false;      // it left just now: that says nothing about the others
            if (++failures >= MAX_FAILURES) {
                packetReady = false;
                warnFallback("sending failed " + failures + " times in a row: " + (e.getCause() != null ? e.getCause() : e));
            }
            return false;
        }
    }

    @Override
    public void screen(ServerPlayer player, EffectDefinition effect, Part.Screen part, Vec3 at, float yaw, float scale, float strength, Entity on, float late) {
        GeyserConnection connection = connection(player);
        if (connection == null) return;
        try {
            if (part instanceof Part.Flash f) flash(connection, player, effect, f, strength);
            else screen.show(player, connection, part, at, yaw, scale, strength, on, late);
        } catch (LinkageError | RuntimeException e) {
            warnOnce(screenWarned, "effects on the screen", e);
        }
    }

    @Override
    public void take(ServerPlayer player) {
        screen.take(player);
    }

    @Override
    public void release(ServerPlayer player) {
        GeyserConnection connection = connection(player);
        if (connection == null) return;
        try {
            screen.release(player, connection);
        } catch (LinkageError | RuntimeException e) {
            warnOnce(screenWarned, "effects on the screen", e);
        }
    }

    /** Geyser only covers a view completely. A sheet of light before the eyes, that goes along with them, can be as weak as it has to be, and fades as on Java. */
    private void flash(GeyserConnection connection, ServerPlayer player, EffectDefinition effect, Part.Flash f, float strength) {
        Vec3 before = player.getViewVector(1f).scale(FLASH_AWAY).add(0, player.getEyeHeight(), 0);
        var self = connection.entities().byJavaId(player.getId());                       // not there yet for who just came in
        if (self != null && send(connection, player, effect.id().getNamespace() + ":screen_flash", before, self.geyserId(), variable("time", f.seconds()), variable("strength", strength),
                variable("r", (f.color() >> 16 & 255) / 255f), variable("g", (f.color() >> 8 & 255) / 255f), variable("b", (f.color() & 255) / 255f))) return;
        if (strength < 0.3f) return;
        connection.camera().sendCameraFade(CameraFade.builder().color(new Color(f.color())).fadeInSeconds(0f).fadeHoldSeconds(0f)
                .fadeOutSeconds(Math.clamp(f.seconds() * strength, BedrockScreen.SHORTEST_FADE, 1f)).build());
    }

    /**
     * Bedrock knows no fog that changes slowly, so it goes through the steps of the pack: thicker and thicker, or back. A
     * player who turns around halfway cancels what was still to come.
     */
    @Override
    public void fog(ServerPlayer player, FogDefinition from, FogDefinition to) {
        if (connection(player) == null || !(player.level() instanceof ServerLevel level)) return;
        UUID id = player.getUUID();
        int turn = fogTurn.merge(id, 1, Integer::sum);
        FogDefinition leads = to != null ? to : from;
        if (leads == null) return;
        for (int k = 0; k < FogZones.STEPS; k++) {
            int step = to != null ? k + 1 : FogZones.STEPS - 1 - k;
            Effects.later(level, leads.blend() * k / FogZones.STEPS, () -> {
                GeyserConnection c = connection(player);
                if (c == null || player.hasDisconnected() || fogTurn.getOrDefault(id, 0) != turn) return;
                try {
                    String now = step == 0 ? null : leads.id() + "_" + step;
                    String[] old = c.camera().fogEffects().stream().filter(f -> !f.equals(now) && ours(f)).toArray(String[]::new);
                    if (now != null) c.camera().sendFog(now);
                    if (old.length > 0) c.camera().removeFog(old);
                } catch (LinkageError | RuntimeException e) {
                    warnOnce(fogWarned, "fog", e);
                }
            });
        }
    }

    private static boolean ours(String fog) {
        int end = fog.lastIndexOf('_');
        Identifier id = end < 0 ? null : Identifier.tryParse(fog.substring(0, end));
        return id != null && FogZones.get(id) != null;
    }

    private static Method loop;                          // of Geyser itself, or null when it has none
    private static boolean searched;

    /** Does this on the thread of Geyser on which it sends its own packets, so that what we ask comes in the order in which we ask it. Only from the thread of the server. */
    static void inItsLoop(GeyserConnection c, Runnable what) {
        try {
            if (!searched) {
                searched = true;
                loop = c.getClass().getMethod("executeInEventLoop", Runnable.class);
            }
            if (loop != null) {
                loop.invoke(c, what);
                return;
            }
        } catch (ReflectiveOperationException | RuntimeException e) {
            loop = null;
            McForAll.LOGGER.warn("[MCForAll] this Geyser does not let us on its own thread ({}): the locks of fx.lock may come in another order", e.toString());
        }
        what.run();
    }

    static GeyserConnection connection(ServerPlayer player) {
        GeyserApi api = GeyserApi.api();
        return api == null || player == null ? null : api.connectionByUuid(player.getUUID());
    }

    private static void warnOnce(AtomicBoolean said, String what, Throwable e) {
        if (said.compareAndSet(false, true)) McForAll.LOGGER.warn("[MCForAll] Geyser {} failed; Bedrock players go without it ({})", what, e.toString());
    }

    private static boolean finite(Vec3 v) {
        return v != null && Double.isFinite(v.x) && Double.isFinite(v.y) && Double.isFinite(v.z);
    }

    private static String variable(String name, double value) {
        return String.format(Locale.ROOT, "{\"name\":\"variable.%s\",\"value\":{\"type\":\"float\",\"value\":%.4f}}", name, value);
    }
}
