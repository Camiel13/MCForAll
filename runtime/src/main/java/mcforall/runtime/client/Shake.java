package mcforall.runtime.client;

import mcforall.runtime.fx.EffectDefinition;
import mcforall.runtime.fx.Effects;
import net.minecraft.client.Minecraft;
import net.minecraft.world.phys.Vec3;

import java.util.ArrayList;
import java.util.List;

/** Moves the camera after a blow. The player's own "damage tilt" setting makes it weaker, or turns it off. */
public final class Shake {
    private record Blow(EffectDefinition.Shake shake, float scale, Vec3 at, int since) {}

    private static final List<Blow> BLOWS = new ArrayList<>();

    private static int ticks;

    private Shake() {}

    static void tick() {
        ticks++;
    }

    static void start(EffectDefinition.Shake shake, float scale, Vec3 at) {
        BLOWS.add(new Blow(shake, scale, at, ticks));
    }

    /** Degrees to add to yaw and pitch for a camera at this place, or null. */
    public static float[] at(Vec3 camera, float partialTick) {
        if (BLOWS.isEmpty()) return null;
        float yaw = 0, pitch = 0, allowed = Minecraft.getInstance().options.damageTiltStrength().get().floatValue();
        float now = ticks + partialTick;
        BLOWS.removeIf(b -> now - b.since() > b.shake().seconds() * 20);
        for (Blow b : BLOWS) {
            float t = (now - b.since()) / 20f, left = 1 - t / b.shake().seconds();
            float strength = Effects.shake(b.shake(), b.scale(), camera.distanceTo(b.at())) * left * left * allowed * 3.2f;
            yaw += strength * (float) (Math.sin(t * 61) * 0.6 + Math.sin(t * 97 + 1) * 0.4);
            pitch += strength * (float) (Math.sin(t * 73 + 2) * 0.6 + Math.cos(t * 113) * 0.4);
        }
        return new float[]{yaw, pitch};
    }
}
