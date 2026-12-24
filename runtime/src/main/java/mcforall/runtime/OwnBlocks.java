package mcforall.runtime;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import mcforall.runtime.behavior.Names;
import net.fabricmc.fabric.api.biome.v1.BiomeModifications;
import net.fabricmc.fabric.api.event.registry.RegistryAttribute;
import net.fabricmc.fabric.api.event.registry.RegistryAttributeHolder;
import net.fabricmc.fabric.api.networking.v1.ServerPlayConnectionEvents;
import net.fabricmc.fabric.api.networking.v1.ServerPlayNetworking;
import net.fabricmc.fabric.api.object.builder.v1.block.entity.FabricBlockEntityTypeBuilder;
import net.fabricmc.loader.api.FabricLoader;
import net.fabricmc.loader.api.ModContainer;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Holder;
import net.minecraft.core.Registry;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.tags.TagKey;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.context.BlockPlaceContext;
import net.minecraft.world.item.context.UseOnContext;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.biome.Biome;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.entity.BlockEntityType;
import net.minecraft.world.level.block.state.BlockBehaviour;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.gameevent.GameEvent;
import net.minecraft.world.level.levelgen.GenerationStep;
import net.minecraft.world.phys.shapes.CollisionContext;

import java.io.IOException;
import java.io.Reader;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.stream.Stream;

/**
 * Blocks of the installed MCForAll mods. Unlike our items these are real entries of the game, since it stores, mines and lights blocks by their number. So a Java player needs the mod,
 * as with every mod that has blocks. Geyser gets them as blocks of Bedrock, see {@code geyser.BlockBridge}.
 */
public final class OwnBlocks {
    public static final int FORMAT = 2;
    private static final Map<Identifier, OwnBlock> ALL = new LinkedHashMap<>();
    static BlockEntityType<Store> store;

    private OwnBlocks() {}

    /** What a machine makes. {@code of}: names of items, with how many of each in {@code counts}. */
    record Make(List<String> of, List<Integer> counts, String gives, int count, int ticks) {}

    /** What a machine burns, and for how long. */
    record Fuel(Names.Items what, int ticks) {}

    record Grow(float chance, int light, boolean boneMeal) {}

    /** When something happens to the block. {@code become}: the block that takes its place, or null. {@code drop}: the item, least, most and chance, or null. */
    record Does(String event, int every, double chance, int cooldown, Names.Items item, String use, JsonArray drop, Identifier become, Deed deed, Scores.Change numbers) {}

    /** One shape of a block. {@code boxes}: what stops you, in shares of a block, with its front to the north. */
    public record Form(String file, String texture, double[][] boxes) {}

    /** In which state it has a shape, turned so many quarters to the right. {@code when}: names and values of the state; the others do not matter. */
    public record Look(Map<String, String> when, int form, int turn) {
        boolean is(BlockState s) {
            int same = 0;
            for (var p : s.getProperties()) if (when.containsKey(p.getName())) {
                if (!when.get(p.getName()).equals(value(s, p))) return false;
                same++;
            }
            return same == when.size();
        }

        private static <T extends Comparable<T>> String value(BlockState s, net.minecraft.world.level.block.state.properties.Property<T> p) {
            return p.getName(s.getValue(p));
        }
    }

    /** What a block joins, besides its own kind: names and tags, and with {@code solid} every whole side. {@code ends}: also above and below. */
    public record Joins(List<String> to, boolean solid, boolean ends) {}

    /** {@code cells}: the blocks that it takes, seen from the first, which is the one that is put down. {@code layer}: "solid", "cutout" with holes, or "translucent". */
    public record Kind(Identifier id, float hardness, boolean needsTool, Identifier like, int[] light, boolean turns, boolean solid, float friction, int power, int stages, List<Form> forms, List<Look> looks, List<int[]> cells, Joins joins, boolean corners, boolean flips, boolean high, boolean full,
                       String layer, List<String> ground, int holds, List<Make> makes, Grow grows, List<String> biomes, boolean patch, List<JsonObject> does, Identifier menu, List<JsonArray> fuel) {
        /** A quarter to the right for every step: north, east, south, west. */
        public static double[] turned(double[] b, int side) {
            return switch (side) {
                case 1 -> new double[]{1 - b[5], b[1], b[0], 1 - b[2], b[4], b[3]};
                case 2 -> new double[]{1 - b[3], b[1], 1 - b[5], 1 - b[0], b[4], 1 - b[2]};
                case 3 -> new double[]{b[2], b[1], 1 - b[3], b[5], b[4], 1 - b[0]};
                default -> b;
            };
        }

        Kind with(List<Make> makes, List<JsonObject> does, List<JsonArray> fuel) {
            return new Kind(id, hardness, needsTool, like, light, turns, solid, friction, power, stages, forms, looks, cells, joins, corners, flips, high, full, layer, ground, holds, makes, grows, biomes, patch, does, menu, fuel);
        }

        public boolean large() {
            return cells.size() > 1;
        }

        /** The shapes that it has in a state: more than one only when it joins others. */
        public List<Look> looks(BlockState s) {
            return looks.stream().filter(l -> l.is(s)).toList();
        }
    }

    public static Map<Identifier, OwnBlock> all() {
        return Collections.unmodifiableMap(ALL);
    }

    static Kind parse(JsonObject o) {
        int format = o.get("format").getAsInt();
        if (format != FORMAT) throw new IllegalArgumentException("format " + format + ", but this runtime reads " + FORMAT + ": build the mod and the runtime with the same version of MCForAll");
        List<Form> forms = new ArrayList<>();
        for (JsonElement e : o.getAsJsonArray("forms")) {
            JsonObject f = e.getAsJsonObject();
            forms.add(new Form(f.get("file").getAsString(), f.get("texture").getAsString(), f.getAsJsonArray("boxes").asList().stream()
                    .map(box -> box.getAsJsonArray().asList().stream().mapToDouble(JsonElement::getAsDouble).toArray()).toArray(double[][]::new)));
        }
        List<Look> looks = new ArrayList<>();
        for (JsonElement e : o.getAsJsonArray("states")) {
            Map<String, String> when = new LinkedHashMap<>();
            e.getAsJsonArray().get(0).getAsJsonObject().entrySet().forEach(x -> when.put(x.getKey(), x.getValue().getAsString()));
            looks.add(new Look(when, e.getAsJsonArray().get(1).getAsInt(), e.getAsJsonArray().get(2).getAsInt()));
        }
        List<int[]> cells = o.getAsJsonArray("cells").asList().stream().map(c -> c.getAsJsonArray().asList().stream().mapToInt(JsonElement::getAsInt).toArray()).toList();
        JsonObject joins = o.get("joins").isJsonNull() ? null : o.getAsJsonObject("joins");
        List<Make> makes = new ArrayList<>();
        for (JsonElement e : o.getAsJsonArray("makes")) {
            JsonObject m = e.getAsJsonObject();
            makes.add(new Make(strings(m, "of"), m.getAsJsonArray("counts").asList().stream().map(JsonElement::getAsInt).toList(), m.get("gives").getAsString(), m.get("count").getAsInt(),
                    Math.max(1, (int) Math.round(m.get("seconds").getAsDouble() * 20))));
        }
        JsonObject grow = o.get("grows").isJsonNull() ? null : o.getAsJsonObject("grows"), wild = o.get("wild").isJsonNull() ? null : o.getAsJsonObject("wild");
        return new Kind(Identifier.parse(o.get("id").getAsString()), o.get("hardness").getAsFloat(), o.get("needs_tool").getAsBoolean(), Identifier.parse(o.get("like").getAsString()),
                o.getAsJsonArray("light").asList().stream().mapToInt(JsonElement::getAsInt).toArray(), o.get("turns").getAsBoolean(), o.get("solid").getAsBoolean(), o.get("friction").getAsFloat(),
                o.get("power").getAsInt(), o.get("stages").getAsInt(), List.copyOf(forms), List.copyOf(looks), cells,
                joins == null ? null : new Joins(strings(joins, "to"), joins.get("solid").getAsBoolean(), joins.get("ends").getAsBoolean()), o.get("corners").getAsBoolean(), o.get("flips").getAsBoolean(),
                o.get("high").getAsBoolean(), o.get("full").getAsBoolean(), o.get("layer").getAsString(), strings(o, "ground"), o.get("holds").getAsInt(), List.copyOf(makes),
                grow == null ? null : new Grow(grow.get("chance").getAsFloat(), grow.get("light").getAsInt(), grow.get("bone_meal").getAsBoolean()),
                wild == null ? List.of() : strings(wild, "biomes"), wild != null && wild.get("patch").getAsBoolean(),
                o.getAsJsonArray("does").asList().stream().map(JsonElement::getAsJsonObject).toList(), Deed.id(o, "menu"), o.getAsJsonArray("fuel").asList().stream().map(JsonElement::getAsJsonArray).toList());
    }

    /** An item or a tag, and seconds. */
    static Fuel fuel(JsonArray o) {
        JsonObject of = new JsonObject();
        of.add("of", o.get(0));
        return new Fuel(Names.items(of, "of"), Math.max(1, (int) Math.round(o.get(1).getAsDouble() * 20)));
    }

    static Does does(JsonObject o) {
        String become = Deed.text(o, "become");
        return new Does(Deed.text(o, "event"), Math.max(1, ticks(o, "every")), Deed.number(o, "chance"), ticks(o, "cooldown"), Names.items(o, "item"), Deed.text(o, "use"),
                o.get("drop").isJsonNull() ? null : o.getAsJsonArray("drop"), become == null ? null : Identifier.parse(become), Deed.of(o), Scores.Change.of(o));
    }

    private static int ticks(JsonObject o, String key) {
        return (int) Math.round(Deed.number(o, key) * 20);
    }

    private static List<String> strings(JsonObject o, String key) {
        return o.getAsJsonArray(key).asList().stream().map(JsonElement::getAsString).toList();
    }

    /** For {@link Live}: what blocks do and make can change while the game runs; all else of a block is part of the game from its start. */
    static Runnable again() {
        List<Kind> kinds = read();
        return () -> {
            for (Kind k : kinds) if (ALL.get(k.id()) instanceof OwnBlock b) b.now(k);
        };
    }

    private static List<Kind> read() {
        List<Kind> kinds = new ArrayList<>();
        for (ModContainer mod : FabricLoader.getInstance().getAllMods()) {
            Path dir = Live.find(mod, "mcforall/blocks").orElse(null);
            if (dir == null) continue;
            try (Stream<Path> files = Files.list(dir)) {
                for (Path file : files.filter(f -> f.toString().endsWith(".json")).sorted().toList()) {
                    try (Reader in = Files.newBufferedReader(file)) {
                        kinds.add(parse(JsonParser.parseReader(in).getAsJsonObject()));
                    } catch (RuntimeException e) {
                        throw new IllegalStateException("[MCForAll] " + mod.getMetadata().getId() + ": " + file + ": " + e.getMessage(), e);
                    }
                }
            } catch (IOException e) {
                throw new IllegalStateException("[MCForAll] cannot read the blocks of " + mod.getMetadata().getId(), e);
            }
        }
        return kinds;
    }

    static void register() {
        List<Kind> kinds = read();
        if (kinds.isEmpty()) return;
        for (Kind k : kinds) ALL.put(k.id(), Registry.register(BuiltInRegistries.BLOCK, k.id(), OwnBlock.of(k, properties(k))));
        OwnBlock[] stores = ALL.values().stream().filter(b -> b.kind.holds() > 0).toArray(OwnBlock[]::new);
        if (stores.length > 0) {
            store = Registry.register(BuiltInRegistries.BLOCK_ENTITY_TYPE, Identifier.fromNamespaceAndPath("mcforall", "store"), FabricBlockEntityTypeBuilder.create(Store::new, stores).build());
        }
        for (Kind k : kinds) {
            if (!k.biomes().isEmpty()) BiomeModifications.addFeature(c -> lives(k.biomes(), c.getBiomeHolder()),
                    k.patch() ? GenerationStep.Decoration.VEGETAL_DECORATION : GenerationStep.Decoration.UNDERGROUND_ORES, ResourceKey.create(Registries.PLACED_FEATURE, k.id()));
        }
        //? if >=26.1
        ServerPlayConnectionEvents.JOIN.register((handler, sender, server) -> {
            // Fabric lets everybody in, for Geyser; a Java player without the mod would lose the connection at the first block of ours, without a word
            if (!ServerPlayNetworking.canSend(handler.player, mcforall.runtime.fx.PlacesPayload.TYPE) && !bedrock(handler.player.getUUID()))
                handler.disconnect(Component.literal("This server has blocks of its own. Install its mods to join: " + String.join(", ", kinds.stream().map(k -> k.id().getNamespace()).distinct().toList())));
        });
        //? end
        McForAll.LOGGER.info("[MCForAll] {} blocks: {}", ALL.size(), ALL.keySet());
    }

    /** Geyser joins as a player without mods, whom Fabric keeps out when there are blocks that it does not know. */
    static void allowBedrock() {
        //? if >=26.1
        if (ALL.isEmpty() || !FabricLoader.getInstance().isModLoaded("geyser-fabric")) return;
        RegistryAttributeHolder.get(Registries.BLOCK).addAttribute(RegistryAttribute.OPTIONAL);
        RegistryAttributeHolder.get(Registries.BLOCK_ENTITY_TYPE).addAttribute(RegistryAttribute.OPTIONAL);
        //? end
    }

    static boolean bedrock(java.util.UUID who) {
        return FabricLoader.getInstance().isModLoaded("geyser-fabric") && mcforall.runtime.geyser.GeyserBridge.joined(who);
    }

    private static boolean lives(List<String> biomes, Holder<Biome> here) {
        return biomes.stream().anyMatch(b -> b.startsWith("#") ? here.is(TagKey.create(Registries.BIOME, Identifier.parse(b.substring(1)))) : here.is(Identifier.parse(b)));
    }

    private static BlockBehaviour.Properties properties(Kind k) {
        Block like = Names.value(BuiltInRegistries.BLOCK, k.like(), "block");
        if (like == null) like = net.minecraft.world.level.block.Blocks.STONE;
        BlockBehaviour.Properties p = BlockBehaviour.Properties.of().strength(k.hardness(), k.hardness() < 0 ? 3600000 : Math.max(k.hardness(), k.hardness() * 2)).friction(k.friction())
                .mapColor(like.defaultMapColor()).lightLevel(s -> k.light()[OwnBlock.stage(s, k)]);
        //? if >=26.4
        //~ like.defaultBlockState().getSounds().ifPresent(p::sound);
        //? else
        p.sound(like.defaultBlockState().getSoundType());
        //? end
        //? if >=1.21.3
        p.setId(ResourceKey.create(Registries.BLOCK, k.id()));
        //? end
        if (k.needsTool()) p.requiresCorrectToolForDrops();
        if (!k.full()) p.noOcclusion();
        if (!k.solid()) p.noCollision().pushReaction(net.minecraft.world.level.material.PushReaction.DESTROY);
        else if (k.large()) p.pushReaction(net.minecraft.world.level.material.PushReaction.BLOCK);
        if (k.grows() != null || k.does().stream().anyMatch(d -> "every".equals(Deed.text(d, "event")))) p.randomTicks();
        return p;
    }

    private static Kind k(OwnBlock block) {
        return block.kind;
    }

    /** Put down the block that this item is, as the game does with blocks of its own. Null when it is none. The client does it too, so nobody waits for the server. */
    public static InteractionResult place(ItemStack stack, UseOnContext use) {
        OwnItems.Kind item = ALL.isEmpty() ? null : OwnItems.kind(stack);
        OwnBlock block = item == null ? null : ALL.get(item.id());
        if (block == null) return null;
        BlockPlaceContext at = new BlockPlaceContext(use);
        Level level = at.getLevel();
        BlockPos pos = at.getClickedPos();
        Player p = at.getPlayer();
        if (!at.canPlace() || p != null && !p.mayUseItemAt(pos, at.getClickedFace(), stack)) return InteractionResult.FAIL;
        BlockState state = block.getStateForPlacement(at);
        CollisionContext seen = p == null ? CollisionContext.empty() : CollisionContext.of(p);
        for (int i = 0; i < k(block).cells().size(); i++) {
            BlockState part = block.part(state, i);
            BlockPos there = block.cell(state, pos, i);
            if (!block.present(part)) continue;
            if (i > 0 && (!level.isInWorldBounds(there) || !level.getBlockState(there).canBeReplaced(at))) return InteractionResult.FAIL;
            if (!part.canSurvive(level, there) || !level.isUnobstructed(part, there, seen)) return InteractionResult.FAIL;
        }
        if (k(block).large() ? !block.put(level, pos, state) : !level.setBlock(pos, state, 11)) return InteractionResult.FAIL;
        block.setPlacedBy(level, pos, state, p, stack);
        if (p instanceof net.minecraft.server.level.ServerPlayer who) Rules.block("placed", who, pos, state);
        OwnBlock.sound(level, p, pos, state);
        level.gameEvent(GameEvent.BLOCK_PLACE, pos, GameEvent.Context.of(p, state));
        stack.consume(1, p);
        return InteractionResult.SUCCESS;
    }
}
