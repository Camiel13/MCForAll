package mcforall.runtime;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.sounds.SoundEvent;
import net.minecraft.tags.TagKey;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.tags.FluidTags;
import net.minecraft.world.level.material.FluidState;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;

/**
 * How a creature takes part in the world. {@code title}: its name in English, for whoever has no translation.
 * {@code states}: flags that only its behavior uses. {@code attributes}: names such as "armor" with their value.
 * {@code takes}: what a blow counts for, per kind of damage: its id, or a tag with "#". {@code voice}, {@code wild}: or null.
 */
public record Life(String title, Voice voice, List<Drop> drops, int xp, Wild wild, Map<String, Double> attributes, Map<String, Double> takes,
                   List<String> states) {
    /** Its sounds; one that is null sounds as in vanilla, or not at all when {@code silent} names it: "hurt", "death" or "step". {@code every}: ticks between two calls, about. */
    public record Voice(SoundEvent ambient, SoundEvent hurt, SoundEvent death, SoundEvent step, List<String> silent, int every, float volume, float pitch) {}

    /** {@code looting}: how many more at most for every level of that enchantment. */
    public record Drop(Identifier item, int least, int most, float chance, int looting) {}

    /** Where it appears by itself. {@code biomes}: ids, or tags with "#". {@code light}: "any", "dark" or "bright". {@code water}, {@code lava}: in it, and not on land. {@code old}: also in land that was there before. */
    public record Wild(List<String> biomes, int weight, int least, int most, boolean monster, String light, int low, int high, boolean water, boolean lava, double chunks, boolean cave, boolean old) {
        /** In a liquid. */
        boolean wet() {
            return water || lava;
        }

        boolean in(FluidState f) {
            return f.is(lava ? FluidTags.LAVA : FluidTags.WATER);
        }
    }

    static Life parse(JsonObject o) {
        List<Drop> drops = new ArrayList<>();
        o.getAsJsonArray("drops").forEach(e -> drops.add(drop(e.getAsJsonArray())));
        return new Life(o.get("title").getAsString(), voice(o.get("voice")), List.copyOf(drops), o.get("xp").getAsInt(), wild(o.get("wild")),
                numbers(o.getAsJsonObject("attributes")), numbers(o.getAsJsonObject("takes")), strings(o.getAsJsonArray("states")));
    }

    /** What damage of this kind counts for: 1 is as usual, 0 is nothing. */
    double share(DamageSource source) {
        double out = 1;
        for (Map.Entry<String, Double> e : takes.entrySet()) {
            boolean is = e.getKey().startsWith("#") ? source.is(TagKey.create(Registries.DAMAGE_TYPE, Identifier.parse(e.getKey().substring(1))))
                    : source.is(ResourceKey.create(Registries.DAMAGE_TYPE, Identifier.parse(e.getKey())));
            if (is) out *= e.getValue();
        }
        return out;
    }

    private static Map<String, Double> numbers(JsonObject o) {
        Map<String, Double> out = new TreeMap<>();
        o.entrySet().forEach(e -> out.put(e.getKey(), e.getValue().getAsDouble()));
        return out;
    }

    /** An item, the least and the most, the chance, and how many more for looting. */
    public static Drop drop(JsonArray a) {
        return new Drop(Identifier.parse(a.get(0).getAsString()), a.get(1).getAsInt(), a.get(2).getAsInt(), a.get(3).getAsFloat(), a.get(4).getAsInt());
    }

    /** A sound as Python writes it: its id, and how many blocks it carries, or 0 for a sound of the game. */
    public static SoundEvent sound(JsonElement e) {
        if (e == null || e.isJsonNull() || e.isJsonPrimitive()) return null;
        JsonArray a = e.getAsJsonArray();
        Identifier id = Identifier.parse(a.get(0).getAsString());
        float far = a.get(1).getAsFloat();
        return far > 0 ? SoundEvent.createFixedRangeEvent(id, far) : SoundEvent.createVariableRangeEvent(id);
    }

    private static Voice voice(JsonElement e) {
        if (e.isJsonNull()) return null;
        JsonObject o = e.getAsJsonObject();
        return new Voice(sound(o.get("ambient")), sound(o.get("hurt")), sound(o.get("death")), sound(o.get("step")), silent(o),
                o.get("every").getAsInt(), o.get("volume").getAsFloat(), o.get("pitch").getAsFloat());
    }

    /** A mod from before 0.2 only says whether it has steps. */
    private static List<String> silent(JsonObject voice) {
        if (voice.has("silent")) return strings(voice.getAsJsonArray("silent"));
        return voice.get("quiet").getAsBoolean() ? List.of("step") : List.of();
    }

    private static Wild wild(JsonElement e) {
        if (e.isJsonNull()) return null;
        JsonObject o = e.getAsJsonObject();
        return new Wild(strings(o.getAsJsonArray("biomes")), o.get("weight").getAsInt(), o.get("least").getAsInt(), o.get("most").getAsInt(),
                o.get("monster").getAsBoolean(), o.get("light").getAsString(), o.get("low").getAsInt(), o.get("high").getAsInt(), o.get("water").getAsBoolean(), o.get("lava").getAsBoolean(),
                o.get("chunks").getAsDouble(), o.get("cave").getAsBoolean(), o.get("old").getAsBoolean());
    }

    private static List<String> strings(JsonArray a) {
        List<String> out = new ArrayList<>();
        a.forEach(e -> out.add(e.getAsString()));
        return List.copyOf(out);
    }
}
