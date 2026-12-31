package mcforall.runtime.rig;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;

import mcforall.runtime.fx.EffectDefinition;
import net.minecraft.resources.Identifier;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * The skeleton and clips of one entity, as {@code mcfa build} wrote them. Space and rotations are those of the model
 * file: pixels, +Y up, front at -Z. The same numbers drive the picture on the client and the hitboxes on the server.
 */
public final class Rig {
    public static final int ROTATION = 0, POSITION = 1, SCALE = 2, CHANNELS = 9;

    /** {@code parent}: index of the parent, always lower than its own, or -1. {@code light}: index in lights, or -1. */
    public record Bone(String name, int parent, float px, float py, float pz, float rx, float ry, float rz, int light) {}

    /** A point that moves with a bone. */
    public record Locator(int bone, float x, float y, float z, float[] looks) {}

    /** An effect that comes out of a locator from {@code start} to {@code end} seconds. */
    public record EffectCue(float start, float end, Identifier effect, String locator) {}

    /** Values are straight lines between keys: times[i] belongs to values[i * size ..]. */
    public record Track(int bone, int channel, float[] times, float[] values) {
        /** Write the value at time t into {@code out} from {@code at}. */
        void sample(float t, float[] out, int at) {
            int size = values.length / times.length, n = times.length;
            int i = 0;
            if (n > 8) {
                i = Arrays.binarySearch(times, t);
                i = Math.max(0, i >= 0 ? i : -i - 2);
            } else {
                while (i < n - 1 && times[i + 1] <= t) i++;
            }
            if (i >= n - 1 || t <= times[0]) {
                System.arraycopy(values, (t <= times[0] ? 0 : n - 1) * size, out, at, size);
                return;
            }
            float u = (t - times[i]) / (times[i + 1] - times[i]);
            for (int k = 0; k < size; k++) {
                float a = values[i * size + k];
                out[at + k] = a + (values[(i + 1) * size + k] - a) * u;
            }
        }
    }

    /** A gate that it goes through between two moments of a clip. {@code out}: it comes out of it, and only what is past it is drawn; else only what is not. */
    public record Gate(float start, float end, String locator, boolean out) {
        static Gate parse(JsonArray a) {
            return new Gate(a.get(0).getAsFloat(), a.get(1).getAsFloat(), a.get(2).getAsString(), a.get(3).getAsBoolean());
        }
    }

    /**
     * {@code loop}: "loop", "once" or "hold". {@code speed}: blocks per second at which its feet do not slide, 0 when it
     * does not depend on movement. {@code look}: how much the head still follows a target. {@code moves}: per bone,
     * whether this clip moves it. {@code marks}: named moments, such as "hit". {@code blend}: seconds
     * in which it goes over into what comes after it. {@code enter}: seconds in which it comes over what goes on under it, for an action. {@code gate}: or null.
     */
    public record Clip(String name, float length, String loop, float speed, float look, float blend, float enter, Track[] tracks, Track[] lights, boolean[] moves,
                       Map<String, Float> marks, List<EffectDefinition.Cue> sounds, List<EffectCue> effects, Gate gate) {
        public boolean loops() {
            return loop.equals("loop");
        }

        /** The time inside the clip after {@code t} seconds. */
        public float time(double t) {
            if (loops() && t > length) return (float) (t % length);
            return (float) Math.clamp(t, 0.0, length);
        }
    }

    private static final float[] AHEAD = {0, 0, -1};
    private static final String FADE = "_opacity";        // the light that says how much there is to see of the whole, 1 is solid. No bone has it

    public final List<Bone> bones;
    public final List<String> lights;
    private final int fade;                              // the index of that one, or -1
    public final Map<String, Locator> locators;
    public final List<Clip> clips;
    private final Map<String, Integer> index = new HashMap<>();

    private Rig(List<Bone> bones, List<String> lights, Map<String, Locator> locators, List<Clip> clips) {
        this.bones = List.copyOf(bones);
        this.lights = List.copyOf(lights);
        this.fade = this.lights.indexOf(FADE);
        this.locators = Map.copyOf(locators);
        this.clips = List.copyOf(clips);
        for (int i = 0; i < bones.size(); i++) index.put(bones.get(i).name(), i);
    }

    /** Index of a bone, or -1. */
    public int bone(String name) {
        return index.getOrDefault(name, -1);
    }

    /** Index of a clip, or -1. */
    public int clip(String name) {
        for (int i = 0; i < clips.size(); i++) {
            if (clips.get(i).name().equals(name)) return i;
        }
        return -1;
    }

    /** Whether it has a clip that lets it become see-through. */
    public boolean fades() {
        return fade >= 0;
    }

    /** How much there is to see of it in this pose, 0 to 1. */
    public float seen(Pose pose) {
        return fade < 0 ? 1 : Math.clamp(pose.lights[fade], 0f, 1f);
    }

    public static Rig parse(JsonObject json) {
        List<Bone> bones = new ArrayList<>();
        List<String> lights = new ArrayList<>();
        Map<String, Integer> index = new HashMap<>();
        for (JsonElement e : json.getAsJsonArray("bones")) {
            JsonArray b = e.getAsJsonArray();
            float[] p = floats(b.get(2)), r = floats(b.get(3));
            int light = -1;
            if (!b.get(4).isJsonNull()) {
                String name = b.get(4).getAsString();
                if (!lights.contains(name)) lights.add(name);
                light = lights.indexOf(name);
            }
            index.put(b.get(0).getAsString(), bones.size());
            bones.add(new Bone(b.get(0).getAsString(), b.get(1).getAsInt(), p[0], p[1], p[2], r[0], r[1], r[2], light));
        }
        Map<String, Locator> locators = new LinkedHashMap<>();
        for (Map.Entry<String, JsonElement> e : json.getAsJsonObject("locators").entrySet()) {
            JsonArray l = e.getValue().getAsJsonArray();
            float[] p = floats(l.get(1));
            locators.put(e.getKey(), new Locator(index.get(l.get(0).getAsString()), p[0], p[1], p[2], l.size() > 2 ? floats(l.get(2)) : AHEAD));
        }
        for (JsonElement e : json.getAsJsonArray("clips")) {
            if (e.getAsJsonObject().getAsJsonObject("lights").has(FADE) && !lights.contains(FADE)) lights.add(FADE);
        }
        List<Clip> clips = new ArrayList<>();
        for (JsonElement e : json.getAsJsonArray("clips")) {
            JsonObject c = e.getAsJsonObject();
            boolean[] moves = new boolean[bones.size()];
            List<Track> tracks = new ArrayList<>(), glow = new ArrayList<>();
            for (JsonElement t : c.getAsJsonArray("tracks")) {
                JsonArray a = t.getAsJsonArray();
                Track track = track(a.get(0).getAsInt(), a.get(1).getAsInt(), floats(a.get(2)), 3);
                moves[track.bone()] = true;
                tracks.add(track);
            }
            for (Map.Entry<String, JsonElement> l : c.getAsJsonObject("lights").entrySet()) {
                if (lights.contains(l.getKey())) glow.add(track(lights.indexOf(l.getKey()), 0, floats(l.getValue()), 1));
            }
            clips.add(new Clip(c.get("name").getAsString(), c.get("length").getAsFloat(), c.get("loop").getAsString(),
                    c.get("speed").getAsFloat(), c.get("look").getAsFloat(), c.has("blend") ? c.get("blend").getAsFloat() : Animator.BLEND, c.has("enter") ? c.get("enter").getAsFloat() : Animator.BLEND, tracks.toArray(Track[]::new), glow.toArray(Track[]::new), moves,
                    marks(c.getAsJsonObject("marks")), EffectDefinition.cues(c.getAsJsonArray("sounds")), effects(c.getAsJsonArray("effects")),
                    c.has("gate") ? Gate.parse(c.getAsJsonArray("gate")) : null));
        }
        return new Rig(bones, lights, locators, clips);
    }

    private static Map<String, Float> marks(JsonObject json) {
        Map<String, Float> out = new HashMap<>();
        json.entrySet().forEach(e -> out.put(e.getKey(), e.getValue().getAsFloat()));
        return Map.copyOf(out);
    }

    private static List<EffectCue> effects(JsonArray list) {
        List<EffectCue> out = new ArrayList<>();
        for (JsonElement e : list) {
            JsonArray a = e.getAsJsonArray();
            out.add(new EffectCue(a.get(0).getAsFloat(), a.get(1).getAsFloat(), Identifier.parse(a.get(2).getAsString()), a.get(3).getAsString()));
        }
        return List.copyOf(out);
    }

    private static Track track(int bone, int channel, float[] flat, int size) {
        int n = flat.length / (size + 1);
        float[] times = new float[n], values = new float[n * size];
        for (int i = 0; i < n; i++) {
            times[i] = flat[i * (size + 1)];
            System.arraycopy(flat, i * (size + 1) + 1, values, i * size, size);
        }
        return new Track(bone, channel, times, values);
    }

    private static float[] floats(JsonElement e) {
        JsonArray a = e.getAsJsonArray();
        float[] out = new float[a.size()];
        for (int i = 0; i < out.length; i++) out[i] = a.get(i).getAsFloat();
        return out;
    }
}
