package mcforall.runtime.fx;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import net.minecraft.resources.Identifier;

import java.util.ArrayList;
import java.util.List;

/**
 * One effect as written by {@code mcfa build} in {@code mcforall/effects/<name>.json}. Distances are in blocks and
 * times in seconds. {@code length}: how long streams go on when nothing else says so.
 */
public record EffectDefinition(Identifier id, Identifier sheet, float sheetWidth, float sheetHeight, float length,
                               List<Emitter> emitters, List<Cue> sounds, List<Part> parts) {
    public static final int FORMAT = 7;

    /** A sound at a second. */
    public record Cue(float at, Identifier sound, float volume, float pitch, float range) {}

    /** One piece of a line: its middle, the way it goes, and its length. */
    public static final int PIECE = 7;

    /**
     * One kind of particle. {@code sprite}: x, y, side, step and number of variants in the sheet. {@code length}: -1 goes
     * on as long as the effect. {@code size} and {@code color}: straight lines over its life, as time and values in a row.
     * {@code height}: -1 begins in a ball, else in a flat box. {@code attach}: stays with what it came out of.
     * {@code paths}: lines to choose from, {@link #PIECE} numbers for each piece. {@code soft}: how far before a
     * block or a creature it begins to fade, as a share of its size. {@code angle}: how far it is turned at first, in degrees, or NaN for
     * any way. {@code orbit}: it goes around, or null. {@code plain}: which kind of particle of the game comes closest, see {@link PlainParticles}.
     * {@code more}: what only some have.
     */
    public record Emitter(int[] sprite, boolean light, float rate, int burst, float start, float length, float spread,
                          float area, boolean flat, float ahead, float speedLow, float speedHigh, float drag, float gravity,
                          float lifeLow, float lifeHigh, float[] size, float[] color, float spin, String facing,
                          boolean collide, float inherit, float height, boolean attach, float[][] paths, float soft, float angle, Orbit orbit, String plain, More more) {
        /** How many times as long as it is wide it is, when it goes {@code speed} blocks per second. */
        public float aspect(float size, double speed) {
            return more.stretch == 0 || size < 1e-6f ? more.tall : (float) Math.min(TALLEST, more.tall + more.stretch * speed / size);
        }

        /** How wide it is at most, in blocks. */
        public float widest() {
            float most = 0;
            for (int i = 1; i < size.length; i += 2) most = Math.max(most, size[i]);
            return most;
        }

        /** Whether it can lie on water: soot, which covers what is under it and stays for a while, does not. */
        public boolean swims() {
            return light || lifeHigh < 3;
        }

        /** Whether it lies on the blocks. */
        public boolean marks() {
            return facing.equals("ground") || facing.equals("surface");
        }

        /** Whether it is one picture on the ground that stays where it is, so that it can be cut to the blocks there also for who only knows whole pictures. */
        public boolean lies() {
            return marks() && burst > 0 && burst <= 2 && area == 0 && height < 0 && speedHigh == 0 && orbit == null;
        }

        /** Value {@code k} of a curve with {@code width} values per key, at part {@code u} of a life. */
        public static float at(float[] curve, int width, int k, float u) {
            int step = width + 1, last = curve.length - step;
            if (u <= curve[0]) return curve[1 + k];
            for (int i = 0; i < last; i += step) {
                if (u <= curve[i + step]) {
                    float w = (u - curve[i]) / Math.max(curve[i + step] - curve[i], 1e-6f);
                    return curve[i + 1 + k] + (curve[i + step + 1 + k] - curve[i + 1 + k]) * w;
                }
            }
            return curve[last + 1 + k];
        }
    }

    /** The same as in mcforall/fx/effect.py. */
    public static final float TALLEST = 8;

    /**
     * {@code film}: pictures per second, -1 for once in its life, 0 for one that stays. {@code gone}: it ends where it hits something. {@code sway}: blocks and seconds, or null.
     * {@code stretch}: it is as much longer as it goes in so many seconds. {@code tall}: how many times as high as it is wide. {@code along}: the length of its lines, when those
     * go the way of the effect. {@code there}: it begins at the end of those. {@code upward}: it goes up, whatever way the effect goes. {@code trail}, {@code end}: what it leaves on its way and when it is over, or null.
     * {@code spots}: blocks ahead and to the right, for each of the marks that it is, or null; see {@link Spots}. {@code rises}: it goes up when what carries it does not say which way. {@code vary}: how much
     * smaller than the largest one of them can be, as a share of it. {@code runs}: a stain, that goes on over the edge of a block, see {@link Surface.Face#runs}.
     */
    public record More(float film, float bounce, boolean gone, float[] sway, float stretch, float tall, float along, boolean there, boolean upward, Emitter trail, Emitter end, float[] spots, boolean rises, float vary, boolean runs) {}

    /**
     * Goes around the place it came out of. {@code radius} and {@code rise} (along the axis): blocks over its life, as time and value in a row.
     * {@code turn}: degrees per second. {@code arms}: how many places it can begin, 0 for everywhere; those go around at {@code sweep}
     * degrees per second. {@code around}: "up", "forward" or "any".
     */
    public record Orbit(float[] radius, float[] rise, float turn, int arms, float sweep, String around) {}

    /** Only what one player can have alone: not what it does to the world. */
    public EffectDefinition personal() {
        return with(parts.stream().filter(p -> p instanceof Part.Screen).toList());
    }

    /** Only what can go on for ever: its particles and sounds, and what it moves. */
    public EffectDefinition quiet() {
        return with(parts.stream().filter(p -> p instanceof Part.Force).toList());
    }

    /** Only its particles. */
    public EffectDefinition bare() {
        return new EffectDefinition(id, sheet, sheetWidth, sheetHeight, length, emitters, List.of(), List.of());
    }

    private EffectDefinition with(List<Part> parts) {
        return new EffectDefinition(id, sheet, sheetWidth, sheetHeight, length, emitters, sounds, parts);
    }

    public boolean has(Class<? extends Part> kind) {
        return parts.stream().anyMatch(kind::isInstance);
    }

    /** Whether it has marks that lie ahead of it, so that it matters which way that is. */
    public boolean spotted() {
        return emitters.stream().anyMatch(e -> e.more.spots != null);
    }

    /** How far its lines go when nothing says how far, or 0 for an effect without lines that can be aimed. */
    public float reach() {
        float far = 0;
        for (Emitter e : emitters) far = Math.max(far, e.more.along);
        return far;
    }

    /** The level of its brightest light, or 0. */
    public int light() {
        return parts.stream().mapToInt(p -> p instanceof Part.Glow g ? g.level() : 0).max().orElse(0);
    }

    public static EffectDefinition parse(JsonObject json) {
        int format = json.get("format").getAsInt();
        if (format != FORMAT) {
            throw new IllegalArgumentException("effect format " + format + " does not fit this runtime (" + FORMAT
                    + "): rebuild the mod, or install the matching MCForAll version");
        }
        List<Emitter> emitters = new ArrayList<>();
        for (JsonElement e : json.getAsJsonArray("emitters")) emitters.add(emitter(e.getAsJsonObject()));
        float[] size = floats(json, "sheet_size");
        List<Part> parts = new ArrayList<>();
        for (JsonElement p : json.getAsJsonArray("parts")) parts.add(Part.parse(p.getAsJsonObject()));
        return new EffectDefinition(Identifier.parse(json.get("id").getAsString()), Identifier.parse(json.get("sheet").getAsString()), size[0], size[1],
                number(json, "length"), List.copyOf(emitters), cues(json.getAsJsonArray("sounds")), List.copyOf(parts));
    }

    private static Emitter emitter(JsonObject e) {
        if (e == null) return null;
        float[] sprite = floats(e, "sprite"), speed = floats(e, "speed"), life = floats(e, "life");
        int[] place = new int[sprite.length];
        for (int i = 0; i < place.length; i++) place[i] = (int) sprite[i];
        More more = new More(maybe(e, "film"), maybe(e, "bounce"), e.has("gone"), e.has("sway") ? floats(e, "sway") : null, maybe(e, "stretch"), 1 + maybe(e, "tall"), maybe(e, "along"),
                e.has("there"), e.has("up"), e.has("trail") ? emitter(e.getAsJsonObject("trail")) : null, e.has("end") ? emitter(e.getAsJsonObject("end")) : null,
                e.has("spots") ? floats(e, "spots") : null, e.has("rises"), maybe(e, "vary"), e.has("runs"));
        return new Emitter(place, e.get("light").getAsBoolean(), number(e, "rate"), (int) number(e, "burst"), number(e, "start"),
                e.get("length").isJsonNull() ? -1 : number(e, "length"), number(e, "spread"), number(e, "area"), e.get("flat").getAsBoolean(),
                number(e, "ahead"), speed[0], speed[1], number(e, "drag"), number(e, "gravity"), life[0], life[1], floats(e, "size"),
                floats(e, "color"), number(e, "spin"), e.get("facing").getAsString(), e.get("collide").getAsBoolean(), number(e, "inherit"),
                e.get("height").isJsonNull() ? -1 : number(e, "height"), e.get("attach").getAsBoolean(), paths(e.getAsJsonArray("paths")), number(e, "soft"),
                e.get("angle").isJsonNull() ? Float.NaN : number(e, "angle"), orbit(object(e, "orbit")), e.has("plain") ? e.get("plain").getAsString() : "dust", more);
    }

    private static float maybe(JsonObject json, String name) {
        return json.has(name) ? number(json, name) : 0;
    }

    private static Orbit orbit(JsonObject o) {
        return o == null ? null : new Orbit(floats(o, "radius"), floats(o, "rise"), number(o, "turn"), o.get("arms").getAsInt(), number(o, "sweep"), o.get("around").getAsString());
    }

    private static float[][] paths(JsonArray lines) {
        float[][] out = new float[lines.size()][];
        for (int i = 0; i < out.length; i++) {
            JsonArray a = lines.get(i).getAsJsonArray();
            out[i] = new float[a.size()];
            for (int k = 0; k < out[i].length; k++) out[i][k] = a.get(k).getAsFloat();
        }
        return out;
    }

    /** Sounds as [second, id, volume, pitch]. */
    public static List<Cue> cues(JsonArray list) {
        List<Cue> out = new ArrayList<>();
        for (JsonElement e : list) {
            JsonArray a = e.getAsJsonArray();
            out.add(new Cue(a.get(0).getAsFloat(), Identifier.parse(a.get(1).getAsString()), a.get(2).getAsFloat(), a.get(3).getAsFloat(), a.get(4).getAsFloat()));
        }
        return List.copyOf(out);
    }

    private static JsonObject object(JsonObject json, String name) {
        return json.get(name).isJsonNull() ? null : json.getAsJsonObject(name);
    }

    private static float number(JsonObject json, String name) {
        return json.get(name).getAsFloat();
    }

    private static float[] floats(JsonObject json, String name) {
        JsonArray a = json.getAsJsonArray(name);
        float[] out = new float[a.size()];
        for (int i = 0; i < out.length; i++) out[i] = a.get(i).getAsFloat();
        return out;
    }
}
