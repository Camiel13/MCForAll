package mcforall.runtime.rig;

import com.google.gson.JsonElement;
import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import net.minecraft.util.Mth;
import net.minecraft.world.phys.Vec3;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/**
 * How a body answers to the way that it really moves, on top of every clip: it leans into a bend, tips when it gets going, halts, climbs or dives, gives way when it lands, and what hangs on it
 * swings after it. Bedrock has the same formulas in its pack, see {@code export/swaying.py}, and a test keeps them equal.
 */
public final class Sway {
    private static final float STEP = 1 / 40f;             // seconds: the longest that a spring goes in one go

    /**
     * What {@code mcfa build} wrote about it. {@code lean, bank}: the furthest that it leans on the ground and in the air, in degrees. {@code climb}: share of the way up or down that it follows. {@code
     * nod}: degrees that it tips when it gets going or halts. {@code soft}: how quickly, per second. {@code spring, damp, late}: how what hangs on it swings, and its end after that. {@code kick,
     * press, pressDamp}: how much it gives way when it lands. {@code beat}: how much faster its wings go when it climbs or gets going. {@code middle}: around what it leans, in blocks above its feet. {@code
     * calm}: actions that move what hangs on it themselves. {@code aims}: actions in which the whole of it points where it flies, such as a dive.
     */
    public record Shape(float lean, float bank, float climb, float nod, float soft, float spring, float damp, float late, float kick, float press, float pressDamp, float beat, float middle,
                        List<Hangs> bones, Set<String> calm, Set<String> aims) {
        public static Shape parse(JsonObject o) {
            List<Hangs> bones = new ArrayList<>();
            for (JsonElement e : o.getAsJsonArray("bones")) {
                JsonArray a = e.getAsJsonArray();
                bones.add(new Hangs(a.get(0).getAsString(), a.get(1).getAsFloat(), a.get(2).getAsFloat(), a.get(3).getAsFloat(), a.get(4).getAsFloat(), a.size() > 5 ? a.get(5).getAsFloat() : 1));
            }
            Set<String> calm = new HashSet<>(), aims = new HashSet<>();
            for (JsonElement e : o.getAsJsonArray("calm")) calm.add(e.getAsString());
            if (o.has("aims")) for (JsonElement e : o.getAsJsonArray("aims")) aims.add(e.getAsString());
            return new Shape(f(o, "lean"), f(o, "bank"), f(o, "climb"), f(o, "nod"), f(o, "soft"), f(o, "spring"), f(o, "damp"), f(o, "late"), f(o, "kick"), f(o, "press"), f(o, "press_damp"),
                    f(o, "beat"), f(o, "middle"), List.copyOf(bones), Set.copyOf(calm), Set.copyOf(aims));
        }

        private static float f(JsonObject o, String name) {
            return o.get(name).getAsFloat();
        }
    }

    /**
     * A bone that swings. {@code late}: 0 for the first of its chain to 1 for the last. {@code x, y, z}: the way that the chain points, times the share of this bone. {@code up}: how much of the way up and
     * down it follows: 1 stays behind, as a tail, and below 0 it goes ahead, as a neck.
     */
    public record Hangs(String name, float late, float x, float y, float z, float up) {}

    private final Shape shape;
    private final int[] bones;
    private final float[] at = new float[3], speed = new float[3], after = new float[3];
    private double last = Double.NaN;
    private float turn, slow, gains, fell, roll, rolling, pitch, pitching, press, pressing, calm = 1, keen;

    public Sway(Shape shape, Rig rig) {
        this.shape = shape;
        bones = shape.bones().stream().mapToInt(b -> rig.bone(b.name())).toArray();
    }

    /**
     * Go to a moment. {@code turning}: degrees per second to its right. {@code fast, up}: blocks per second along the ground and up. {@code quiet}: whether an action moves what hangs on it.
     * {@code aims}: whether it is in one that points where it flies.
     */
    public void update(double now, float turning, double fast, double up, boolean air, boolean quiet, boolean aims) {
        float dt = Double.isNaN(last) ? 0 : (float) Math.clamp(now - last, 0.0, 0.1);
        last = Double.isNaN(last) ? now : Math.max(now, last);
        if (!(fast < 40)) fast = 0;                        // something put it elsewhere
        float v = (float) fast, w = (float) Math.clamp(up, -30.0, 30.0);
        turn += (Math.clamp(turning, -400f, 400f) - turn) * Math.min(1, dt * 10);
        slow += (v - slow) * Math.min(1, dt * 4);
        gains += ((air ? Math.clamp((v - slow) * 1.5f, 0f, 12f) : 0) - gains) * Math.min(1, dt * 8);
        float most = air ? shape.bank() : shape.lean(), leans = Math.clamp(turn * v * 0.038f, -most, most);
        float tips = air && shape.climb() > 0 ? Math.clamp((float) Math.toDegrees(Math.atan2(w, v + 4)) * shape.climb() * Math.min(1, v / 4), -35f, 25f)
                : Math.clamp((v - slow) * 1.6f, -shape.nod(), shape.nod());
        keen += ((aims && air ? 1 : 0) - keen) * Math.min(1, dt * 4);
        if (keen > 0.01f && air) {                         // the faster the more, or it falls over in one tick where it hangs still between going up and down; and it fades when its clip is over
            float goes = (float) Math.toDegrees(Math.atan2(w, Math.max(v, 0.1f)));
            tips += (Math.clamp(goes, -88f, 50f) - tips) * keen * Math.clamp(((float) Math.sqrt(v * v + w * w) - 1) / 9, 0f, 1f);
        }
        // Without a jerk: slowly at first, and it does not go past it
        float quick = shape.soft() * 2, less = (float) Math.exp(-quick * dt), off = roll - leans, more = (rolling + quick * off) * dt;
        rolling = (rolling - quick * more) * less;
        roll = leans + (off + more) * less;
        quick = shape.soft() * (2 + 1.4f * keen);                                          // quicker into a dive, and as quick flat again on the ground
        less = (float) Math.exp(-quick * dt);
        off = pitch - tips;
        more = (pitching + quick * off) * dt;
        pitching = (pitching - quick * more) * less;
        pitch = tips + (off + more) * less;
        if (dt > 0) {
            if (!air && fell < -1) pressing += Math.min(-fell, 14) * shape.kick();
            fell = air ? w : 0;
        }
        calm += ((quiet ? 0 : 1) - calm) * Math.min(1, dt * 9);
        float[] to = {Math.clamp(turn * -0.3f, -45f, 45f), Math.clamp(w * -4, air ? -20f : -8f, 30f), Math.clamp(v * 3, 0f, 40f)};
        int steps = Mth.ceil(dt / STEP - 1e-3f);
        for (int s = 0; s < steps; s++) {
            float h = dt / steps;
            for (int k = 0; k < 3; k++) {
                speed[k] += ((to[k] - at[k]) * shape.spring() - speed[k] * shape.damp()) * h;
                at[k] += speed[k] * h;
                after[k] += (at[k] - after[k]) * Math.min(1, h * shape.late());
            }
            pressing -= (press * shape.press() + pressing * shape.pressDamp()) * h;
            press += pressing * h;
        }
    }

    /** Swing what hangs on it, on top of the pose. */
    void apply(Pose pose) {
        for (int i = 0; i < bones.length; i++) {
            if (bones[i] < 0) continue;
            Hangs b = shape.bones().get(i);
            float x = to(0, b.late()), y = to(1, b.late()) * b.up(), z = to(2, b.late());
            pose.turn(bones[i], (b.z() * y - b.y() * z) * calm, (b.z() * x - b.x() * z) * calm, (-b.x() * y - 0.5f * b.y() * x) * calm);
        }
    }

    private float to(int k, float late) {
        return at[k] + (after[k] - at[k]) * late;
    }

    public boolean calms(Rig.Clip clip) {
        return clip != null && shape.calm().contains(clip.name());
    }

    public boolean aims(Rig.Clip clip) {
        return clip != null && shape.aims().contains(clip.name());
    }

    /** How much faster than usual its wings go now: they work for height, and for speed. */
    public double beat() {
        return shape.beat() <= 0 ? 1 : Math.clamp(1 + (fell + gains) * shape.beat(), 0.7, 1.6);
    }

    /** Degrees that the whole of it leans to its right. */
    public float roll() {
        return roll;
    }

    /** Degrees that its nose is up. */
    public float pitch() {
        return pitch;
    }

    /** How much lower it is than usual, as a share: it gets as much wider. */
    public float press() {
        return Math.clamp(press, -0.04f, 0.12f);
    }

    /** In blocks above its feet: around what it leans, now that it is so much lower. */
    public float middle() {
        return shape.middle() * (1 - press());
    }

    /** From its own space (x to its left, y up, z forward) as if it did not lean, to where that is now. */
    public Vec3 place(Vec3 p) {
        double lower = 1 - press(), wider = 1 + press() / 2, x = p.x * wider, y = p.y * lower - middle(), z = p.z * wider;
        double a = Math.toRadians(roll), b = Math.toRadians(pitch), c = Math.cos(a), s = Math.sin(a), up = y * Math.cos(b) + z * Math.sin(b);
        return new Vec3(x * c - up * s, x * s + up * c + middle(), z * Math.cos(b) - y * Math.sin(b));
    }
}
