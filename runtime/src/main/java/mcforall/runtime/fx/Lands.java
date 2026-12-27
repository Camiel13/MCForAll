package mcforall.runtime.fx;

import com.mojang.brigadier.exceptions.CommandSyntaxException;
import mcforall.runtime.McForAll;
import net.minecraft.commands.arguments.blocks.BlockStateParser;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.tags.TagKey;
import net.minecraft.util.RandomSource;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.Property;
import net.minecraft.world.level.gamerules.GameRules;
import net.minecraft.world.phys.Vec3;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Set;
import java.util.function.Predicate;

/** Turns the surface around a place into something else, from the middle to the edge. */
final class Lands {
    private static final int MOST = 400;                 // columns in one tick
    private static final float RAGGED = 1.5f;            // blocks that the edge goes in and out

    /** {@code given}: the properties that somebody wrote down; the others stay as they were. */
    private record Into(BlockState state, Set<Property<?>> given) {}

    private record Change(Predicate<BlockState> what, List<Into> into) {}

    private record Column(int x, int z, float far) {}

    private Lands() {}

    static void turn(ServerLevel level, Part.Land land, Vec3 at, float scale) {
        if (!level.getGameRules().get(GameRules.MOB_GRIEFING)) return;
        List<Change> changes = new ArrayList<>();
        List<Into> lies = new ArrayList<>();
        for (Part.Change c : land.becomes()) {
            List<Into> into = c.into().stream().map(n -> read(level, n)).filter(i -> i != null).toList();
            if (into.isEmpty()) continue;
            if (c.what().equals("minecraft:air") || c.what().equals("air")) lies.addAll(into);
            else changes.add(new Change(what(c.what()), into));
        }
        float radius = land.radius() * scale;
        int x0 = (int) Math.floor(at.x), y0 = (int) Math.floor(at.y), z0 = (int) Math.floor(at.z), r = (int) Math.ceil(radius);
        RandomSource random = level.getRandom();
        List<Column> columns = new ArrayList<>();
        for (int x = -r; x <= r; x++) {
            for (int z = -r; z <= r; z++) {
                float far = (float) Math.hypot(x0 + x + 0.5 - at.x, z0 + z + 0.5 - at.z);
                if (far + (radius > 3 ? random.nextFloat() * RAGGED : 0) <= radius) columns.add(new Column(x0 + x, z0 + z, far));
            }
        }
        columns.sort(Comparator.comparingDouble(Column::far));
        go(level, land, changes, lies, columns, y0, 0, 0, radius);
    }

    private static void go(ServerLevel level, Part.Land land, List<Change> changes, List<Into> lies, List<Column> columns, int y0, int done, int tick, float radius) {
        float reach = land.seconds() <= 0 ? radius : radius * Math.min(1, (tick + 1) / (land.seconds() * 20));
        for (int n = 0; done < columns.size() && n < MOST && columns.get(done).far() <= reach; n++) column(level, land, changes, lies, columns.get(done++), y0);
        int next = done;
        if (done < columns.size()) Effects.later(level, 0.05f, () -> go(level, land, changes, lies, columns, y0, next, tick + 1, radius));
    }

    private static void column(ServerLevel level, Part.Land land, List<Change> changes, List<Into> lies, Column c, int y0) {
        BlockPos.MutableBlockPos p = new BlockPos.MutableBlockPos(c.x(), y0, c.z());
        if (!level.isLoaded(p)) return;
        RandomSource random = level.getRandom();
        boolean covered = lies.isEmpty();
        for (int y = y0 + land.high(); y >= y0 - land.high(); y--) {
            p.setY(y);
            BlockState now = level.getBlockState(p);
            if (now.isAir()) {
                if (covered || !level.getBlockState(p.below()).blocksMotion()) continue;
                covered = true;
                put(level, p, now, lies, land.chance(), random);
                continue;
            }
            for (Change change : changes) {
                if (!change.what().test(now) || !open(level, p)) continue;
                put(level, p, now, change.into(), land.chance(), random);
                break;
            }
        }
    }

    private static void put(ServerLevel level, BlockPos p, BlockState now, List<Into> into, float chance, RandomSource random) {
        if (random.nextFloat() >= chance) return;
        Into one = into.get(random.nextInt(into.size()));
        BlockState next = one.state();
        for (Property<?> property : now.getProperties()) if (!one.given().contains(property)) next = keep(next, now, property);
        if (next != now && (next.isAir() || next.canSurvive(level, p))) level.setBlock(p.immutable(), next, Block.UPDATE_ALL);
    }

    private static <T extends Comparable<T>> BlockState keep(BlockState next, BlockState now, Property<T> property) {
        return next.hasProperty(property) ? next.setValue(property, now.getValue(property)) : next;
    }

    /** Whether one of its sides can be seen. */
    private static boolean open(ServerLevel level, BlockPos p) {
        for (Direction d : Direction.values()) {
            BlockPos next = p.relative(d);
            BlockState beside = level.getBlockState(next);
            if (!beside.canOcclude() || !beside.isCollisionShapeFullBlock(level, next)) return true;
        }
        return false;
    }

    private static Predicate<BlockState> what(String name) {
        if (name.startsWith("#")) {
            TagKey<Block> tag = TagKey.create(Registries.BLOCK, Identifier.parse(name.substring(1)));
            return s -> s.is(tag);
        }
        Block block = net.minecraft.core.registries.BuiltInRegistries.BLOCK.getValue(Identifier.parse(name));
        return block == Blocks.AIR ? s -> false : s -> s.is(block);
    }

    private static Into read(ServerLevel level, String name) {
        try {
            BlockStateParser.BlockResult found = BlockStateParser.parseForBlock(level.holderLookup(Registries.BLOCK), name, false);
            return new Into(found.blockState(), found.properties().keySet());
        } catch (CommandSyntaxException e) {
            McForAll.LOGGER.warn("fx.land: this version of the game has no block {}", name);
            return null;
        }
    }
}
