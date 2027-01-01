package mcforall.runtime.client;

import mcforall.runtime.fx.FogDefinition;
import mcforall.runtime.fx.FogZones;
import net.minecraft.client.Camera;
import net.minecraft.resources.Identifier;
import net.minecraft.util.Mth;
import net.minecraft.world.level.material.FogType;

/** The fog of the zone that this player is in. It fades in and out over the normal fog of the world. */
public final class Haze {
    private static FogDefinition target;
    private static float amount, red, green, blue, start, end, blend = 1;
    private static long last;

    /** The fog of the game for one frame, which it keeps in another way in every version. */
    public static final class Air {
        public float red, green, blue, start, end, edge, sky, clouds;   // edge: where the loaded world ends
    }

    private Haze() {}

    /** Null is clear air. */
    static void set(Identifier fog) {
        FogDefinition d = fog == null ? null : FogZones.get(fog);
        if (d != null) {
            if (amount <= 0) {
                red = d.red();
                green = d.green();
                blue = d.blue();
                start = d.start();
                end = d.end();
            }
            blend = Math.max(0.05f, d.blend());
        }
        target = d;
    }

    static void clear() {
        target = null;
        amount = 0;
    }

    /** 0 to 1, for the lab. */
    static float amount() {
        return amount;
    }

    public static void apply(Air fog, Camera camera) {
        long now = System.nanoTime();
        float step = Math.clamp((now - last) / 1e9f, 0f, 0.25f) / blend;
        last = now;
        amount = Math.clamp(amount + (target != null ? step : -step), 0f, 1f);
        if (amount <= 0) return;
        if (target != null) {                          // from one zone into another
            float w = Math.min(1f, step * 3);
            red += (target.red() - red) * w;
            green += (target.green() - green) * w;
            blue += (target.blue() - blue) * w;
            start += (target.start() - start) * w;
            end += (target.end() - end) * w;
        }
        if (camera.getFluidInCamera() != FogType.NONE) return;  // water and lava have thicker fog of their own
        float a = amount * amount * (3 - 2 * amount);
        // At night the sky gives no light to the fog either. The Nether and the End have no night: there the color is what somebody chose
        net.minecraft.client.multiplayer.ClientLevel level = net.minecraft.client.Minecraft.getInstance().level;
        float day = level != null && level.dimensionType().hasFixedTime() ? 1f : Math.clamp((fog.red * 0.3f + fog.green * 0.59f + fog.blue * 0.11f) / 0.7f, 0.16f, 1f);
        fog.red = Mth.lerp(a, fog.red, red * day);
        fog.green = Mth.lerp(a, fog.green, green * day);
        fog.blue = Mth.lerp(a, fog.blue, blue * day);
        reach(fog, start, end, a, blind());
        fog.sky = nearer(fog.sky, a);
        fog.clouds = nearer(fog.clouds, a);
    }

    /** Where it begins and ends when this much of a zone is there. It never begins behind its end: a world of few chunks ends before the fog of a wide zone begins. */
    static void reach(Air fog, float start, float end, float amount, boolean blind) {
        float clear = Math.min(fog.end, fog.edge);
        // Even steps to the eye. A zone that reaches further than the fog of the game clears the air, but not for who is blind
        float most = clear > end ? end : blind ? clear : Math.max(clear, Math.min(end, fog.edge));
        float far = clear * (float) Math.pow(most / Math.max(clear, 0.01f), amount);
        fog.start = Math.min(Mth.lerp(amount, Math.min(fog.start, far), start), far * 0.9f);
        fog.end = far;
    }

    private static boolean blind() {
        net.minecraft.client.player.LocalPlayer p = net.minecraft.client.Minecraft.getInstance().player;
        return p != null && (p.hasEffect(net.minecraft.world.effect.MobEffects.BLINDNESS) || p.hasEffect(net.minecraft.world.effect.MobEffects.DARKNESS));
    }

    private static float nearer(float far, float a) {
        return Math.min(far, far * (float) Math.pow(Math.max(end, 1) / Math.max(far, 1), a));
    }
}
