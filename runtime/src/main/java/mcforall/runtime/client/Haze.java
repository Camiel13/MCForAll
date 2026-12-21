package mcforall.runtime.client;

import mcforall.runtime.fx.FogDefinition;
import mcforall.runtime.fx.FogZones;
import net.minecraft.client.Camera;
import net.minecraft.client.renderer.fog.FogData;
import net.minecraft.resources.Identifier;
import net.minecraft.util.Mth;
import net.minecraft.world.level.material.FogType;

/** The fog of the zone that this player is in. It fades in and out over the normal fog of the world. */
public final class Haze {
    private static FogDefinition target;
    private static float amount, red, green, blue, start, end, blend = 1;
    private static long last;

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

    public static void apply(FogData fog, Camera camera) {
        long now = System.nanoTime();
        float step = Mth.clamp((now - last) / 1e9f, 0f, 0.25f) / blend;
        last = now;
        amount = Mth.clamp(amount + (target != null ? step : -step), 0f, 1f);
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
        // At night the sky gives no light to the fog either
        float day = Mth.clamp((fog.color.x * 0.3f + fog.color.y * 0.59f + fog.color.z * 0.11f) / 0.7f, 0.16f, 1f);
        fog.color.set(Mth.lerp(a, fog.color.x, red * day), Mth.lerp(a, fog.color.y, green * day), Mth.lerp(a, fog.color.z, blue * day), fog.color.w);
        float clear = Math.min(fog.environmentalEnd, fog.renderDistanceEnd);
        float far = clear <= end ? clear : clear * (float) Math.pow(end / clear, a); // even steps to the eye
        fog.environmentalStart = Mth.lerp(a, Math.min(fog.environmentalStart, far), start);
        fog.environmentalEnd = far;
        fog.skyEnd = Math.min(fog.skyEnd, fog.skyEnd * (float) Math.pow(Math.max(end, 1) / Math.max(fog.skyEnd, 1), a));
        fog.cloudEnd = Math.min(fog.cloudEnd, fog.cloudEnd * (float) Math.pow(Math.max(end, 1) / Math.max(fog.cloudEnd, 1), a));
    }
}
