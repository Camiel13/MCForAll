package mcforall.runtime;

import net.minecraft.core.BlockPos;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.util.Mth;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.storage.ValueInput;
import net.minecraft.world.level.storage.ValueOutput;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/**
 * What makes a piece of scenery solid: invisible barrier blocks where there was air, which every kind of client knows. They
 * go along when it is put elsewhere, and go away with it. It remembers which ones it made, and touches no others.
 */
final class Scenery {
    private static final int EVERY = 20;
    private final Set<BlockPos> made = new HashSet<>();
    private boolean looked;

    /** Call every tick, on the server. */
    void tick(CarriedMob mob, ServerLevel level) {
        int[] solid = mob.definition().solid();
        if (solid == null || looked && mob.tickCount % EVERY != 0) return;
        looked = true;
        Set<BlockPos> wanted = cells(mob, solid);
        for (BlockPos old : List.copyOf(made)) if (!wanted.contains(old)) clear(level, old);
        for (BlockPos pos : wanted) {
            if (level.isLoaded(pos) && level.getBlockState(pos).isAir()) {
                level.setBlockAndUpdate(pos, Blocks.BARRIER.defaultBlockState());
                made.add(pos);
            }
        }
    }

    /** The blocks that it fills: wide, high and deep, turned with it by quarters. */
    static Set<BlockPos> cells(CarriedMob mob, int[] solid) {
        boolean across = Math.abs(Mth.wrapDegrees(mob.getYRot())) % 180 > 45 && Math.abs(Mth.wrapDegrees(mob.getYRot())) % 180 < 135;
        int wide = across ? solid[2] : solid[0], deep = across ? solid[0] : solid[2];
        int x = (int) Math.round(mob.getX() - wide / 2.0), y = Mth.floor(mob.getY() + 0.01), z = (int) Math.round(mob.getZ() - deep / 2.0);
        Set<BlockPos> out = new HashSet<>();
        for (int i = 0; i < wide; i++) for (int j = 0; j < solid[1]; j++) for (int k = 0; k < deep; k++) out.add(new BlockPos(x + i, y + j, z + k));
        return out;
    }

    private void clear(ServerLevel level, BlockPos pos) {
        if (level.getBlockState(pos).is(Blocks.BARRIER)) level.removeBlock(pos, false);
        made.remove(pos);
    }

    void gone(ServerLevel level) {
        for (BlockPos pos : List.copyOf(made)) clear(level, pos);
    }

    void save(ValueOutput out) {
        if (!made.isEmpty()) out.store("mcforall_solid", BlockPos.CODEC.listOf(), new ArrayList<>(made));
    }

    void load(ValueInput in) {
        in.read("mcforall_solid", BlockPos.CODEC.listOf()).ifPresent(made::addAll);
    }
}
