package mcforall.runtime.fx;

import net.minecraft.core.particles.DustParticleOptions;
import net.minecraft.core.particles.ParticleOptions;
import net.minecraft.core.particles.ParticleTypes;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.phys.Vec3;

/**
 * An effect with the particles of the game itself, as near as those come: for a Java player without this mod, and for a Bedrock player when Geyser cannot
 * show ours. They follow from the sprite, the color, the size and the way of each emitter.
 */
public final class PlainParticles {
    private static final int MOST = 24;                  // at once from one emitter
    private static final float LATER = 0.35f;            // the part of their life at which they look most like themselves
    private static final float DUST = 8f;                // size of dust for one block: smaller than ours, because it is a full square
    private static final float STEP = 0.25f;             // seconds between the puffs of a stream

    private PlainParticles() {}

    /** A burst is one puff; a stream keeps blowing for {@code length} seconds. */
    public static void show(ServerPlayer player, EffectDefinition effect, int emitter, Vec3 at, Vec3 way, float scale, float length) {
        if (!(player.level() instanceof ServerLevel level)) return;
        EffectDefinition.Emitter e = effect.emitters().get(emitter);
        float lasts = e.burst() > 0 || e.paths().length > 0 ? 0 : length;
        for (float t = 0; t == 0 || t < lasts - 0.01f; t += STEP) {
            Effects.later(level, t, () -> {
                if (!player.hasDisconnected() && player.level() == level) puff(level, player, effect, emitter, at, way, scale);
            });
        }
    }

    private static void puff(ServerLevel level, ServerPlayer player, EffectDefinition effect, int emitter, Vec3 at, Vec3 way, float scale) {
        EffectDefinition.Emitter e = effect.emitters().get(emitter);
        ParticleOptions particle = choose(effect, emitter, e, scale, Effects.other().knows(player));
        // Those of the game hardly move, so they begin where ours are after a part of their life
        double later = (e.lifeLow() + e.lifeHigh()) / 2 * LATER, speed = (e.speedLow() + e.speedHigh()) / 2;
        double far = speed * (e.drag() > 0.01 ? (1 - Math.exp(-e.drag() * later)) / e.drag() : later) * scale, open = Math.toRadians(e.spread());
        if (e.more().upward()) way = new Vec3(0, 1, 0);
        Vec3 pos = at.add(way.scale(e.ahead() * scale + (e.flat() ? 0 : far * (1 + Math.cos(open)) / 2)));
        double wide = (e.area() * scale + far * Math.sin(Math.min(open, Math.PI / 2))) / 2, high = e.flat() ? 0.05 : wide;
        if (e.orbit() != null) wide = high = EffectDefinition.Emitter.at(e.orbit().radius(), 1, 0, LATER) * scale / 2;
        if (e.height() >= 0) {
            pos = pos.add(0, e.height() * scale / 2, 0);
            high = e.height() * scale / 3;
        }
        if (e.plain().equals("ring")) {
            double radius = EffectDefinition.Emitter.at(e.size(), 1, 0, 0.6f) * scale / 2;
            for (int i = 0; i < MOST; i++) {
                double angle = Math.PI * 2 * i / MOST;
                level.sendParticles(player, particle, false, false, pos.x + Math.cos(angle) * radius, pos.y, pos.z + Math.sin(angle) * radius, 1, 0, 0, 0, 0);
            }
            return;
        }
        int count = Math.clamp(e.burst() > 0 ? e.burst() : Math.round(e.rate() * STEP), 1, MOST);
        level.sendParticles(player, particle, false, false, pos.x, pos.y, pos.z, count, Math.min(wide, 4), Math.min(high, 4), Math.min(wide, 4), Math.min(speed * 0.01 * scale, 0.2));
    }

    /** {@code bedrock}: there the flames of the game hang still in the air, so what burns is dust in its own color. */
    static ParticleOptions choose(EffectDefinition effect, int emitter, EffectDefinition.Emitter e, float scale, boolean bedrock) {
        if (effect.has(Part.Blast.class) && emitter == 0) return scale >= 0.8f ? ParticleTypes.EXPLOSION_EMITTER : ParticleTypes.EXPLOSION;
        float[] c = new float[4];
        for (int k = 0; k < 4; k++) c[k] = Math.clamp(EffectDefinition.Emitter.at(e.color(), 4, k, LATER), 0f, 1f);
        boolean grey = Math.max(c[0], Math.max(c[1], c[2])) - Math.min(c[0], Math.min(c[1], c[2])) < 0.12f;
        switch (e.plain()) {
            case "flame" -> {
                if (bedrock) break;
                if (c[0] > c[2] + 0.1f) return ParticleTypes.FLAME;
                if (c[2] > c[0] + 0.1f) return ParticleTypes.SOUL_FIRE_FLAME;
            }
            case "smoke" -> {
                if (grey) return c[1] > 0.7f ? ParticleTypes.POOF : c[3] < 0.7f || c[1] > 0.3f ? ParticleTypes.CAMPFIRE_COSY_SMOKE : ParticleTypes.LARGE_SMOKE;
            }
            case "snow" -> {
                return ParticleTypes.SNOWFLAKE;
            }
            case "heart" -> {
                return ParticleTypes.HEART;
            }
            case "note" -> {
                return ParticleTypes.NOTE;
            }
            default -> {}
        }
        int rgb = Math.round(c[0] * 255f) << 16 | Math.round(c[1] * 255f) << 8 | Math.round(c[2] * 255f);
        float size = e.plain().equals("ring") ? 0.3f : EffectDefinition.Emitter.at(e.size(), 1, 0, LATER) * scale;
        return new DustParticleOptions(rgb, Math.clamp(size * DUST, 1f, 4f));
    }
}
