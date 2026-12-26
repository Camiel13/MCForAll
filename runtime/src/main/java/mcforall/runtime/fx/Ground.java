package mcforall.runtime.fx;

import net.minecraft.core.BlockPos;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.phys.Vec3;

/** Where something comes out of the ground: the surface above a place that is in a block, or below one that is in the air. */
public final class Ground {
    private static final int FAR = 16;

    private Ground() {}

    /** The surface at this place, or null when there is none within 16 blocks. Water and lava have one too. */
    public static Vec3 at(Level level, Vec3 place) {
        BlockPos pos = BlockPos.containing(place);
        double inside = top(level, pos);
        if (inside > place.y + 1e-3) {                     // in something: up, until there is room
            for (int i = 0; i <= FAR; i++, pos = pos.above()) {
                double above = top(level, pos.above());
                if (above <= pos.getY() + 1) return new Vec3(place.x, top(level, pos), place.z);
            }
            return null;
        }
        for (int i = 0; i <= FAR; i++, pos = pos.below()) {
            double top = top(level, pos);
            if (top > pos.getY()) return new Vec3(place.x, top, place.z);
        }
        return null;
    }

    /** Whether this place is inside a block that fills its whole place, so that nobody sees what comes out of it. */
    public static boolean buried(Level level, Vec3 place) {
        BlockPos pos = BlockPos.containing(place);
        return level.getBlockState(pos).isCollisionShapeFullBlock(level, pos);
    }

    /** How high what is in this place reaches, or its foot when there is nothing. */
    private static double top(Level level, BlockPos pos) {
        BlockState block = level.getBlockState(pos);
        var shape = block.getCollisionShape(level, pos);
        double top = shape.isEmpty() ? 0 : Math.min(1, shape.max(net.minecraft.core.Direction.Axis.Y));
        if (!block.getFluidState().isEmpty()) top = Math.max(top, block.getFluidState().getHeight(level, pos));
        return pos.getY() + top;
    }
}
