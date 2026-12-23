package mcforall.runtime;

import com.google.gson.JsonParser;
import net.fabricmc.fabric.api.event.registry.RegistryAttribute;
import net.fabricmc.fabric.api.event.registry.RegistryAttributeHolder;
import net.fabricmc.fabric.api.object.builder.v1.entity.FabricDefaultAttributeRegistry;
import net.fabricmc.loader.api.FabricLoader;
import net.fabricmc.loader.api.ModContainer;
import mcforall.runtime.rig.Pose;
import net.minecraft.core.Registry;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.EntityTypes;
import net.minecraft.world.entity.Mob;
import net.minecraft.world.entity.ai.attributes.Attribute;
import net.minecraft.world.entity.ai.attributes.AttributeSupplier;
import net.minecraft.world.entity.ai.attributes.Attributes;
import net.minecraft.world.phys.Vec3;

import java.io.IOException;
import java.io.Reader;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.stream.Stream;

/**
 * The entity types of every installed MCForAll mod.
 *
 * <p>Geyser only knows vanilla entity types, so on the network each of our entities is a {@link #CARRIER}. The spawn
 * packet has a data number that this carrier never uses; it holds the real type. Java clients with this mod create
 * the real entity from it (see {@code ClientPacketListenerMixin}), Geyser shows its own definition.
 */
public final class CarriedTypes {
    /** Never spawns in vanilla, and its synced data starts with the same fields as any {@link Mob}. */
    public static final EntityType<?> CARRIER = EntityTypes.ILLUSIONER;

    private static final Map<EntityType<?>, EntityDefinition> DEFINITIONS = new LinkedHashMap<>();

    private CarriedTypes() {}

    /** Types and their definitions, in a fixed order. */
    public static Map<EntityType<?>, EntityDefinition> all() {
        return Collections.unmodifiableMap(DEFINITIONS);
    }

    public static EntityDefinition definition(EntityType<?> type) {
        EntityDefinition d = DEFINITIONS.get(type);
        if (d == null) throw new IllegalStateException(type + " is not an MCForAll entity");
        return d;
    }

    /** The type with this id, or null. */
    public static EntityType<?> type(Identifier id) {
        for (Map.Entry<EntityType<?>, EntityDefinition> e : DEFINITIONS.entrySet()) if (e.getValue().id().equals(id)) return e.getKey();
        return null;
    }

    /** The real type behind a spawn packet, or null when it is an ordinary vanilla entity. */
    public static EntityType<?> unpack(EntityType<?> sent, int data) {
        if (sent != CARRIER || data == 0) return null;
        EntityType<?> real = BuiltInRegistries.ENTITY_TYPE.byId(data);
        return DEFINITIONS.containsKey(real) ? real : null;
    }

    static void registerAll() {
        for (ModContainer mod : FabricLoader.getInstance().getAllMods()) {
            Path dir = mod.findPath("mcforall/entities").orElse(null);
            if (dir == null) continue;
            try (Stream<Path> files = Files.list(dir)) {
                for (Path file : files.filter(f -> f.toString().endsWith(".json")).sorted().toList()) {
                    try (Reader in = Files.newBufferedReader(file)) {
                        register(EntityDefinition.parse(JsonParser.parseReader(in).getAsJsonObject()));
                    } catch (RuntimeException e) {
                        throw new IllegalStateException("[MCForAll] " + mod.getMetadata().getId() + ": " + file + ": " + e.getMessage(), e);
                    }
                }
            } catch (IOException e) {
                throw new IllegalStateException("[MCForAll] cannot read the entities of " + mod.getMetadata().getId(), e);
            }
        }
    }

    private static void register(EntityDefinition d) {
        ResourceKey<EntityType<?>> key = ResourceKey.create(Registries.ENTITY_TYPE, d.id());
        EntityType.Builder<CarriedMob> builder = EntityType.Builder.<CarriedMob>of(CarriedMob::new, Spawns.category(d))
                .sized(d.width(), d.height()).clientTrackingRange(10).updateInterval(2).noLootTable();
        if (!d.seats().isEmpty()) {
            Pose rest = new Pose(d.rig());
            builder.passengerAttachments(d.seats().stream().map(rest::locator).toArray(Vec3[]::new));
        }
        EntityType<CarriedMob> type = Registry.register(BuiltInRegistries.ENTITY_TYPE, key, builder.build(key));
        DEFINITIONS.put(type, d);
        AttributeSupplier.Builder attributes = Mob.createMobAttributes()
                .add(Attributes.MAX_HEALTH, d.health()).add(Attributes.MOVEMENT_SPEED, d.speed()).add(Attributes.FOLLOW_RANGE, 32)
                .add(Attributes.STEP_HEIGHT, d.has("mcforall:body") ? 0 : d.width() >= 1.5f ? 1.05 : 0.6);
        d.life().attributes().forEach((name, value) -> {
            Attribute a = attribute(name);
            if (a == null) throw new IllegalArgumentException(d.id() + ": this version of the game has no attribute " + name);
            attributes.add(BuiltInRegistries.ATTRIBUTE.wrapAsHolder(a), value);
        });
        FabricDefaultAttributeRegistry.register(type, attributes);
    }

    /** By its name of today; older versions of the game have a word before it. */
    private static Attribute attribute(String name) {
        for (String before : new String[]{"", "generic."}) {
            Identifier id = Identifier.fromNamespaceAndPath("minecraft", before + name);
            if (BuiltInRegistries.ATTRIBUTE.containsKey(id)) return BuiltInRegistries.ATTRIBUTE.getValue(id);
        }
        return null;
    }

    /**
     * Fabric refuses clients without Fabric API (so also Geyser) when a mod adds entity types. Ours never reach such a
     * client, so they may join. When another mod adds entity types too, we leave its protection in place, but for Bedrock players: see {@link Guests}.
     */
    static void allowClientsWithoutFabric() {
        if (DEFINITIONS.isEmpty()) return;
        List<Identifier> others = BuiltInRegistries.ENTITY_TYPE.entrySet().stream()
                .filter(e -> !DEFINITIONS.containsKey(e.getValue()))
                .map(e -> e.getKey().identifier())
                .filter(id -> !id.getNamespace().equals(Identifier.DEFAULT_NAMESPACE)).toList();
        //? if >=1.21.4
        if (others.isEmpty()) RegistryAttributeHolder.get(Registries.ENTITY_TYPE).addAttribute(RegistryAttribute.OPTIONAL);
        //? end
        if (!others.isEmpty()) {
            Guests.strange(others.stream().map(id -> BuiltInRegistries.ENTITY_TYPE.getValue(id)).collect(java.util.stream.Collectors.toSet()));
        }
    }
}
