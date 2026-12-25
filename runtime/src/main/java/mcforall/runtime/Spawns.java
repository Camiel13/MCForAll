package mcforall.runtime;

import mcforall.runtime.fx.Effects;
import net.fabricmc.fabric.api.biome.v1.BiomeModifications;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerChunkEvents;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.Holder;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.Identifier;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.tags.BlockTags;
import net.minecraft.tags.FluidTags;
import net.minecraft.tags.TagKey;
import net.minecraft.util.Mth;
import net.minecraft.util.RandomSource;
import net.minecraft.world.entity.EntitySpawnReason;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.Mob;
import net.minecraft.world.entity.MobCategory;
import net.minecraft.world.entity.SpawnPlacementTypes;
import net.minecraft.world.entity.SpawnPlacements;
import net.minecraft.world.entity.monster.Monster;
import net.minecraft.world.level.ChunkPos;
import net.minecraft.world.level.ServerLevelAccessor;
import net.minecraft.world.level.biome.Biome;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.chunk.LevelChunk;
import net.minecraft.world.level.levelgen.Heightmap;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/** Creatures that appear by themselves, in the biomes and the light of their definition. */
final class Spawns {
    private static final List<EntityType<?>> SCATTERED = new ArrayList<>();
    private static final long LIVED = 20 * 60 * 20;         // ticks that players were near a chunk: then somebody may live there

    private Spawns() {}

    static MobCategory category(EntityDefinition d) {
        Life.Wild w = d.life().wild();
        if (d.scenery()) return MobCategory.MISC;      // or it would count as an animal, and keep others away
        return w != null && w.monster() ? MobCategory.MONSTER : w != null && w.wet() ? MobCategory.WATER_CREATURE : MobCategory.CREATURE;
    }

    static void register() {
        for (Map.Entry<EntityType<?>, EntityDefinition> e : CarriedTypes.all().entrySet()) {
            Life.Wild w = e.getValue().life().wild();
            if (w == null) continue;
            if (w.chunks() > 0) {
                SCATTERED.add(e.getKey());
                continue;
            }
            @SuppressWarnings("unchecked")
            EntityType<CarriedMob> type = (EntityType<CarriedMob>) e.getKey();
            SpawnPlacements.register(type, w.lava() ? SpawnPlacementTypes.IN_LAVA : w.water() ? SpawnPlacementTypes.IN_WATER : SpawnPlacementTypes.ON_GROUND, Heightmap.Types.MOTION_BLOCKING_NO_LEAVES,
                    (t, level, reason, pos, random) -> problem(w, level, pos, random) == null);
            BiomeModifications.addSpawn(c -> lives(w, c.getBiomeHolder()), category(e.getValue()), type, w.weight(), w.least(), w.most());
        }
        if (SCATTERED.isEmpty()) return;
        // A tick later: the land around it is ready then, and entities may come in
        ServerChunkEvents.CHUNK_GENERATE.register((level, chunk) -> Effects.later(level, 0.05f, () -> scatter(level, chunk, SCATTERED)));
        if (SCATTERED.stream().anyMatch(t -> CarriedTypes.definition(t).life().wild().old())) {
            ServerChunkEvents.CHUNK_LOAD.register((level, chunk, isNew) -> Effects.later(level, 1, () -> fill(level, chunk, 0)));
        }
    }

    /** Land that was there before this scenery gets it once: each chunk remembers which it has had. Where players spend their time it stays away. */
    private static void fill(ServerLevel level, LevelChunk chunk, int waited) {
        if (level.getChunkSource().getChunkNow(chunk.getPos().getMinBlockX() >> 4, chunk.getPos().getMinBlockZ() >> 4) != chunk) return;
        List<EntityType<?>> missing = SCATTERED.stream().filter(t -> CarriedTypes.definition(t).life().wild().old() && !had(chunk).contains(CarriedTypes.definition(t).id().toString())).toList();
        if (missing.isEmpty()) return;
        BlockPos corner = new BlockPos(chunk.getPos().getMinBlockX(), level.getMinY(), chunk.getPos().getMinBlockZ());
        if (!level.areEntitiesLoaded(ChunkPos.pack(corner))) {      // what stands there already comes in later than the blocks
            if (waited < 60) Effects.later(level, 1, () -> fill(level, chunk, waited + 1));
            return;
        }
        AABB here = new AABB(corner.getX(), level.getMinY(), corner.getZ(), corner.getX() + 16, level.getMaxY() + 1, corner.getZ() + 16);
        boolean lived = chunk.getInhabitedTime() > LIVED;
        scatter(level, chunk, missing.stream().filter(t -> !lived && level.getEntities(t, here, e -> true).isEmpty()).toList());
        had(level, chunk, missing);
    }

    private static List<String> had(LevelChunk chunk) {
        List<String> had = chunk.getAttached(McForAll.SCATTERED);
        return had == null ? List.of() : had;
    }

    private static void had(ServerLevel level, LevelChunk chunk, List<EntityType<?>> more) {
        List<String> all = new ArrayList<>(had(chunk));
        for (EntityType<?> t : more) {
            String id = CarriedTypes.definition(t).id().toString();
            if (CarriedTypes.definition(t).life().wild().old() && !all.contains(id)) all.add(id);
        }
        if (all.size() > had(chunk).size()) chunk.setAttached(McForAll.SCATTERED, List.copyOf(all));
    }

    /** Scenery on new land, always at the same places for the same seed of the world. */
    private static void scatter(ServerLevel level, LevelChunk chunk, List<EntityType<?>> types) {
        int x = chunk.getPos().getMinBlockX(), z = chunk.getPos().getMinBlockZ();
        if (!level.hasChunk(x >> 4, z >> 4)) return;
        had(level, chunk, types);
        for (EntityType<?> type : types) {
            EntityDefinition d = CarriedTypes.definition(type);
            Life.Wild w = d.life().wild();
            RandomSource random = RandomSource.create(level.getSeed() + x * 341873128712L + z * 132897987541L + d.id().toString().hashCode());
            random.nextInt();                          // the first one hardly differs between seeds that are close
            if (random.nextDouble() * w.chunks() >= 1) continue;
            int count = w.least() + random.nextInt(w.most() - w.least() + 1);
            int[] solid = d.solid();
            int wide = Math.clamp(solid != null ? Math.max(solid[0], solid[2]) : Mth.ceil(d.width() - 0.25), 1, 15);
            for (int i = 0, tries = 0; i < count && tries < 12 * count; tries++) {
                int bx = x + random.nextInt(17 - wide), bz = z + random.nextInt(17 - wide);
                BlockPos at = floor(level, w, bx, bz, random);
                if (at == null || !lives(w, level.getBiome(at)) || room(level, w, at, wide, d.height()) != null) continue;
                Vec3 middle = new Vec3(bx + wide / 2.0, at.getY(), bz + wide / 2.0);
                if (PlacingItem.put(level, type, middle, random.nextInt(4) * 90f, EntitySpawnReason.CHUNK_GENERATION) != null) i++;
            }
        }
    }

    /** The first block above the ground there: of the land, of the bottom of the water, or of a cave somewhere below. */
    private static BlockPos floor(ServerLevel level, Life.Wild w, int x, int z, RandomSource random) {
        int top = level.getHeight(w.water() ? Heightmap.Types.OCEAN_FLOOR : Heightmap.Types.MOTION_BLOCKING_NO_LEAVES, x, z);
        if (!w.cave()) return new BlockPos(x, top, z);
        int low = Math.max(w.low(), level.getMinY() + 1), high = Math.min(w.high(), top - 6);
        if (high <= low) return null;
        BlockPos.MutableBlockPos at = new BlockPos.MutableBlockPos(x, low + random.nextInt(high - low), z);
        for (int i = 0; i < 40 && at.getY() > low; i++, at.move(0, -1, 0)) {
            if (level.getBlockState(at).isAir() && !level.getBlockState(at.below()).isAir()) return at.immutable();
        }
        return null;
    }

    /** Why something this wide and high does not stand here on flat, open ground, or null when it can. pos: its lowest corner. */
    private static String room(ServerLevel level, Life.Wild w, BlockPos pos, int wide, double high) {
        if (pos.getY() < w.low() || pos.getY() > w.high()) return "it stands between height " + w.low() + " and " + w.high();
        for (BlockPos at : BlockPos.betweenClosed(pos, pos.offset(wide - 1, 0, wide - 1))) {
            BlockState ground = level.getBlockState(at.below());
            if (!ground.isFaceSturdy(level, at.below(), Direction.UP) || ground.is(BlockTags.LOGS) || ground.is(BlockTags.LEAVES)) return "the ground is not flat enough";
        }
        for (BlockPos at : BlockPos.betweenClosed(pos, pos.offset(wide - 1, Math.max(0, Mth.ceil(high) - 1), wide - 1))) {
            if (!level.getBlockState(at).getCollisionShape(level, at).isEmpty()) return "there is no room for it";
            if (w.water() ? at.getY() == pos.getY() && !level.getFluidState(at).is(FluidTags.WATER) : !level.getFluidState(at).isEmpty()) return w.water() ? "there is no water here" : "it would stand in water";
        }
        if (w.cave() && level.canSeeSky(pos)) return "it is not under the ground";
        return null;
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
        if (w.wet() && !w.in(level.getFluidState(pos))) return "there is no " + (w.lava() ? "lava" : "water") + " here";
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
                Life.Wild one = new Life.Wild(List.of(name), 1, 1, 1, false, "any", 0, 0, false, false, 0, false, false);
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
        if (w.chunks() > 0) {
            int wide = d.solid() != null ? Math.max(d.solid()[0], d.solid()[2]) : Math.max(1, Mth.ceil(d.width() - 0.25));
            String why = lives(w, here) ? room(level, w, pos, wide, d.height()) : "it does not stand in " + here.unwrapKey().orElseThrow().identifier().getPath();
            return d.id() + " stands in one of " + w.chunks() + (w.old() ? " chunks, in " : " new chunks, in ") + names.size() + " biomes: " + String.join(", ", names) + ". At this place: " + (why == null ? "yes" : "no, " + why);
        }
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
