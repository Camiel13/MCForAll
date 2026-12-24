package mcforall.runtime.behavior;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import mcforall.runtime.McForAll;
import mcforall.runtime.OwnItems;
import net.minecraft.core.Registry;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.tags.TagKey;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/** Lists of names from Python: ids such as "minecraft:bone", and tags with "#". A name that this game does not have is told once. */
public final class Names {
    private static final Set<String> TOLD = new HashSet<>();

    private Names() {}

    /** What a list of items asks for. {@code own}: items of our mods, which are something else to the game. {@code empty}: also an empty hand. */
    public record Items(Set<Item> items, Set<Identifier> own, List<TagKey<Item>> tags, boolean empty) {
        public boolean none() {
            return items.isEmpty() && own.isEmpty() && tags.isEmpty() && !empty;
        }

        public boolean has(ItemStack stack) {
            if (stack.isEmpty()) return empty;
            OwnItems.Kind k = OwnItems.kind(stack);
            return k != null ? own.contains(k.id()) : items.contains(stack.getItem()) || tags.stream().anyMatch(stack::is);
        }
    }

    /** What a list of kinds of creatures asks for. */
    public record Kinds(Set<EntityType<?>> types, List<TagKey<EntityType<?>>> tags, boolean players) {
        public boolean none() {
            return types.isEmpty() && tags.isEmpty() && !players;
        }

        public boolean has(Entity e) {
            if (e instanceof Player) return players;
            return types.contains(e.getType()) || tags.stream().anyMatch(t -> e.getType().builtInRegistryHolder().is(t));
        }
    }

    public static Items items(JsonObject json, String key) {
        List<String> names = new ArrayList<>(json.has(key) && json.get(key).isJsonPrimitive() ? List.of(json.get(key).getAsString()) : strings(json, key));
        Set<Identifier> own = new HashSet<>();
        for (String n : names) if (!n.startsWith("#") && n.contains(":") && OwnItems.all().containsKey(Identifier.parse(n))) own.add(Identifier.parse(n));
        names.removeIf(n -> own.stream().anyMatch(id -> id.toString().equals(n)));
        return new Items(Set.copyOf(values(BuiltInRegistries.ITEM, names, "item")), Set.copyOf(own), tags(Registries.ITEM, names), names.contains("empty"));
    }

    public static Kinds kinds(JsonObject json, String key) {
        List<String> names = strings(json, key);
        return new Kinds(Set.copyOf(values(BuiltInRegistries.ENTITY_TYPE, names, "entity")), tags(Registries.ENTITY_TYPE, names), names.contains("players"));
    }

    /** One entry of a registry, or null when the game does not have it. */
    public static <T> T value(Registry<T> registry, Identifier id, String what) {
        if (registry.containsKey(id)) return registry.getValue(id);
        if (TOLD.add(what + id)) McForAll.LOGGER.error("[MCForAll] There is no {} {} in this game", what, id);
        return null;
    }

    private static <T> List<T> values(Registry<T> registry, List<String> names, String what) {
        List<T> out = new ArrayList<>();
        for (String n : names) {
            if (n.startsWith("#") || !n.contains(":")) continue;       // words such as "players" and "empty" have no namespace
            T value = value(registry, Identifier.parse(n), what);
            if (value != null) out.add(value);
        }
        return out;
    }

    private static <T> List<TagKey<T>> tags(ResourceKey<? extends Registry<T>> registry, List<String> names) {
        List<TagKey<T>> out = new ArrayList<>();
        for (String n : names) if (n.startsWith("#")) out.add(TagKey.create(registry, Identifier.parse(n.substring(1))));
        return List.copyOf(out);
    }

    public static List<String> strings(JsonObject json, String key) {
        JsonElement e = json.get(key);
        if (e == null || e.isJsonNull()) return List.of();
        List<String> out = new ArrayList<>();
        for (JsonElement x : (JsonArray) e) out.add(x.getAsString());
        return out;
    }
}
