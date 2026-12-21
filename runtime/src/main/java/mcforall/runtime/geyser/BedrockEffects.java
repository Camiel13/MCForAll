package mcforall.runtime.geyser;

import mcforall.runtime.McForAll;
import mcforall.runtime.fx.EffectDefinition;
import mcforall.runtime.fx.Effects;
import mcforall.runtime.fx.FogDefinition;
import mcforall.runtime.fx.FogZones;
import net.minecraft.core.particles.DustParticleOptions;
import net.minecraft.core.particles.ParticleOptions;
import net.minecraft.core.particles.ParticleTypes;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.level.Level;
import net.minecraft.world.phys.Vec3;
import org.geysermc.geyser.api.GeyserApi;
import org.geysermc.geyser.api.bedrock.camera.CameraFade;
import org.geysermc.geyser.api.bedrock.camera.CameraShake;
import org.geysermc.geyser.api.connection.GeyserConnection;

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
 * packets). Camera shake uses the public {@code GeyserConnection.camera()} API directly. For particles, the primary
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
    private static final int MAX_FALLBACK_PARTICLES = 12;
    private static final int MAX_FAILURES = 5;
    private static final float LEAST_FLASH = 0.3f;
    /** In seconds. Geyser refuses a fade that is shorter. */
    private static final float SHORTEST_FLASH = 0.5f;
    private static final float FALLBACK_STEP = 0.25f;    // seconds between the puffs of a stream

    private boolean packetReady;
    private int failures;                                // in a row; effects are only shown from the server thread
    private final AtomicBoolean fallbackWarned = new AtomicBoolean();
    private final AtomicBoolean shakeWarned = new AtomicBoolean();
    private final AtomicBoolean flashWarned = new AtomicBoolean();
    private final AtomicBoolean fogWarned = new AtomicBoolean();
    private final Map<UUID, Integer> fogTurn = new HashMap<>();

    private Constructor<?> packetCtor;
    private Method setIdentifier, setPosition, setDimensionId, setUniqueEntityId, setMolangVariablesJson;
    private Method vectorFrom, sendUpstream, dimensionToBedrock;

    BedrockEffects() {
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
    public void show(ServerPlayer player, EffectDefinition effect, int emitter, Vec3 at, Vec3 forward, float scale, float length) {
        if (player == null || effect == null || emitter < 0 || emitter >= effect.emitters().size()) return;
        if (!finite(at) || !finite(forward) || !Float.isFinite(scale) || !Float.isFinite(length)) return;
        GeyserApi api = GeyserApi.api();
        if (api == null) return;
        GeyserConnection connection = api.connectionByUuid(player.getUUID());
        if (connection == null) return;

        float safeScale = Math.clamp(scale, 0.05f, 20f);
        float safeLength = Math.max(0.05f, length);
        Vec3 dir = forward.lengthSqr() > 1e-6 ? forward.normalize() : new Vec3(0, 1, 0);

        if (packetReady) {
            try {
                Object p = packetCtor.newInstance();
                setIdentifier.invoke(p, effect.id() + "_" + emitter);
                setPosition.invoke(p, vectorFrom.invoke(null, (float) at.x, (float) at.y, (float) at.z));
                setDimensionId.invoke(p, dimensionId(connection, player));
                setUniqueEntityId.invoke(p, -1L);
                setMolangVariablesJson.invoke(p, Optional.of("[" + String.join(",",
                        variable("scale", safeScale),
                        variable("time", safeLength),
                        variable("fx", dir.x),
                        variable("fy", dir.y),
                        variable("fz", dir.z)) + "]"));
                sendUpstream.invoke(connection, p);
                failures = 0;
                return;
            } catch (ReflectiveOperationException | LinkageError | RuntimeException e) {
                if (++failures >= MAX_FAILURES) {
                    packetReady = false;
                    warnFallback("sending failed " + failures + " times in a row: " + (e.getCause() != null ? e.getCause() : e));
                }
            }
        }
        if (!(player.level() instanceof ServerLevel level)) return;
        // A blast is one puff; a stream keeps blowing for as long as the effect lasts
        float lasts = effect.emitters().get(emitter).burst() > 0 ? 0 : safeLength;
        for (float t = 0; t <= lasts; t += FALLBACK_STEP) {
            Effects.later(level, t, () -> {
                if (!player.hasDisconnected() && player.level() == level) showVanillaFallback(level, player, effect, emitter, at, dir, safeScale);
            });
        }
    }

    /**
     * Per-player vanilla particle fallback chosen strictly from the effect's emitter data (color, light flag, blast).
     * Geyser natively translates all particle types used here via {@code mappings/particles.json}.
     */
    private static void showVanillaFallback(ServerLevel level, ServerPlayer player, EffectDefinition effect, int emitterIndex,
                                            Vec3 at, Vec3 dir, float scale) {
        EffectDefinition.Emitter em = effect.emitters().get(emitterIndex);
        Vec3 pos = at.add(dir.scale(em.ahead() * scale));
        int rawCount = em.burst() > 0 ? em.burst() : Math.round(em.rate() * FALLBACK_STEP);
        int count = Math.clamp(Math.max(1, rawCount), 1, MAX_FALLBACK_PARTICLES);
        double spread = Math.clamp(Math.max(em.area(), em.spread() * 0.02f) * scale, 0.05, 4.0);
        double speed = Math.clamp(Math.max(0.0, em.speedHigh()) * 0.08 * scale, 0.0, 0.5);
        ParticleOptions particle = chooseFallbackParticle(effect, emitterIndex, em, scale);
        level.sendParticles(player, particle, false, false, pos.x, pos.y, pos.z, count, spread, spread, spread, speed);
    }

    private static ParticleOptions chooseFallbackParticle(EffectDefinition effect, int emitterIndex,
                                                          EffectDefinition.Emitter em, float scale) {
        if (effect.blast() != null && emitterIndex == 0) {
            return scale >= 0.8f ? ParticleTypes.EXPLOSION_EMITTER : ParticleTypes.EXPLOSION;
        }
        float[] color = em.color();
        float r = 1f, g = 1f, b = 1f, a = 1f;
        if (color != null && color.length >= 5) {
            r = Math.clamp(EffectDefinition.Emitter.at(color, 4, 0, 0.35f), 0f, 1f);
            g = Math.clamp(EffectDefinition.Emitter.at(color, 4, 1, 0.35f), 0f, 1f);
            b = Math.clamp(EffectDefinition.Emitter.at(color, 4, 2, 0.35f), 0f, 1f);
            a = Math.clamp(EffectDefinition.Emitter.at(color, 4, 3, 0.35f), 0f, 1f);
        }
        if (em.light()) {
            if (b > r + 0.15f) return ParticleTypes.SOUL_FIRE_FLAME;
            if (r > b + 0.1f && r > 0.5f) return ParticleTypes.FLAME;
            return ParticleTypes.ELECTRIC_SPARK;
        }
        float max = Math.max(r, Math.max(g, b));
        float min = Math.min(r, Math.min(g, b));
        if (max - min < 0.2f) {
            return a < 0.7f ? ParticleTypes.CAMPFIRE_COSY_SMOKE : ParticleTypes.LARGE_SMOKE;
        }
        int rgb = (Math.round(r * 255f) << 16) | (Math.round(g * 255f) << 8) | Math.round(b * 255f);
        float size = em.size() != null && em.size().length >= 2
                ? EffectDefinition.Emitter.at(em.size(), 1, 0, 0.35f) * scale
                : scale;
        return new DustParticleOptions(rgb, Math.clamp(Float.isFinite(size) ? size : scale, 0.5f, 4.0f));
    }

    /** Bedrock can only cover the whole view with one color, so weak flashes are left out and the others are short. */
    @Override
    public void flash(ServerPlayer player, int color, float strength, float seconds) {
        GeyserConnection connection = connection(player);
        if (connection == null || strength < LEAST_FLASH) return;
        try {
            connection.camera().sendCameraFade(CameraFade.builder().color(new Color(color)).fadeInSeconds(0f).fadeHoldSeconds(0f)
                    .fadeOutSeconds(Math.clamp(seconds * strength, SHORTEST_FLASH, 1f)).build());
        } catch (LinkageError | RuntimeException e) {
            warnOnce(flashWarned, "camera flash", e);
        }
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

    private static GeyserConnection connection(ServerPlayer player) {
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

    @Override
    public void shake(ServerPlayer player, float strength, float seconds) {
        if (player == null || !Float.isFinite(strength) || !Float.isFinite(seconds) || seconds <= 0f) return;
        GeyserApi api = GeyserApi.api();
        if (api == null) return;
        GeyserConnection connection = api.connectionByUuid(player.getUUID());
        if (connection == null) return;
        try {
            connection.camera().shakeCamera(Math.min(strength * 0.6f, 4f), seconds, CameraShake.POSITIONAL);
            connection.camera().shakeCamera(Math.min(strength * 0.4f, 4f), seconds, CameraShake.ROTATIONAL);
        } catch (LinkageError | RuntimeException e) {
            if (shakeWarned.compareAndSet(false, true)) {
                McForAll.LOGGER.warn("[MCForAll] Geyser camera shake failed; Bedrock players will not feel screen shake ({})", e.toString());
            }
        }
    }
}
