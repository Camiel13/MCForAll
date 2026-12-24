package mcforall.runtime;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.mojang.serialization.JsonOps;
import net.fabricmc.fabric.api.loot.v3.LootTableEvents;
import net.fabricmc.loader.api.FabricLoader;
import net.fabricmc.loader.api.ModContainer;
import net.minecraft.core.HolderLookup;
import net.minecraft.world.level.storage.loot.LootPool;
import net.minecraft.world.level.storage.loot.LootTable;
import net.minecraft.world.level.storage.loot.entries.NestedLootTable;

import java.io.Reader;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/** What a mod adds to the loot of the game: chests, creatures, blocks, fishing. The tables of the game stay as they are, also when a data pack or another mod changes them, and ours comes beside or instead of it. */
public final class Loot {
    private static final int WHOLE = 10_000;

    /** {@code instead}: how often of {@link #WHOLE} it comes in the place of what the game has, or 0 for beside it. */
    private record Added(JsonElement table, int instead) {}

    private static Map<String, List<Added>> all = Map.of();

    private Loot() {}

    static Runnable read() {
        Map<String, List<Added>> out = new HashMap<>();
        for (ModContainer mod : FabricLoader.getInstance().getAllMods()) {
            Path file = Live.find(mod, "mcforall/loot.json").orElse(null);
            if (file == null) continue;
            try (Reader in = Files.newBufferedReader(file)) {
                for (JsonElement e : JsonParser.parseReader(in).getAsJsonArray()) {
                    JsonObject o = e.getAsJsonObject();
                    for (JsonElement place : o.getAsJsonArray("in")) {
                        out.computeIfAbsent(place.getAsString(), k -> new ArrayList<>()).add(new Added(o.get("table"), Math.round(o.get("instead").getAsFloat() * WHOLE)));
                    }
                }
            } catch (Exception e) {
                throw new IllegalStateException("Cannot read the MCForAll loot of mod " + mod.getMetadata().getId(), e);
            }
        }
        return () -> all = out;
    }

    static void register() {
        read().run();
        if (all.isEmpty() && !Live.on()) return;
        LootTableEvents.REPLACE.register((key, table, source, registries) -> {
            LootTable now = table;
            for (Added a : all.getOrDefault(key.identifier().toString(), List.of())) {
                if (a.instead == 0) continue;
                LootPool.Builder either = LootPool.lootPool().add(NestedLootTable.inlineLootTable(of(a, registries)).setWeight(a.instead));
                if (a.instead < WHOLE) either.add(NestedLootTable.inlineLootTable(now).setWeight(WHOLE - a.instead));
                now = LootTable.lootTable().setParamSet(table.getParamSet()).withPool(either).build();
            }
            return now == table ? null : now;
        });
        LootTableEvents.MODIFY.register((key, table, source, registries) -> {
            for (Added a : all.getOrDefault(key.identifier().toString(), List.of())) {
                if (a.instead == 0) table.withPool(LootPool.lootPool().add(NestedLootTable.inlineLootTable(of(a, registries))));
            }
        });
    }

    private static LootTable of(Added a, HolderLookup.Provider registries) {
        return LootTable.DIRECT_CODEC.parse(registries.createSerializationContext(JsonOps.INSTANCE), a.table).getOrThrow(wrong -> new IllegalStateException("MCForAll loot: " + wrong));
    }
}
