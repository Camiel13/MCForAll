package mcforall.runtime.client;

import mcforall.runtime.fx.Part;
import net.minecraft.client.Minecraft;

import java.util.ArrayList;
import java.util.List;

/** Moves the camera after a blow. The player's own "damage tilt" setting makes it weaker, or turns it off. */
public final class Shake {
    private static final float DEGREES = 3.2f, BLOCKS = 0.16f;       // for a strength of 1

    private record Blow(Part.Shake shake, float strength, float since) {}

    private static final List<Blow> BLOWS = new ArrayList<>();

    private Shake() {}

    static void start(Part.Shake shake, float strength) {
        BLOWS.add(new Blow(shake, strength, Director.now()));
    }

    static void clear() {
        BLOWS.clear();
    }

    /** Degrees to add to yaw and pitch, and blocks to go up and aside, or null. */
    public static float[] now() {
        if (BLOWS.isEmpty()) return null;
        float yaw = 0, pitch = 0, up = 0, side = 0, allowed = Minecraft.getInstance().options.damageTiltStrength().get().floatValue(), now = Director.now();
        BLOWS.removeIf(b -> now - b.since() > b.shake().seconds());
        for (Blow b : BLOWS) {
            float t = now - b.since(), left = 1 - t / b.shake().seconds(), strength = b.strength() * left * left * allowed;
            float turn = b.shake().way().equals("move") ? 0 : strength * DEGREES, move = b.shake().way().equals("turn") ? 0 : strength * BLOCKS;
            yaw += turn * wave(t, 61, 97, 0);
            pitch += turn * wave(t, 73, 113, 2);
            up += move * wave(t, 67, 103, 4);
            side += move * wave(t, 59, 89, 5);
        }
        return new float[]{yaw, pitch, Math.clamp(up, -0.6f, 0.6f), Math.clamp(side, -0.6f, 0.6f)};
    }

    private static float wave(float t, float a, float b, float from) {
        return (float) (Math.sin(t * a + from) * 0.6 + Math.sin(t * b + from + 1) * 0.4);
    }
}
