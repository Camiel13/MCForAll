package mcforall.runtime;

import net.fabricmc.fabric.api.biome.v1.BiomeModifications;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Holder;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.Identifier;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.tags.FluidTags;
import net.minecraft.tags.TagKey;
import net.minecraft.util.RandomSource;
import net.minecraft.world.entity.EntitySpawnReason;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.Mob;
import net.minecraft.world.entity.MobCategory;
import net.minecraft.world.entity.SpawnPlacementTypes;
import net.minecraft.world.entity.SpawnPlacements;
import net.minecraft.world.entity.monster.Monster;
import net.minecraft.world.level.ServerLevelAccessor;
import net.minecraft.world.level.biome.Biome;
import net.minecraft.world.level.levelgen.Heightmap;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/** Creatures that appear by themselves, in the biomes and the light of their definition. */
final class Spawns {
    private Spawns() {}

    static MobCategory category(Life.Wild w) {
        return w != null && w.monster() ? MobCategory.MONSTER : w != null && w.water() ? MobCategory.WATER_CREATURE : MobCategory.CREATURE;
    }

    static void register() {
        for (Map.Entry<EntityType<?>, EntityDefinition> e : CarriedTypes.all().entrySet()) {
            Life.Wild w = e.getValue().life().wild();
            if (w == null) continue;
            @SuppressWarnings("unchecked")
            EntityType<CarriedMob> type = (EntityType<CarriedMob>) e.getKey();
            SpawnPlacements.register(type, w.water() ? SpawnPlacementTypes.IN_WATER : SpawnPlacementTypes.ON_GROUND, Heightmap.Types.MOTION_BLOCKING_NO_LEAVES,
                    (t, level, reason, pos, random) -> problem(w, level, pos, random) == null);
            BiomeModifications.addSpawn(c -> lives(w, c.getBiomeHolder()), category(w), type, w.weight(), w.least(), w.most());
        }
    }

    private static boolean lives(Life.Wild w, Holder<Biome> biome) {
        for (String name : w.biomes()) {
            if (name.startsWith("#") ? biome.is(TagKey.create(Registries.BIOME, Identifier.parse(name.substring(1)))) : biome.is(Identifier.parse(name))) return true;
        }
        return false;
    }

    /** Why it cannot appear at this place, or null when it can. */
    private static String problem(Life.Wild w, ServerLevelAccessor level, BlockPos pos, RandomSource random) {
        if (pos.getY() < w.low() || pos.getY() > w.high()) return "it lives between height " + w.low() + " and " + w.high();
        if (w.water() && !level.getFluidState(pos).is(FluidTags.WATER)) return "there is no water here";
        if (w.light().equals("dark") && !Monster.isDarkEnoughToSpawn(level, pos, random)) return "it is too light here";
        if (w.light().equals("bright") && level.getMaxLocalRawBrightness(pos, 0) <= 8) return "it is too dark here";
        return null;
    }

    private static List<Holder<Biome>> biomes(MinecraftServer server) {
        List<Holder<Biome>> out = new ArrayList<>();
        server.registryAccess().lookupOrThrow(Registries.BIOME).listElements().forEach(out::add);
        return out;
    }

    /** Say it when a definition names a biome that this world does not have. */
    static void check(MinecraftServer server) {
        for (EntityDefinition d : CarriedTypes.all().values()) {
            if (d.life().wild() == null) continue;
            for (String name : d.life().wild().biomes()) {
                Life.Wild one = new Life.Wild(List.of(name), 1, 1, 1, false, "any", 0, 0, false);
                if (biomes(server).stream().noneMatch(b -> lives(one, b))) McForAll.LOGGER.error("[MCForAll] {}: this world has no biome {}", d.id(), name);
            }
        }
    }

    /** For {@code /mcfa wild}: where it lives, and whether it can appear at this place. */
    static String describe(EntityDefinition d, ServerLevel level, BlockPos pos) {
        Life.Wild w = d.life().wild();
        if (w == null) return d.id() + " does not appear by itself: it has no wild=...";
        List<String> names = biomes(level.getServer()).stream().filter(b -> lives(w, b)).map(b -> b.unwrapKey().orElseThrow().identifier().getPath()).sorted().toList();
        Holder<Biome> here = level.getBiome(pos);
        String problem = lives(w, here) ? problem(w, level, pos, level.getRandom()) : "it does not live in " + here.unwrapKey().orElseThrow().identifier().getPath();
        for (int i = 0; i < 50 && problem != null && lives(w, here); i++) problem = problem(w, level, pos, level.getRandom());   // in the open at night it is dark only now and then
        if (problem == null && CarriedTypes.type(d.id()).create(level, EntitySpawnReason.NATURAL) instanceof Mob mob) {
            mob.snapTo(pos.getX() + 0.5, pos.getY(), pos.getZ() + 0.5, 0, 0);
            if (!level.noCollision(mob) || !mob.checkSpawnObstruction(level)) problem = "there is no room for it";
            mob.discard();
        }
        return d.id() + " lives in " + names.size() + " biomes: " + String.join(", ", names) + ". At this place: " + (problem == null ? "yes" : "no, " + problem);
    }
}
