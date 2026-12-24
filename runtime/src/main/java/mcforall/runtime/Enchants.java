package mcforall.runtime;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;
import net.fabricmc.loader.api.FabricLoader;
import net.fabricmc.loader.api.ModContainer;
import net.minecraft.core.Holder;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.contents.TranslatableContents;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.entity.EquipmentSlot;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.enchantment.Enchantment;

import java.io.IOException;
import java.io.Reader;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

/** Enchantments of mods. The game reads what they are from data; here is what they do beyond that, and which items of ours take which. */
public final class Enchants {
    private record One(OwnItems.Kind kind, Set<Identifier> items) {}

    private static final Map<Identifier, One> ALL = new HashMap<>();

    private Enchants() {}

    static boolean none() {
        return ALL.isEmpty();
    }

    static Runnable read() {
        Map<Identifier, One> all = new HashMap<>();
        for (ModContainer mod : FabricLoader.getInstance().getAllMods()) {
            Path file = Live.find(mod, "mcforall/enchantments.json").orElse(null);
            if (file == null) continue;
            try (Reader in = Files.newBufferedReader(file)) {
                for (JsonElement e : JsonParser.parseReader(in).getAsJsonArray()) {
                    JsonObject o = e.getAsJsonObject();
                    List<OwnItems.Act> does = new ArrayList<>();
                    for (JsonElement a : o.getAsJsonArray("does")) does.add(OwnItems.act(does.size(), a.getAsJsonObject()));
                    Set<Identifier> items = new HashSet<>();
                    o.getAsJsonArray("items").forEach(i -> items.add(Identifier.parse(i.getAsString())));
                    Identifier id = Identifier.parse(o.get("id").getAsString());
                    all.put(id, new One(new OwnItems.Kind(id, "", null, false, 1, 1, 0, 0, false, null, 0, List.copyOf(does), null, false, null, false, null, false), items));
                }
            } catch (IOException | RuntimeException e) {
                throw new IllegalStateException("[MCForAll] cannot read the enchantments of " + mod.getMetadata().getId() + ": " + e.getMessage(), e);
            }
        }
        return () -> {
            ALL.clear();
            ALL.putAll(all);
        };
    }

    static void register() {
        if (Live.on() || ALL.values().stream().anyMatch(o -> o.kind().does().stream().anyMatch(a -> a.event().equals("held") || a.event().equals("worn"))))
            ServerTickEvents.END_SERVER_TICK.register(server -> server.getPlayerList().getPlayers().forEach(p -> {
                if (ALL.isEmpty() || p.isSpectator() || !p.isAlive()) return;
                all(p, "held", null);
                all(p, "worn", null);
            }));
    }

    /** Whether one of ours takes it: as that item of the game would, or because the enchantment names it. */
    public static boolean fits(Enchantment e, OwnItems.Kind k, boolean first) {
        if (k.enchants() != null) {
            ItemStack like = new ItemStack(BuiltInRegistries.ITEM.getValue(k.enchants()));
            if (first ? e.isPrimaryItem(like) : e.isSupportedItem(like)) return true;
        }
        if (ALL.isEmpty() || !(e.description().getContents() instanceof TranslatableContents name)) return false;
        for (Map.Entry<Identifier, One> x : ALL.entrySet())
            if (x.getValue().items().contains(k.id()) && name.getKey().equals("enchantment." + x.getKey().getNamespace() + "." + x.getKey().getPath())) return true;
        return false;
    }

    /** Whether it can be enchanted at all. */
    public static boolean takes(OwnItems.Kind k) {
        return k.enchants() != null || ALL.values().stream().anyMatch(o -> o.items().contains(k.id()));
    }

    /** Those of ours that do something, on this thing. */
    static List<OwnItems.Hold> on(ItemStack stack) {
        if (ALL.isEmpty() || stack.isEmpty()) return List.of();
        List<OwnItems.Hold> out = new ArrayList<>();
        for (var e : stack.getEnchantments().entrySet()) {
            One one = e.getKey().unwrapKey().map(key -> ALL.get(key.identifier())).orElse(null);
            if (one != null) out.add(new OwnItems.Hold(one.kind(), e.getIntValue()));
        }
        return out;
    }

    static void hit(LivingEntity victim, DamageSource source) {
        if (!OwnItems.busy && source.getDirectEntity() instanceof ServerPlayer p && source.getEntity() == p) all(p, "hit", victim);
    }

    /** Everything that somebody holds and wears, where it counts. */
    static void all(ServerPlayer p, String event, LivingEntity other) {
        if (ALL.isEmpty() || OwnItems.busy) return;
        for (EquipmentSlot slot : EquipmentSlot.values()) {
            ItemStack stack = p.getItemBySlot(slot);
            if (stack.isEmpty() || event.equals("held") && slot.isArmor() || event.equals("worn") && !slot.isArmor()) continue;
            for (var e : List.copyOf(stack.getEnchantments().entrySet())) {
                Holder<Enchantment> held = e.getKey();
                One one = held.unwrapKey().map(key -> ALL.get(key.identifier())).orElse(null);
                if (one == null || !held.value().matchingSlot(slot)) continue;
                boolean ticks = other == null;
                for (OwnItems.Act a : one.kind().does().stream().filter(a -> a.event().equals(event) && (!ticks || p.tickCount % a.every() == 0) && OwnItems.fits(p, a, other)).toList())
                    if (!stack.isEmpty()) OwnItems.go(p, stack, one.kind(), a, other, slot, 1, e.getIntValue());
            }
        }
    }
}
