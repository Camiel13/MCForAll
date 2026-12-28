package mcforall.runtime.geyser;

import com.google.gson.JsonParser;
import mcforall.runtime.CarriedMob;
import mcforall.runtime.CarriedTypes;
import mcforall.runtime.ClipState;
import mcforall.runtime.Enchants;
import mcforall.runtime.EntityDefinition;
import mcforall.runtime.McForAll;
import mcforall.runtime.OwnItems;
import mcforall.runtime.fx.BedrockRubble;
import mcforall.runtime.fx.Effects;
import mcforall.runtime.rig.Pose;
import mcforall.runtime.rig.Rig;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerEntityEvents;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;
import net.fabricmc.loader.api.FabricLoader;
import net.fabricmc.loader.api.ModContainer;
import org.geysermc.geyser.api.GeyserApi;
import org.geysermc.geyser.api.connection.GeyserConnection;
import org.geysermc.geyser.api.entity.custom.CustomEntityDefinition;
import org.geysermc.geyser.api.entity.data.GeyserEntityDataTypes;
import org.geysermc.geyser.api.entity.property.type.GeyserBooleanEntityProperty;
import org.geysermc.geyser.api.entity.property.type.GeyserFloatEntityProperty;
import org.geysermc.geyser.api.entity.property.type.GeyserIntEntityProperty;
import org.geysermc.geyser.api.entity.type.GeyserEntity;
import org.geysermc.geyser.api.event.EventRegistrar;
import org.geysermc.geyser.api.event.java.ServerSpawnEntityEvent;
import org.geysermc.geyser.api.event.lifecycle.GeyserDefineCustomBlocksEvent;
import org.geysermc.geyser.api.event.lifecycle.GeyserDefineCustomItemsEvent;
import org.geysermc.geyser.api.event.lifecycle.GeyserDefineEntitiesEvent;
import org.geysermc.geyser.api.event.lifecycle.GeyserDefineEntityPropertiesEvent;
import org.geysermc.geyser.api.event.lifecycle.GeyserDefineResourcePacksEvent;
import org.geysermc.geyser.api.item.custom.v2.CustomItemBedrockOptions;
import org.geysermc.geyser.api.item.custom.v2.CustomItemDefinition;
import org.geysermc.geyser.api.item.custom.v2.component.java.JavaConsumable;
import org.geysermc.geyser.api.item.custom.v2.component.java.JavaEquippable;
import org.geysermc.geyser.api.item.custom.v2.component.java.JavaFoodProperties;
import org.geysermc.geyser.api.item.custom.v2.component.java.JavaItemDataComponents;
import org.geysermc.geyser.api.pack.PackCodec;
import org.geysermc.geyser.api.pack.ResourcePack;
import org.joml.Quaternionfc;

import java.io.IOException;
import java.io.InputStreamReader;
import java.io.Reader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;

/**
 * Shows our entities to Bedrock players: registers the packs, definitions and properties with Geyser, swaps the
 * definition when a carrier spawns, and forwards every change of clip. Only loaded when Geyser is installed.
 */
public final class GeyserBridge implements EventRegistrar {
    /** What a Geyser thread may know about a living entity; the entity itself belongs to the server thread. */
    private record Live(UUID uuid, EntityDefinition definition, ClipState state, Set<String> flags, Quaternionfc turn, int variant, float size) {
        static Live of(CarriedMob m) {
            return new Live(m.getUUID(), m.definition(), m.clipState(), m.flags(), m.definition().turnsFreely() ? m.sentTurn() : null, m.variant(), m.getScale());
        }

        boolean same(CarriedMob m) {
            return m.clipState().equals(state) && m.flags().equals(flags) && (!definition.turnsFreely() || Objects.equals(m.sentTurn(), turn)) && m.variant() == variant && m.getScale() == size;
        }

        /** Whether it only lies in another way: what rolls or swings does that in every tick. Anything else is rare, and then all of it goes along, so that whatever got lost is right again. */
        boolean onlyTurned(Live before) {
            return turn != null && state.equals(before.state) && flags.equals(before.flags) && variant == before.variant && size == before.size;
        }
    }

    private record Kind(CustomEntityDefinition definition, GeyserIntEntityProperty base, GeyserIntEntityProperty action,
                        GeyserIntEntityProperty seq,
                        GeyserFloatEntityProperty pose, GeyserFloatEntityProperty[] turn,
                        Map<String, GeyserBooleanEntityProperty> flags, GeyserIntEntityProperty variant, GeyserFloatEntityProperty size) {}

    /** The cube of our packs that a piece of a block looks like. */
    private record Piece(CustomEntityDefinition definition, GeyserIntEntityProperty block, GeyserFloatEntityProperty[] turn, GeyserFloatEntityProperty[] size) {}

    private static final net.minecraft.resources.Identifier RUBBLE = net.minecraft.resources.Identifier.fromNamespaceAndPath("mcforall", "rubble");
    private static final int MOST_BLOCKS = 1024;

    private volatile Piece piece;
    private final Horizon horizon = new Horizon();
    private final Map<Integer, BedrockRubble.Look> lies = new ConcurrentHashMap<>();
    private final Map<Integer, Live> live = new ConcurrentHashMap<>();
    private final Map<net.minecraft.resources.Identifier, CustomEntityDefinition> definitions = new ConcurrentHashMap<>();
    private final Map<net.minecraft.resources.Identifier, Kind> kinds = new ConcurrentHashMap<>();

    /** Call while the server starts: Geyser fires its define events a moment later. */
    public static void start() {
        GeyserApi api = GeyserApi.api();
        if (api == null) {
            McForAll.LOGGER.error("[MCForAll] Geyser is installed but not ready: Bedrock players will not see MCForAll entities.");
            return;
        }
        GeyserBridge bridge = new GeyserBridge();
        api.eventBus().subscribe(bridge, GeyserDefineEntitiesEvent.class, bridge::defineEntities);
        api.eventBus().subscribe(bridge, GeyserDefineEntityPropertiesEvent.class, bridge::defineProperties);
        api.eventBus().subscribe(bridge, GeyserDefineCustomBlocksEvent.class, BlockBridge::define);
        api.eventBus().subscribe(bridge, GeyserDefineCustomItemsEvent.class, bridge::defineItems);
        api.eventBus().subscribe(bridge, GeyserDefineResourcePacksEvent.class, bridge::definePacks);
        if (mcforall.runtime.Live.on()) api.eventBus().subscribe(bridge, org.geysermc.geyser.api.event.bedrock.SessionLoadResourcePacksEvent.class, bridge::packsNow);
        api.eventBus().subscribe(bridge, ServerSpawnEntityEvent.class, bridge::spawn);
        Effects.others(new BedrockEffects());
        // not ENTITY_LOAD: that comes after the spawn packet, and Geyser's own thread may be faster
        CarriedMob.beforeSent(m -> {
            if (bridge.live.putIfAbsent(m.getId(), Live.of(m)) instanceof Live known) bridge.look(m, known);
        });
        ServerEntityEvents.ENTITY_UNLOAD.register((entity, level) -> {
            if (entity instanceof CarriedMob) bridge.live.remove(entity.getId());
        });
        ServerTickEvents.END_LEVEL_TICK.register(level -> {
            if (api.onlineConnections().isEmpty()) return;          // who comes in later gets everything as it is then, see beforeSent
            for (Map.Entry<Integer, BedrockRubble> e : BedrockRubble.all().entrySet()) {
                BedrockRubble.Look now = e.getValue().look();
                if (e.getValue().level() == level && now != null && !now.equals(bridge.lies.put(e.getKey(), now))) bridge.push(e.getKey(), now);
            }
            bridge.lies.keySet().retainAll(BedrockRubble.all().keySet());
            for (Map.Entry<Integer, Live> e : bridge.live.entrySet()) {
                if (level.getEntity(e.getKey()) instanceof CarriedMob m) bridge.look(m, e.getValue());
            }
            bridge.horizon.tick(level, bridge.live.keySet());
        });
    }

    /** Tells everybody who sees it what is not as it was {@code before}. */
    private void look(CarriedMob m, Live before) {
        if (before.same(m)) return;
        Live now = Live.of(m);
        live.put(m.getId(), now);
        push(m.getId(), now, now.onlyTurned(before));
    }

    /** Whether a player came in through Geyser. */
    public static boolean joined(UUID player) {
        GeyserApi api = GeyserApi.api();
        return api != null && api.isBedrockPlayer(player);
    }

    private static org.geysermc.geyser.api.util.Identifier id(net.minecraft.resources.Identifier entity, String path) {
        return org.geysermc.geyser.api.util.Identifier.of(entity.getNamespace(), path);
    }

    private void defineEntities(GeyserDefineEntitiesEvent event) {
        for (EntityDefinition d : CarriedTypes.all().values()) {
            CustomEntityDefinition def = CustomEntityDefinition.of(id(d.id(), d.id().getPath()));
            event.register(def);
            definitions.put(d.id(), def);
        }
        McForAll.LOGGER.info("[MCForAll] Geyser: {} Bedrock entities registered", definitions.size());
        CustomEntityDefinition cube = CustomEntityDefinition.of(id(RUBBLE, "rubble"));
        event.register(cube);
        definitions.put(RUBBLE, cube);
    }

    private void defineProperties(GeyserDefineEntityPropertiesEvent event) {
        org.geysermc.geyser.api.util.Identifier cube = id(RUBBLE, "rubble");
        GeyserFloatEntityProperty[] turns = new GeyserFloatEntityProperty[3], sizes = new GeyserFloatEntityProperty[3];
        for (int i = 0; i < 3; i++) {
            turns[i] = event.registerFloatProperty(cube, id(RUBBLE, "turn_" + "xyz".charAt(i)), -180f, 180f, 0f);
            sizes[i] = event.registerFloatProperty(cube, id(RUBBLE, "size_" + "xyz".charAt(i)), 0f, 16f, 1f);
        }
        piece = new Piece(definitions.get(RUBBLE), event.registerIntegerProperty(cube, id(RUBBLE, "block"), 0, MOST_BLOCKS, 0), turns, sizes);
        for (EntityDefinition d : CarriedTypes.all().values()) {
            org.geysermc.geyser.api.util.Identifier entity = id(d.id(), d.id().getPath());
            float longest = (float) d.clips().stream().mapToDouble(Rig.Clip::length).max().orElse(1);
            Map<String, GeyserBooleanEntityProperty> flags = new LinkedHashMap<>();
            for (String flag : d.flags()) {
                flags.put(flag, event.registerBooleanProperty(entity, id(d.id(), flag), false));
            }
            kinds.put(d.id(), new Kind(definitions.get(d.id()),
                    event.registerIntegerProperty(entity, id(d.id(), "base"), -1, Math.max(1, d.clips().size() - 1), d.defaultClip()),
                    event.registerIntegerProperty(entity, id(d.id(), "action"), -1, Math.max(1, d.clips().size() - 1), -1),
                    event.registerIntegerProperty(entity, id(d.id(), "seq"), 0, ClipState.MAX_SEQUENCE, 0),
                    event.registerFloatProperty(entity, id(d.id(), "pose"), -1f, longest, -1f),
                    d.turnsFreely() ? new GeyserFloatEntityProperty[]{turn(event, entity, d, "turn_x"), turn(event, entity, d, "turn_y"), turn(event, entity, d, "turn_z")} : null,
                    Map.copyOf(flags),
                    d.variants().size() > 1 ? event.registerIntegerProperty(entity, id(d.id(), "variant"), 0, d.variants().size() - 1, 0) : null,
                    d.sized() ? event.registerFloatProperty(entity, id(d.id(), "size"), 0.01f, 16f, 1f) : null));
        }
    }

    /** The items that put our entities in the world, with their own name and picture. */
    private void defineItems(GeyserDefineCustomItemsEvent event) {
        defineOwnItems(event);
        for (EntityDefinition d : CarriedTypes.all().values()) {
            try {
                event.register(org.geysermc.geyser.api.util.Identifier.of("minecraft", "vex_spawn_egg"), CustomItemDefinition
                        .builder(id(d.id(), d.id().getPath() + "_item"), id(d.id(), d.id().getPath())).displayName(d.life().title())
                        .bedrockOptions(CustomItemBedrockOptions.builder().icon(d.id().getNamespace() + "." + d.id().getPath())).build());
            } catch (RuntimeException e) {
                McForAll.LOGGER.error("[MCForAll] Geyser did not accept the item of {}, so Bedrock players go without it", d.id(), e);
            }
        }
    }

    /** How they hold it. Bedrock has no pose for a horn, and "none" there means that it cannot be held. */
    private static JavaConsumable.Animation pose(String name) {
        return name.equals("horn") || name.equals("none") ? JavaConsumable.Animation.DRINK : JavaConsumable.Animation.valueOf(name.toUpperCase(java.util.Locale.ROOT));
    }

    /** Items to carry. Bedrock wants to know beforehand how many go together, whether they wear down and whether you can eat them. */
    private void defineOwnItems(GeyserDefineCustomItemsEvent event) {
        for (OwnItems.Kind k : OwnItems.all().values()) {
            try {
                CustomItemDefinition.Builder b = CustomItemDefinition.builder(id(k.id(), k.id().getPath() + "_item"), id(k.id(), k.id().getPath())).displayName(k.title())
                        .bedrockOptions(CustomItemBedrockOptions.builder().icon(k.id().getNamespace() + "." + k.id().getPath()).displayHandheld(k.tool()).allowOffhand(true)
                                .protectionValue(Math.round(k.armor())))
                        .component(JavaItemDataComponents.MAX_STACK_SIZE, k.most());
                if (k.wear() != null) b.component(JavaItemDataComponents.EQUIPPABLE, JavaEquippable.builder().slot(JavaEquippable.EquipmentSlot.valueOf(k.wear().name())));
                if (Enchants.takes(k)) b.component(JavaItemDataComponents.ENCHANTABLE, 14);                    // or its enchanting table does not take it
                if (k.lasts() > 0) b.component(JavaItemDataComponents.MAX_DAMAGE, k.lasts());
                if (k.food() > 0 || k.drink()) b.component(JavaItemDataComponents.FOOD, JavaFoodProperties.builder().nutrition(k.food()).saturation(k.full()).canAlwaysEat(k.always()))
                        .component(JavaItemDataComponents.CONSUMABLE, JavaConsumable.of(1.6f, k.drink() ? JavaConsumable.Animation.DRINK : JavaConsumable.Animation.EAT));
                else if (k.press() != null) b.removeComponent(JavaItemDataComponents.FOOD).component(JavaItemDataComponents.CONSUMABLE, JavaConsumable.of(3600, pose(k.press().pose())));
                else b.removeComponent(JavaItemDataComponents.FOOD).removeComponent(JavaItemDataComponents.CONSUMABLE);
                event.register(org.geysermc.geyser.api.util.Identifier.of("minecraft", "poisonous_potato"), b.build());
            } catch (RuntimeException e) {
                McForAll.LOGGER.error("[MCForAll] Geyser did not accept the item {}, so Bedrock players see a potato", k.id(), e);
            }
        }
    }

    private static GeyserFloatEntityProperty turn(GeyserDefineEntityPropertiesEvent event, org.geysermc.geyser.api.util.Identifier entity, EntityDefinition d, String name) {
        return event.registerFloatProperty(entity, id(d.id(), name), -180f, 180f, 0f);
    }

    private void definePacks(GeyserDefineResourcePacksEvent event) {
        for (ModContainer mod : FabricLoader.getInstance().getAllMods()) {
            String name = mod.getMetadata().getId() + ".mcpack";
            Path inside = mod.findPath("mcforall/bedrock/" + name).orElse(null);
            if (inside == null) continue;
            try {
                Path dir = Files.createDirectories(FabricLoader.getInstance().getConfigDir().resolve("mcforall/bedrock"));
                Path out = dir.resolve(name);
                if (!Files.exists(out) || Files.mismatch(inside, out) != -1) Files.copy(inside, out, StandardCopyOption.REPLACE_EXISTING);
                ResourcePack pack = ResourcePack.create(PackCodec.path(out));
                UUID id = pack.manifest().header().uuid();
                if (event.resourcePacks().stream().anyMatch(p -> p.manifest().header().uuid().equals(id))) {
                    event.unregister(id); // someone also put it in Geyser's packs folder; ours is the one that fits this mod
                    McForAll.LOGGER.info("[MCForAll] Geyser: {} in Geyser's packs folder is not needed, using the one from the mod", name);
                }
                event.register(pack);
                knowBlocks(out);
                McForAll.LOGGER.info("[MCForAll] Geyser: Bedrock pack {} registered", name);
            } catch (IOException | RuntimeException e) {
                McForAll.LOGGER.error("[MCForAll] Geyser did not accept the Bedrock pack {}", name, e);
            }
        }
    }

    /** In the lab: who comes in gets the packs as they are now, and not as they were when the server began. */
    private void packsNow(org.geysermc.geyser.api.event.bedrock.SessionLoadResourcePacksEvent event) {
        for (ModContainer mod : FabricLoader.getInstance().getAllMods()) {
            Path now = mcforall.runtime.Live.find(mod, "mcforall/bedrock/" + mod.getMetadata().getId() + ".mcpack").orElse(null);
            if (now == null || now.getFileSystem() != java.nio.file.FileSystems.getDefault()) continue;
            ResourcePack pack = ResourcePack.create(PackCodec.path(now));
            event.unregister(pack.manifest().header().uuid());
            event.register(pack, new org.geysermc.geyser.api.pack.option.ResourcePackOption<?>[0]);
        }
    }

    /** A pack with rubble says which blocks it has a texture for. */
    private static void knowBlocks(Path pack) throws IOException {
        try (ZipFile zip = new ZipFile(pack.toFile())) {
            ZipEntry list = zip.getEntry("mcforall_rubble.json");
            if (list == null) return;
            List<String> names = new ArrayList<>();
            try (Reader in = new InputStreamReader(zip.getInputStream(list), StandardCharsets.UTF_8)) {
                JsonParser.parseReader(in).getAsJsonObject().getAsJsonArray("blocks").forEach(n -> names.add(n.getAsString()));
            }
            BedrockRubble.know(names);
        }
    }

    private void spawn(ServerSpawnEntityEvent event) {
        BedrockRubble rubble = BedrockRubble.all().get(event.entityId());
        if (rubble != null) {
            BedrockRubble.Look look = rubble.look();
            if (look == null || piece == null) {
                event.preSpawnConsumer(entity -> entity.override(GeyserEntityDataTypes.SCALE, rubble.size()));
                return;
            }
            event.definition(piece.definition());
            event.preSpawnConsumer(entity -> {
                entity.override(GeyserEntityDataTypes.WIDTH, 0f);
                entity.override(GeyserEntityDataTypes.HEIGHT, 0f);
                apply(entity, look);
            });
            return;
        }
        Live e = live.get(event.entityId());
        if (e == null || !e.uuid().equals(event.uuid())) return;
        Kind kind = kinds.get(e.definition().id());
        if (kind == null) {
            event.setCancelled(true); // better nothing than the vanilla carrier
            return;
        }
        event.definition(kind.definition());
        event.preSpawnConsumer(entity -> {
            boolean aim = !e.definition().scenery() || e.definition().clickable(); // else there is nothing to aim at
            float more = e.definition().solid() == null ? 0 : 0.1f;                // it stands in its own barriers
            entity.override(GeyserEntityDataTypes.WIDTH, aim ? e.definition().width() + more : 0f);
            entity.override(GeyserEntityDataTypes.HEIGHT, aim ? e.definition().height() : 0f);
            if (!e.definition().parts().isEmpty()) entity.override(GeyserEntityDataTypes.HITBOXES, hitboxes(e.definition()));
            if (e.definition().carries()) collidable(entity);
            apply(entity, kind, e, false);
        });
    }

    /** Bedrock players can stand on it, as on a boat. Geyser has that flag, but not in its API. */
    private static void collidable(GeyserEntity entity) {
        try {
            for (java.lang.reflect.Method m : entity.getClass().getMethods()) {
                if (!m.getName().equals("setFlag") || m.getParameterCount() != 2) continue;
                Class<?> flag = m.getParameterTypes()[0];
                m.invoke(entity, flag.getField("COLLIDABLE").get(null), true);
                return;
            }
            throw new NoSuchMethodException("setFlag");
        } catch (ReflectiveOperationException | RuntimeException x) {
            McForAll.LOGGER.warn("[MCForAll] this Geyser cannot make things solid: Bedrock players fall through what carries Java players", x);
        }
    }

    private void push(int entityId, BedrockRubble.Look look) {
        if (piece == null) return;
        for (GeyserConnection connection : GeyserApi.api().onlineConnections()) {
            GeyserEntity entity = connection.entities().byJavaId(entityId);
            if (entity != null) apply(entity, look);
        }
    }

    private void apply(GeyserEntity entity, BedrockRubble.Look look) {
        float[] turn = Pose.angles(look.turn()), size = {look.x(), look.y(), look.z()};
        entity.updatePropertiesBatched(b -> {
            b.update(piece.block(), look.block());
            for (int i = 0; i < 3; i++) {
                b.update(piece.turn()[i], Math.clamp(turn[i], -180f, 180f));
                b.update(piece.size()[i], Math.clamp(size[i], 0f, 16f));
            }
        }, false);
    }

    private void push(int entityId, Live e, boolean onlyTurned) {
        Kind kind = kinds.get(e.definition().id());
        if (kind == null) return;
        for (GeyserConnection connection : GeyserApi.api().onlineConnections()) {
            GeyserEntity entity = connection.entities().byJavaId(entityId);
            if (entity != null) apply(entity, kind, e, onlyTurned);
        }
    }

    /**
     * The whole body and its parts at rest, around the feet. Bedrock aims with these; which part a blow hit is worked out
     * again on the server, so nothing depends on them but aiming.
     */
    private static List<org.geysermc.geyser.api.entity.data.types.Hitbox> hitboxes(EntityDefinition d) {
        List<org.geysermc.geyser.api.entity.data.types.Hitbox> out = new ArrayList<>();
        float w = d.width() / 2;
        out.add(box(-w, 0, -w, w, d.height(), w));
        mcforall.runtime.rig.Pose rest = new mcforall.runtime.rig.Pose(d.rig());
        for (EntityDefinition.Part p : d.parts()) {
            net.minecraft.world.phys.Vec3 c = rest.point(p.bone(), p.x(), p.y(), p.z());
            float half = p.width() / 2;
            out.add(box((float) c.x - half, (float) c.y - p.height() / 2, (float) c.z - half, (float) c.x + half, (float) c.y + p.height() / 2, (float) c.z + half));
        }
        return out;
    }

    private static org.geysermc.geyser.api.entity.data.types.Hitbox box(float x0, float y0, float z0, float x1, float y1, float z1) {
        return org.geysermc.geyser.api.entity.data.types.Hitbox.builder().min(org.cloudburstmc.math.vector.Vector3f.from(x0, y0, z0))
                .max(org.cloudburstmc.math.vector.Vector3f.from(x1, y1, z1)).pivot(org.cloudburstmc.math.vector.Vector3f.ZERO).build();
    }

    private static void apply(GeyserEntity entity, Kind kind, Live e, boolean onlyTurned) {
        ClipState s = e.state();
        float[] turn = kind.turn() == null || e.turn() == null ? null : Pose.angles(e.turn());
        try {
            update(entity, kind, e, s, turn, onlyTurned);
        } catch (IllegalArgumentException wrong) {
            if (!mcforall.runtime.Live.on()) throw wrong;      // a clip that came after the start: Geyser only knows how many there were then
        }
    }

    private static void update(GeyserEntity entity, Kind kind, Live e, ClipState s, float[] turn, boolean onlyTurned) {
        entity.updatePropertiesBatched(b -> {
            if (turn != null) for (int i = 0; i < 3; i++) b.update(kind.turn()[i], Math.clamp(turn[i], -180f, 180f));
            if (onlyTurned) return;
            b.update(kind.base(), s.base());
            b.update(kind.action(), s.action());
            b.update(kind.seq(), s.sequence());
            b.update(kind.pose(), s.pose());
            if (kind.variant() != null) b.update(kind.variant(), e.variant());
            if (kind.size() != null) b.update(kind.size(), Math.clamp(e.size(), 0.01f, 16f));
            for (Map.Entry<String, GeyserBooleanEntityProperty> entry : kind.flags().entrySet()) {
                b.update(entry.getValue(), e.flags().contains(entry.getKey()));
            }
        }, false);
    }
}
