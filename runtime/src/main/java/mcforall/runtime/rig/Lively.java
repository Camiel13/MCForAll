package mcforall.runtime.rig;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import net.minecraft.util.Mth;
import org.joml.Matrix4f;
import org.joml.Quaternionf;
import org.joml.Vector3f;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;

/**
 * A part of a model that moves by itself, on top of every clip: it turns, floats, swings after what carries it, and gets livelier when something happens. Bedrock has the same formulas in its pack, see
 * {@code export/enlivening.py}, and the preview those of {@code model/lively.py}. A test keeps them equal.
 */
public final class Lively {
    private static final int STEPS = 2;
    private static final float RISES = 6, FALLS = 1.5f, BRIGHTER = 0.35f, MOST = 2.5f, FURTHEST = 50, SLOW = 0.77f;
    private static final float LEAP = 64;                  // pixels in one go: something put it elsewhere

    /** What livens something up: how many times as lively it is while that happens. {@code when}: the flag that it needs, "!flag", or null. */
    public record Stirs(Map<String, Float> by, String when) {
        public static final Stirs NONE = new Stirs(Map.of(), null);

        public static Stirs parse(JsonObject o) {
            Map<String, Float> by = new TreeMap<>();
            if (o.has("stirs")) o.getAsJsonObject("stirs").entrySet().forEach(e -> by.put(e.getKey(), e.getValue().getAsFloat()));
            return new Stirs(by, !o.has("when") || o.get("when").isJsonNull() ? null : o.get("when").getAsString());
        }

        /** {@code fast}: how fast it goes, 1 for as fast as it can. */
        public float wants(Set<String> flags, boolean alive, boolean hurt, boolean acts, float fast) {
            if (!alive || when != null && !holds(when, flags)) return 0;
            float out = 1;
            for (Map.Entry<String, Float> e : by.entrySet()) {
                float much = switch (e.getKey()) {
                    case "hurt" -> hurt ? 1 : 0;
                    case "attack" -> acts ? 1 : 0;
                    case "speed" -> Math.clamp(fast, 0f, 1f);
                    default -> holds(e.getKey(), flags) ? 1 : 0;
                };
                out += (e.getValue() - 1) * much;
            }
            return Math.max(0, out);
        }

        private static boolean holds(String flag, Set<String> flags) {
            return flag.startsWith("!") ? !flags.contains(flag.substring(1)) : flags.contains(flag);
        }
    }

    /** How lively it is after {@code dt} seconds: quickly up, and slowly calm again. */
    public static float stirred(float now, float wants, float dt) {
        return now + (wants - now) * Math.min(1, dt * (wants > now ? RISES : FALLS));
    }

    /**
     * What {@code mcfa build} wrote about it. {@code axis}: around what it turns, 0 to 2 for x to z. {@code bob, wobble, pulse}: how much and in how many seconds. {@code glows}: how much its light goes
     * along with the last. {@code lag}: seconds that it is behind, or 0. {@code room}: pixels that it can be behind at most.
     */
    public record Shape(String bone, int axis, float turn, float[] bob, float[] wobble, float[] pulse, float glows, float lag, float room, Stirs stirs, List<String> lights) {
        public static Shape parse(JsonObject o) {
            List<String> lights = new ArrayList<>();
            for (JsonElement e : o.getAsJsonArray("lights")) lights.add(e.getAsString());
            return new Shape(o.get("bone").getAsString(), o.get("axis").getAsInt(), o.get("turn").getAsFloat(), two(o, "bob"), two(o, "wobble"), two(o, "pulse"), o.get("glows").getAsFloat(),
                    o.get("lag").getAsFloat(), o.get("room").getAsFloat(), Stirs.parse(o), List.copyOf(lights));
        }

        private static float[] two(JsonObject o, String name) {
            JsonArray a = o.getAsJsonArray(name);
            return new float[]{a.get(0).getAsFloat(), a.get(1).getAsFloat()};
        }
    }

    private final Shape shape;
    private final int outer, inner, carrier;
    private final int[] lights;
    private final Vector3f pivot = new Vector3f();
    private final Vector3f behind = new Vector3f(), follows = new Vector3f(), askew = new Vector3f(), swings = new Vector3f();     // in the space of the body: pixels, and radians
    private final Quaternionf lay = new Quaternionf();
    private Vector3f was;
    private double wasX, wasY, wasZ, last = Double.NaN;
    private float wasYaw, livelier = 1, clock, angle;

    /** {@code phase}: seconds that it seems to have lived already, so that two beside each other do not move as one. */
    public Lively(Shape shape, Rig rig, float phase) {
        this.shape = shape;
        outer = rig.bone(shape.bone() + "_floats");
        inner = rig.bone(shape.bone() + "_turns");
        carrier = outer < 0 ? -1 : rig.bones.get(outer).parent();
        if (outer >= 0) pivot.set(rig.bones.get(outer).px(), rig.bones.get(outer).py(), rig.bones.get(outer).pz());
        lights = shape.lights().stream().mapToInt(rig.lights::indexOf).toArray();
        clock = phase;
        angle = shape.turn() == 0 ? 0 : phase * 137.5f % 360;
    }

    public Stirs stirs() {
        return shape.stirs();
    }

    /**
     * Go to a moment, and put it on top of the pose. {@code x, y, z}: where the feet are in the world, {@code yaw} how the body looks there, and {@code scale} how large it is. {@code wants}: how lively
     * it should be, see {@link Stirs#wants}.
     */
    public void move(Pose pose, double now, double x, double y, double z, float yaw, float scale, float wants) {
        if (outer < 0) return;
        float dt = Double.isNaN(last) ? 0 : (float) Math.clamp(now - last, 0.0, 0.1);
        Matrix4f m = carrier < 0 ? new Matrix4f() : pose.matrix(carrier);
        Quaternionf lies = m.getNormalizedRotation(new Quaternionf());
        Vector3f moved = new Vector3f(), turned = new Vector3f();
        if (shape.lag() > 0) {
            Vector3f here = m.transformPosition(new Vector3f(pivot));
            if (was != null && dt > 1e-4f) {
                // In the space of the model x is to its left, y up and z to its back; a body that turns to its right turns there around y
                float turn = Mth.wrapDegrees(yaw - wasYaw) * Mth.DEG_TO_RAD, cos = Mth.cos(yaw * Mth.DEG_TO_RAD), sin = Mth.sin(yaw * Mth.DEG_TO_RAD);
                double wx = x - wasX, wy = y - wasY, wz = z - wasZ;
                float all = 16 / Math.max(scale, 0.01f);
                moved.set(here).sub(was).add((float) (wx * cos + wz * sin) * all, (float) wy * all, (float) (wx * sin - wz * cos) * all).add(here.z * turn, 0, -here.x * turn);
                if (moved.lengthSquared() > LEAP * LEAP) moved.zero();
                moved.div(dt);
                turned.set(line(new Quaternionf(lies).mul(new Quaternionf(lay).conjugate()))).add(0, turn, 0).div(dt);
            }
            if (was == null || dt > 1e-4f) {
                was = here;
                lay.set(lies);
                wasX = x;
                wasY = y;
                wasZ = z;
                wasYaw = yaw;
            }
        }
        if (Double.isNaN(last) || dt > 1e-4f) last = Double.isNaN(last) ? now : Math.max(last, now);
        if (dt > 1e-4f) step(dt, moved, turned, wants);
        apply(pose, lies);
    }

    /** {@code moved, turned}: how fast what carries it goes, in pixels and radians per second. */
    public void step(float dt, Vector3f moved, Vector3f turned, float wants) {
        livelier = stirred(livelier, wants, dt);
        clock += dt * livelier;
        angle = (angle + dt * livelier * shape.turn()) % 360;
        if (shape.lag() <= 0) return;
        float pull = 1 / shape.lag(), h = dt / STEPS;
        for (int i = 0; i < STEPS; i++) {
            follow(behind, follows, moved, pull, h);
            follow(askew, swings, turned, pull, h);
        }
    }

    private static void follow(Vector3f off, Vector3f speed, Vector3f goes, float pull, float h) {
        speed.x += (-pull * pull * off.x - pull * speed.x) * h;
        speed.y += (-pull * pull * off.y - pull * speed.y) * h;
        speed.z += (-pull * pull * off.z - pull * speed.z) * h;
        off.x += (speed.x - goes.x) * h;
        off.y += (speed.y - goes.y) * h;
        off.z += (speed.z - goes.z) * h;
    }

    /** {@code lies}: how what carries it lies, in the space of the body. */
    public void apply(Pose pose, Quaternionf lies) {
        Quaternionf back = new Quaternionf(lies).conjugate();
        Vector3f away = back.transform(new Vector3f(behind)), off = back.transform(new Vector3f(askew)).mul(Mth.RAD_TO_DEG);
        int v = outer * Rig.CHANNELS;
        float[] turn = {-soft(off.x, FURTHEST), soft(off.y, FURTHEST), -soft(off.z, FURTHEST)};
        float tips = Mth.TWO_PI * clock / shape.wobble()[1];
        int a = shape.axis() == 0 ? 1 : 0, b = shape.axis() == 2 ? 1 : 2;
        turn[a] += shape.wobble()[0] * (float) Math.sin(tips);
        turn[b] += shape.wobble()[0] * (float) Math.sin(tips * SLOW + 1);
        pose.turn(outer, turn[0], turn[1], turn[2]);
        pose.values[v + 3] += soft(away.x, shape.room());
        pose.values[v + 4] += soft(away.y, shape.room()) + shape.bob()[0] * (float) Math.sin(Mth.TWO_PI * clock / shape.bob()[1]);
        pose.values[v + 5] += soft(away.z, shape.room());
        float beat = (float) Math.sin(Mth.TWO_PI * clock / shape.pulse()[1]);
        for (int k = 6; k < 9; k++) pose.values[v + k] *= 1 + shape.pulse()[0] * beat;
        if (inner >= 0) pose.values[inner * Rig.CHANNELS + shape.axis()] += angle;
        float shines = Math.clamp((1 + shape.glows() * beat) * (1 + BRIGHTER * (livelier - 1)), 0f, MOST);
        for (int l : lights) if (l >= 0) pose.lights[l] *= shines;
    }

    private static float soft(float v, float room) {
        return v / (1 + Math.abs(v) / room);
    }

    /** A turn as the line to turn around, as long as its angle. */
    private static Vector3f line(Quaternionf q) {
        if (q.w < 0) q.set(-q.x, -q.y, -q.z, -q.w);
        float size = (float) Math.sqrt(q.x * q.x + q.y * q.y + q.z * q.z);
        return new Vector3f(q.x, q.y, q.z).mul(size < 1e-6f ? 2 : 2 * (float) Math.atan2(size, q.w) / size);
    }
}
