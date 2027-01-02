package mcforall.runtime.fx;

import com.google.gson.Gson;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import net.minecraft.resources.Identifier;

import java.util.List;
import java.util.Map;

/**
 * What an effect does besides its particles and sounds, as {@code mcforall/fx/parts.py} writes it: the names are the same there. Every part begins
 * {@code start} seconds after the effect. Distances are in blocks, times in seconds, colors 0xRRGGBB.
 */
public sealed interface Part {
    float start();

    /** Something on the screen of a player. {@code radius}: for whom, around the effect; 0 is only for the player whom it is about. */
    sealed interface Screen extends Part {
        float radius();
    }

    /** A screen part that is over after so many seconds. */
    sealed interface Timed extends Screen {
        float seconds();
    }

    /** Real light on the blocks around it. {@code ahead}: how far in front of the effect. */
    record Glow(float start, int level, float seconds, float ahead) implements Part {}

    record Blast(float start, float damage, float radius, float knockback, boolean blocks, boolean fire, boolean even, float lift) implements Part {}

    /**
     * Pieces of blocks that fly away. {@code size}: the smallest and the largest. {@code rough}: how uneven, 0 is a cube. {@code spin}: degrees per
     * second. {@code spread}: degrees around forward. {@code block}: which, or null for those around it. {@code dust}: also a sound and some dust
     * where one lands.
     */
    record Rubble(float start, int count, float[] size, float rough, float speed, float spin, float spread, float life, String block, Material material, boolean dust) implements Part {}

    /** Turns the surface into something else. {@code high}: how many blocks up and down. {@code seconds}: how long it takes to get to the edge. */
    record Land(float start, List<Change> becomes, float radius, float chance, float seconds, int high) implements Part {}

    /** {@code what}: a block, or a tag with #. "minecraft:air" is the place on top of the ground. */
    record Change(String what, List<String> into) {}

    record Material(float bounce, float friction, float density) {}

    /** Moves what is near. {@code way}: away, towards, around or along. {@code speed}: blocks per second in the middle. {@code seconds}: 0 is one blow. {@code lift}: blocks per second up. */
    record Force(float start, String way, float speed, float radius, float seconds, float lift, List<String> what) implements Part {}

    /** The lightning of the game itself, only the picture. */
    record Bolt(float start) implements Part {}

    record Shake(float start, float strength, float seconds, float radius, String way) implements Timed {
        private static final int PIECES = 20;
        private static final float MOVES = 0.2f, TURNS = 0.12f, ALONE = 1.6f;       // for Bedrock, for a strength of 1
        private static final float MOST = 0.7f;                                      // there, of all that shakes somebody at once

        /** How much is left of it after so many seconds, from 1 to 0. */
        public float left(float t) {
            float left = 1 - t / seconds;
            return left <= 0 ? 0 : left * left;
        }

        /** Bedrock only knows shakes that stay as strong and then stop. So there it comes in pieces, each weaker than the last. In ticks: how long one is. */
        public int piece() {
            return Math.max(2, (int) Math.ceil(seconds * 20 / PIECES));
        }

        /**
         * How strong that is for Bedrock, for the turns or the steps aside of its camera: there a strength of 1 throws the view about, and blows add up without an end. {@code busy}: what shakes this
         * player in that way already.
         */
        public float there(boolean turns, float hard, float busy) {
            if (way.equals(turns ? "move" : "turn")) return 0;
            float one = turns ? TURNS : MOVES, much = hard * one * (way.equals("both") ? 1 : ALONE);
            return Math.clamp(much, 0, Math.max(0, MOST * one / MOVES - busy));
        }

        /** How strong the piece is that begins after so many ticks: as {@link #left} is on average there. */
        public float part(int tick) {
            float a = Math.max(0, 1 - tick / 20f / seconds), b = Math.max(0, 1 - (tick + piece()) / 20f / seconds);
            return a - b < 1e-6f ? 0 : (a * a * a - b * b * b) / 3 / (a - b);
        }
    }

    /** The view lights up. */
    record Flash(float start, int color, float strength, float seconds, float radius) implements Timed {}

    /** The view goes to one color and comes back. */
    record Fade(float start, int color, float into, float hold, float out, float radius) implements Screen {}

    /** {@code at}, {@code look}: ahead, up and to the right of what it is about. */
    record Shot(double[] at, double[] look, float seconds, String ease, float hold) {}

    record Camera(float start, List<Shot> shots, float back, String around, boolean follow, float radius) implements Screen {
        public boolean ofViewer() {
            return around.equals("viewer");
        }

        /** Without the way back. */
        public float scene() {
            float t = 0;
            for (Shot s : shots) t += s.seconds() + s.hold();
            return t;
        }
    }

    /** {@code of}: third_person, third_person_front or first_person. */
    record View(float start, float seconds, float radius, String of) implements Timed {}

    record Lock(float start, float seconds, float radius, boolean look, boolean walk) implements Timed {}

    /** Nothing can hurt them. */
    record Safe(float start, float seconds, float radius) implements Timed {}

    record Hide(float start, float seconds, float radius, List<String> what) implements Timed {}

    record Haze(float start, float seconds, float radius, String fog) implements Timed {}

    record Sense(float start, float seconds, float radius, String what, float strength) implements Timed {}

    /** Words are a text, or one for each language. */
    record Title(float start, JsonElement text, JsonElement under, JsonElement bar, int color, float into, float hold, float out, float radius) implements Screen {}

    record Toast(float start, JsonElement title, JsonElement text, float radius) implements Screen {}

    Gson GSON = new Gson();
    Map<String, Class<? extends Part>> KINDS = Map.ofEntries(Map.entry("glow", Glow.class), Map.entry("blast", Blast.class), Map.entry("rubble", Rubble.class), Map.entry("land", Land.class), Map.entry("bolt", Bolt.class), Map.entry("force", Force.class),
            Map.entry("shake", Shake.class), Map.entry("flash", Flash.class), Map.entry("fade", Fade.class), Map.entry("camera", Camera.class), Map.entry("view", View.class),
            Map.entry("lock", Lock.class), Map.entry("safe", Safe.class), Map.entry("hide", Hide.class), Map.entry("haze", Haze.class), Map.entry("sense", Sense.class), Map.entry("title", Title.class), Map.entry("toast", Toast.class));

    static Part parse(JsonObject json) {
        Class<? extends Part> kind = KINDS.get(json.get("kind").getAsString());
        if (kind == null) throw new IllegalArgumentException("unknown part " + json.get("kind") + " of an effect: rebuild the mod, or install the matching MCForAll version");
        return GSON.fromJson(json, kind);
    }

    static Identifier id(String name) {
        return name == null ? null : Identifier.parse(name);
    }
}
