package mcforall.runtime;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import mcforall.runtime.rig.Animator;
import mcforall.runtime.rig.Rig;
import mcforall.runtime.rig.Lively;
import mcforall.runtime.rig.Sway;
import net.minecraft.resources.Identifier;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * One entity as written by {@code mcfa build} in {@code mcforall/entities/<name>.json}. {@code alive}: a creature, and not a thing such as a chair. {@code breaks}:
 * whether blows can take it apart. {@code seats}: locator names.
 * {@code moves}: clip index per way of moving (idle, walk, run, fly, hover). {@code reach}: how far its picture goes outside
 * its hitbox, in blocks. {@code glowing}: bones with light of their own. {@code flags}: entity flag names that control
 * bone visibility. {@code scenery}: nobody can hit, push or aim at it. {@code solid}: blocks that it fills, wide, high and
 * deep, or null. {@code visibleWhen}: bone name to flag condition ({@code "flag"} or {@code "!flag"}).
 * {@code life}: how it takes part in the world. {@code smallest, largest}: between which sizes one is made, 1 as the model is.
 * {@code heavy}: ticks that it needs to get up to speed on foot, or 0. {@code roams}: actions that leave its legs alone, so that it can walk on. {@code sway}: how its body answers to its real
 * movement, or null. {@code brisk}: blocks per second when it goes as fast as it can. {@code lively}: parts of it that move by themselves. {@code replaces}: the creature of the game that it
 * comes instead of, or null. {@code traits}: what follows from its behavior.
 */
public record EntityDefinition(Identifier id, float width, float height, boolean alive, boolean breaks, double health, double speed, List<String> seats,
                               int defaultClip, Map<String, Integer> moves, Animator.Look look, float reach,
                               Set<String> glowing, List<String> flags, Map<String, String> visibleWhen,
                               Rig rig, List<JsonObject> behavior, List<Part> parts, Identifier onDeath,
                               List<Take> hurts, List<Take> deaths, List<Attached> attached, int lightEvery, List<Fog> fogs,
                               boolean scenery, int[] solid, Life life, List<Variant> variants, float smallest, float largest, float flinch, float span, float tucked,
                               float heavy, Set<String> roams, Sway.Shape sway, float brisk, List<Lively.Shape> lively, Identifier replaces, Traits traits) {
    public static final int FORMAT = 16;

    /** What is asked about its behavior in every tick and for every picture, worked out once. {@code types}: of its behaviors. */
    private record Traits(Set<String> types, boolean leans, boolean turnsFreely, boolean hangs, boolean clickable, boolean floats, boolean carries, boolean returns, boolean sized) {
        static Traits of(List<JsonObject> behavior, float smallest, float largest) {
            Set<String> types = new HashSet<>();
            boolean leans = false, shaped = false, hangs = false, clickable = false, floats = false, carries = false, returns = false;
            for (JsonObject b : behavior) {
                String type = b.has("type") ? b.get("type").getAsString() : "";
                types.add(type);
                leans |= there(b, "tilt") && b.get("tilt").getAsDouble() > 0;
                shaped |= type.equals("mcforall:body") && there(b, "shape");
                hangs |= there(b, "hook");
                clickable |= b.has("event") && b.get("event").getAsString().equals("used") || type.equals("mcforall:talk") || type.equals("mcforall:trade");
                floats |= type.equals("mcforall:swim") && b.get("surface").getAsBoolean();
                carries |= b.has("carries") && b.get("carries").getAsBoolean();
                returns |= b.has("returns") && b.get("returns").getAsBoolean();
            }
            return new Traits(Set.copyOf(types), leans, leans || shaped, hangs, clickable, floats, carries, returns, smallest != 1 || largest != 1 || types.contains("mcforall:breed"));
        }

        private static boolean there(JsonObject b, String name) {
            return b.has(name) && !b.get(name).isJsonNull();
        }
    }

    /** One of the ways that it can look. The first is its own model, without a name. {@code weight}: how often it comes, against the others. {@code glowing}: as for the whole. */
    /** {@code looks}: the name of the files with its pictures when it shares those of another that looks the same, or null. */
    public record Variant(String name, float weight, Set<String> glowing, String looks) {
        /** The name of a file of this variant, without what comes behind it. */
        public String file(Identifier entity) {
            return name.isEmpty() ? entity.getPath() : entity.getPath() + "." + name;
        }

        /** {@code end}: ".png" or "_glow.png". */
        public Identifier picture(Identifier entity, String end) {
            return entity.withPath("textures/entity/" + (looks == null ? file(entity) : looks) + end);
        }
    }

    /** A hitbox that follows a bone. {@code x, y, z}: its middle in model pixels at rest. Sizes in blocks. */
    public record Part(String name, int bone, float x, float y, float z, float width, float height, float damage) {}

    /**
     * A light or effect that it always has on a locator. {@code effect}: or null. {@code when}: a flag, "!flag" or null. {@code ground}: it comes out of the ground there. {@code rises}: nobody said
     * which way that place looks, so what is lighter than air goes up.
     */
    public record Attached(String at, Identifier effect, int level, float flicker, String when, boolean ground, boolean rises, Lively.Stirs stirs) {}

    /** A ball of fog around it. */
    public record Fog(Identifier fog, float radius, String when) {}

    /** Whether a condition ("flag", "!flag" or null for always) holds for these flags. */
    public static boolean holds(String when, Set<String> flags) {
        return when == null || (when.startsWith("!") ? !flags.contains(when.substring(1)) : flags.contains(when));
    }

    public static EntityDefinition parse(JsonObject json) {
        int format = json.get("format").getAsInt();
        if (format != FORMAT) {
            throw new IllegalArgumentException("definition format " + format + " does not fit this runtime (" + FORMAT
                    + "): rebuild the mod, or install the matching MCForAll version");
        }
        Rig rig = Rig.parse(json.getAsJsonObject("rig"));
        Map<String, Integer> moves = new HashMap<>();
        json.getAsJsonObject("moves").entrySet().forEach(e -> moves.put(e.getKey(), rig.clip(e.getValue().getAsString())));
        JsonElement first = json.get("default_clip");
        List<JsonObject> behavior = behavior(json);
        float smallest = json.getAsJsonArray("sizes").get(0).getAsFloat(), largest = json.getAsJsonArray("sizes").get(1).getAsFloat();
        return new EntityDefinition(Identifier.parse(json.get("id").getAsString()), json.get("width").getAsFloat(),
                json.get("height").getAsFloat(), json.get("alive").getAsBoolean(), json.get("breaks").getAsBoolean(), json.get("health").getAsDouble(), json.get("speed").getAsDouble(),
                strings(json.getAsJsonArray("seats")), first == null || first.isJsonNull() ? -1 : rig.clip(first.getAsString()),
                Map.copyOf(moves), look(json.getAsJsonObject("look"), rig), json.get("reach").getAsFloat(),
                Set.copyOf(new HashSet<>(strings(json.getAsJsonArray("glowing")))),
                json.has("flags") ? strings(json.getAsJsonArray("flags")) : List.of(),
                stringMap(json.getAsJsonObject("visible_when")),
                rig, behavior, parts(json, rig),
                json.get("on_death").isJsonNull() ? null : Identifier.parse(json.get("on_death").getAsString()),
                takes(json, "hurt_clips", rig), takes(json, "death_clips", rig),
                attached(json), json.get("light_every").getAsInt(), fogs(json),
                json.get("scenery").getAsBoolean(), solid(json), Life.parse(json.getAsJsonObject("life")),
                variants(json), smallest, largest, json.has("flinch") ? json.get("flinch").getAsFloat() : 0,
                json.has("span") ? json.get("span").getAsFloat() : 0, json.has("tucked") ? json.get("tucked").getAsFloat() : 0, json.has("heavy") ? json.get("heavy").getAsFloat() : 0,
                json.has("roams") ? Set.copyOf(strings(json.getAsJsonArray("roams"))) : Set.of(),
                !json.has("sway") || json.get("sway").isJsonNull() ? null : Sway.Shape.parse(json.getAsJsonObject("sway")), json.get("brisk").getAsFloat(),
                json.getAsJsonArray("lively").asList().stream().map(l -> Lively.Shape.parse(l.getAsJsonObject())).toList(),
                json.has("replaces") ? Identifier.parse(json.get("replaces").getAsString()) : null, Traits.of(behavior, smallest, largest));
    }

    private static List<Variant> variants(JsonObject json) {
        List<Variant> out = new ArrayList<>();
        for (JsonElement e : json.getAsJsonArray("variants")) {
            JsonObject o = e.getAsJsonObject();
            out.add(new Variant(o.get("name").getAsString(), o.get("weight").getAsFloat(), Set.copyOf(new HashSet<>(strings(o.getAsJsonArray("glowing")))),
                    o.has("looks") ? o.get("looks").getAsString() : null));
        }
        return List.copyOf(out);
    }

    /** The number of a variant, or -1. */
    public int variant(String name) {
        for (int i = 0; i < variants.size(); i++) if (variants.get(i).name().equals(name)) return i;
        return -1;
    }

    /** Whether not all of them are equally large, or not all their lives. */
    public boolean sized() {
        return traits.sized;
    }

    /** Whether this bone should be drawn for the given set of active entity flags. */
    public boolean isBoneVisible(String boneName, Set<String> activeFlags) {
        String condition = visibleWhen.get(boneName);
        if (condition == null) return true;
        if (condition.startsWith("!")) return !activeFlags.contains(condition.substring(1));
        return activeFlags.contains(condition);
    }

    private static Map<String, String> stringMap(JsonObject json) {
        if (json == null || json.isEmpty()) return Map.of();
        Map<String, String> out = new HashMap<>();
        json.entrySet().forEach(e -> out.put(e.getKey(), e.getValue().getAsString()));
        return Map.copyOf(out);
    }

    private static String textOrNull(JsonObject o, String name) {
        return o.get(name).isJsonNull() ? null : o.get(name).getAsString();
    }

    private static List<Attached> attached(JsonObject json) {
        List<Attached> out = new ArrayList<>();
        for (JsonElement e : json.getAsJsonArray("attached")) {
            JsonObject o = e.getAsJsonObject();
            String effect = textOrNull(o, "effect");
            out.add(new Attached(o.get("at").getAsString(), effect == null ? null : Identifier.parse(effect), o.get("level").getAsInt(),
                    o.get("flicker").getAsFloat(), textOrNull(o, "when"), o.has("ground"), o.has("rises"), Lively.Stirs.parse(o)));
        }
        return List.copyOf(out);
    }

    private static List<Fog> fogs(JsonObject json) {
        List<Fog> out = new ArrayList<>();
        for (JsonElement e : json.getAsJsonArray("fogs")) {
            JsonObject o = e.getAsJsonObject();
            out.add(new Fog(Identifier.parse(o.get("fog").getAsString()), o.get("radius").getAsFloat(), textOrNull(o, "when")));
        }
        return List.copyOf(out);
    }

    private static int[] solid(JsonObject json) {
        if (json.get("solid").isJsonNull()) return null;
        JsonArray a = json.getAsJsonArray("solid");
        return new int[]{a.get(0).getAsInt(), a.get(1).getAsInt(), a.get(2).getAsInt()};
    }

    /** Whether the whole of it turns: the behavior body with a shape, or one that leans. */
    public boolean turnsFreely() {
        return traits.turnsFreely;
    }

    /** Whether it hangs on something, and swings: the behavior body with a hook. */
    public boolean hangs() {
        return traits.hangs;
    }

    /** Whether its body leans up and down in the water: the behavior swim with a tilt. */
    public boolean leans() {
        return traits.leans;
    }

    /** One of the clips for the same event. {@code ground}: how high it is in front, behind, left and right of the block that it was made for. */
    public record Take(int clip, float[] ground) {
        /** How little that looks like what is there. */
        double off(double[] there) {
            double off = 0;
            for (int i = 0; i < 4; i++) off += Math.abs(ground[i] - there[i]);
            return off;
        }
    }

    /** The clips that fit best on this ground. */
    static List<Take> fitting(List<Take> all, double[] there) {
        double least = all.stream().mapToDouble(t -> t.off(there)).min().orElse(0);
        return all.stream().filter(t -> t.off(there) < least + 1e-3).toList();
    }

    private static List<Take> takes(JsonObject json, String name, Rig rig) {
        List<Take> out = new ArrayList<>();
        for (JsonElement e : json.getAsJsonArray(name)) {
            JsonArray g = e.getAsJsonObject().getAsJsonArray("ground");
            out.add(new Take(rig.clip(e.getAsJsonObject().get("clip").getAsString()), new float[]{g.get(0).getAsFloat(), g.get(1).getAsFloat(), g.get(2).getAsFloat(), g.get(3).getAsFloat()}));
        }
        return List.copyOf(out);
    }

    private static List<JsonObject> behavior(JsonObject json) {
        List<JsonObject> out = new ArrayList<>();
        json.getAsJsonArray("behavior").forEach(e -> out.add(e.getAsJsonObject()));
        return List.copyOf(out);
    }

    private static List<Part> parts(JsonObject json, Rig rig) {
        List<Part> out = new ArrayList<>();
        for (JsonElement e : json.getAsJsonArray("parts")) {
            JsonObject p = e.getAsJsonObject();
            JsonArray c = p.getAsJsonArray("center");
            out.add(new Part(p.get("name").getAsString(), rig.bone(p.get("bone").getAsString()), c.get(0).getAsFloat(), c.get(1).getAsFloat(),
                    c.get(2).getAsFloat(), p.get("width").getAsFloat(), p.get("height").getAsFloat(), p.get("damage").getAsFloat()));
        }
        return List.copyOf(out);
    }

    private static Animator.Look look(JsonObject json, Rig rig) {
        JsonArray bones = json.getAsJsonArray("bones");
        int[] index = new int[bones.size()];
        float[] weight = new float[index.length];
        for (int i = 0; i < index.length; i++) {
            index[i] = rig.bone(bones.get(i).getAsJsonArray().get(0).getAsString());
            weight[i] = bones.get(i).getAsJsonArray().get(1).getAsFloat();
        }
        return new Animator.Look(index, weight, json.get("yaw").getAsFloat(), json.get("pitch").getAsFloat(), json.has("quick") ? json.get("quick").getAsFloat() : Animator.Look.QUICK);
    }

    private static List<String> strings(JsonArray a) {
        List<String> out = new ArrayList<>();
        a.forEach(e -> out.add(e.getAsString()));
        return List.copyOf(out);
    }

    /** Whether something happens when a player uses their hand on it. */
    public boolean clickable() {
        return traits.clickable;
    }

    /** It swims at the surface, so going up and down with the water is no swimming. */
    public boolean floats() {
        return traits.floats;
    }

    /** Whether it has a behavior of this type. */
    public boolean has(String type) {
        return traits.types.contains(type);
    }

    /** Whether who hits it sends it back. */
    public boolean returns() {
        return traits.returns;
    }

    /** Whether others can stand on it, although it moves. */
    public boolean carries() {
        return traits.carries;
    }

    public List<Rig.Clip> clips() {
        return rig.clips;
    }

    /** Index of a clip, or -1. */
    public int clip(String name) {
        return rig.clip(name);
    }

    /** Blocks per second from which it runs instead of walks: as many times faster than it walks as it is slower than it runs. 0 when it has no clip for that. */
    public double runsFrom() {
        Integer walk = moves.get("walk"), run = moves.get("run");
        if (run == null || run < 0) return 0;
        double fast = clips().get(run).speed(), slow = walk == null || walk < 0 ? 0 : clips().get(walk).speed();
        return slow > 0 ? Math.sqrt(slow * fast) : fast / 2;
    }

    /** Whether it has a clip of its own for this way of moving. */
    public boolean moves(String name) {
        return moves.containsKey(name);
    }

    /** Clip for a way of moving; without one of its own it looks like the nearest other. */
    public int move(String name) {
        Integer i = moves.get(name);
        if (i != null) return i;
        return switch (name) {
            case "fly" -> move("hover");
            case "narrow", "glide", "plunge" -> move("fly");
            case "hover" -> moves.containsKey("fly") ? moves.get("fly") : move("idle");
            case "walk" -> move("idle");
            case "run" -> move("walk");
            case "swim" -> moves.containsKey("float") ? moves.get("float") : move("walk");
            case "float" -> moves.containsKey("swim") ? moves.get("swim") : move("idle");
            default -> defaultClip;
        };
    }
}
