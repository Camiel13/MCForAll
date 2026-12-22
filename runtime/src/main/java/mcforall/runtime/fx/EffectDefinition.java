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
                               List<Emitter> emitters, List<Cue> sounds, Glow glow, Shake shake, Blast blast,
                               Flash flash, Rubble rubble, boolean bolt) {
    public static final int FORMAT = 5;

    /** A sound at a second. */
    public record Cue(float at, Identifier sound, float volume, float pitch, float range) {}

    /** Real light on the blocks around it. {@code ahead}: how far in front of the effect. */
    public record Glow(int level, float seconds, float ahead) {}

    public record Shake(float strength, float seconds, float radius) {}

    public record Blast(float damage, float radius, float knockback, boolean blocks, boolean fire) {}

    /** The view lights up. {@code color}: 0xRRGGBB. */
    public record Flash(int color, float strength, float seconds, float radius) {}

    /**
     * Pieces of blocks that fly away. {@code size}: in blocks, the smallest and the largest. {@code rough}: how uneven, 0 is
     * a cube. {@code speed}: blocks per second. {@code spin}: degrees per second. {@code spread}: degrees around forward.
     * {@code block}: which, or null for those around it. {@code dust}: also a sound and some dust where one lands.
     */
    public record Rubble(int count, float sizeLow, float sizeHigh, float rough, float speed, float spin, float spread, float life,
                         Identifier block, float bounce, float friction, float density, boolean dust) {}

    /** One piece of a line: its middle, the way it goes, and its length. */
    public static final int PIECE = 7;

    /**
     * One kind of particle. {@code sprite}: x, y, side, step and number of variants in the sheet. {@code length}: -1 goes
     * on as long as the effect. {@code size} and {@code color}: straight lines over its life, as time and values in a row.
     * {@code height}: -1 begins in a ball, else in a flat box. {@code attach}: stays with what it came out of.
     * {@code paths}: lines to choose from, {@link #PIECE} numbers for each piece. {@code soft}: how far before a
     * block or a creature it begins to fade, as a share of its size. {@code angle}: how far it is turned at first, in degrees, or NaN for
     * any way. {@code orbit}: it goes around, or null. {@code plain}: which kind of particle of the game comes closest, see {@link PlainParticles}.
     */
    public record Emitter(int[] sprite, boolean light, float rate, int burst, float start, float length, float spread,
                          float area, boolean flat, float ahead, float speedLow, float speedHigh, float drag, float gravity,
                          float lifeLow, float lifeHigh, float[] size, float[] color, float spin, String facing,
                          boolean collide, float inherit, float height, boolean attach, float[][] paths, float soft, float angle, Orbit orbit, String plain) {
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

    /**
     * Goes around the place it came out of. {@code radius} and {@code rise} (along the axis): blocks over its life, as time and value in a row.
     * {@code turn}: degrees per second. {@code arms}: how many places it can begin, 0 for everywhere; those go around at {@code sweep}
     * degrees per second. {@code around}: "up", "forward" or "any".
     */
    public record Orbit(float[] radius, float[] rise, float turn, int arms, float sweep, String around) {}

    /** Only what one player can have alone: not what it does to the world. */
    public EffectDefinition personal() {
        return new EffectDefinition(id, sheet, sheetWidth, sheetHeight, length, emitters, sounds, null, shake, null, flash, null, false);
    }

    /** Only what can go on for ever: its particles and sounds. */
    public EffectDefinition quiet() {
        return new EffectDefinition(id, sheet, sheetWidth, sheetHeight, length, emitters, sounds, null, null, null, null, null, false);
    }

    public static EffectDefinition parse(JsonObject json) {
        int format = json.get("format").getAsInt();
        if (format != FORMAT) {
            throw new IllegalArgumentException("effect format " + format + " does not fit this runtime (" + FORMAT
                    + "): rebuild the mod, or install the matching MCForAll version");
        }
        List<Emitter> emitters = new ArrayList<>();
        for (JsonElement element : json.getAsJsonArray("emitters")) {
            JsonObject e = element.getAsJsonObject();
            float[] sprite = floats(e, "sprite"), speed = floats(e, "speed"), life = floats(e, "life");
            int[] place = new int[sprite.length];
            for (int i = 0; i < place.length; i++) place[i] = (int) sprite[i];
            emitters.add(new Emitter(place, e.get("light").getAsBoolean(), number(e, "rate"), (int) number(e, "burst"), number(e, "start"),
                    e.get("length").isJsonNull() ? -1 : number(e, "length"), number(e, "spread"), number(e, "area"), e.get("flat").getAsBoolean(),
                    number(e, "ahead"), speed[0], speed[1], number(e, "drag"), number(e, "gravity"), life[0], life[1], floats(e, "size"),
                    floats(e, "color"), number(e, "spin"), e.get("facing").getAsString(), e.get("collide").getAsBoolean(), number(e, "inherit"),
                    e.get("height").isJsonNull() ? -1 : number(e, "height"), e.get("attach").getAsBoolean(), paths(e.getAsJsonArray("paths")), number(e, "soft"),
                    e.get("angle").isJsonNull() ? Float.NaN : number(e, "angle"), orbit(object(e, "orbit")), e.has("plain") ? e.get("plain").getAsString() : "dust"));
        }
        float[] size = floats(json, "sheet_size");
        JsonObject blast = object(json, "blast");
        float[] glow = json.get("glow").isJsonNull() ? null : floats(json, "glow"), shake = json.get("shake").isJsonNull() ? null : floats(json, "shake");
        return new EffectDefinition(Identifier.parse(json.get("id").getAsString()), Identifier.parse(json.get("sheet").getAsString()), size[0], size[1],
                number(json, "length"), List.copyOf(emitters), cues(json.getAsJsonArray("sounds")),
                glow == null ? null : new Glow((int) glow[0], glow[1], glow[2]), shake == null ? null : new Shake(shake[0], shake[1], shake[2]),
                blast == null ? null : new Blast(number(blast, "damage"), number(blast, "radius"), number(blast, "knockback"),
                        blast.get("blocks").getAsBoolean(), blast.get("fire").getAsBoolean()),
                flash(json), rubble(object(json, "rubble")), json.get("bolt").getAsBoolean());
    }

    private static Orbit orbit(JsonObject o) {
        return o == null ? null : new Orbit(floats(o, "radius"), floats(o, "rise"), number(o, "turn"), o.get("arms").getAsInt(), number(o, "sweep"), o.get("around").getAsString());
    }

    private static Flash flash(JsonObject json) {
        if (json.get("flash").isJsonNull()) return null;
        float[] f = floats(json, "flash");
        return new Flash(Math.round(f[0] * 255) << 16 | Math.round(f[1] * 255) << 8 | Math.round(f[2] * 255), f[3], f[4], f[5]);
    }

    private static Rubble rubble(JsonObject r) {
        if (r == null) return null;
        JsonElement block = r.get("block");
        float[] size = floats(r, "size");
        return new Rubble(r.get("count").getAsInt(), size[0], size[1], number(r, "rough"), number(r, "speed"), number(r, "spin"), number(r, "spread"),
                number(r, "life"), block.isJsonNull() ? null : Identifier.parse(block.getAsString()), number(r, "bounce"), number(r, "friction"),
                number(r, "density"), r.get("dust").getAsBoolean());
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
