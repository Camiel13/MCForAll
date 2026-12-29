package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import net.minecraft.core.BlockPos;
import net.minecraft.util.Mth;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.levelgen.Heightmap;
import net.minecraft.world.phys.Vec3;

/**
 * Looks ahead for something that flies: along the bend that it would really make, with its wings, whether it touches a tower, a tree or a wall there. Of all ways it takes the one that brings it on with room to spare, and
 * between two things that stand too close it goes with its wings folded.
 */
final class Clearance {
    /** {@code aside}: degrees beside the way to its goal. {@code rise}: blocks up for every block on. {@code free}: how many blocks it gets that way. {@code folds}: blocks from here where its wings have to be in, or
     * -1 when they need not. */
    record Choice(int aside, double rise, double free, double folds) {
        static final Choice STRAIGHT = new Choice(0, 0, Double.MAX_VALUE, -1);
    }

    private static final double STEP = 2, EASES = 8;       // blocks between two looks, and in which it gets into a climb
    private static final double OUT = 10;                  // blocks in which it may still be touching what it touches now
    private static final int[] ASIDE = {0, 12, -12, 25, -25, 40, -40, 55, -55, 75, -75, 95, -95, 125, -125};
    private static final double[] RISE = {0, 0.35, 0.9};
    private static final double[] WINGS = {0, -0.35, 0.35, -0.7, 0.7, -1, 1};
    private static final double ENOUGH = 0.75;             // of how far it looks: then it does not have to fold its wings for more

    private final Level level;
    private final double low, middle, top;                 // of its body and wings, above its feet
    private final double bends;                            // degrees that it turns per block

    /** {@code bends}: degrees that it turns for every block that it flies. */
    Clearance(CarriedMob mob, double bends) {
        level = mob.level();
        double high = mob.getBbHeight();
        low = -Math.min(1.5, high * 0.4);
        middle = high * 0.5;
        top = high + Math.min(1.5, high * 0.4);
        this.bends = Math.max(0.05, bends);
    }

    /** How far it has to look to have time for a bend. */
    double sight(double wide) {
        return Math.clamp(Math.toDegrees(1 / bends) * 1.6 + wide, 10, 56);
    }

    /** The best way on. {@code yaw}: where its nose points. {@code to}: the way to its goal. {@code far}: blocks to its goal. {@code wide, slim}: from its middle to the end of a wing, spread and folded; {@code slim} 0 when it
     * cannot fold them. {@code last}: what it chose before. */
    Choice choose(Vec3 at, double yaw, double to, double far, double wide, double slim, Choice last) {
        double look = Math.min(sight(wide), far);
        if (reach(at, yaw, to, 0, wide, look) >= look) return Choice.STRAIGHT;
        look = Math.min(sight(wide), far + wide);
        Choice best = null;
        double most = -Double.MAX_VALUE;
        for (double rise : RISE) for (int aside : ASIDE) {
            double free = reach(at, yaw, to + aside, rise, wide, look), good = good(free / look, aside, rise, last);
            if (good <= most) continue;
            most = good;
            best = new Choice(aside, rise, free, -1);
        }
        if (slim <= 0 || slim > wide - 1 || best.free() >= look * ENOUGH) return best;
        for (int aside : ASIDE) {
            double free = reach(at, yaw, to + aside, 0, slim, look), good = good(free / look, aside, 0, last) - 12;
            if (good <= most) continue;
            most = good;
            best = new Choice(aside, 0, free, reach(at, yaw, to + aside, 0, wide, look));
        }
        return best;
    }

    private static double good(double share, int aside, double rise, Choice last) {
        return share * 100 - Math.abs(aside) * 0.3 - rise * 28 - (last != null && last.aside() * aside < 0 ? 9 : 0);
    }

    /** Blocks that it gets, {@code far} at most, before its body or a wing touches something when it turns that way as soon as it can. What it touches already does not count until it is free of that. */
    double reach(Vec3 at, double yaw, double to, double rise, double wide, double far) {
        double x = at.x, y = at.y, z = at.z, now = yaw;
        boolean out = false;
        for (double d = 0; d < far; d += STEP) {
            now += Math.clamp(Mth.wrapDegrees(to - now), -bends * STEP, bends * STEP);
            double r = Math.toRadians(now), dx = -Math.sin(r), dz = Math.cos(r);
            x += dx * STEP;
            z += dz * STEP;
            y += rise * STEP * Math.min(1, d / EASES);
            boolean hits = touches(x, y, z, dx, dz, wide);
            if (hits && (out || d > OUT)) return d;
            out |= !hits;
        }
        return far;
    }

    /** Whether it can go from one place to another in one straight line. */
    boolean straight(Vec3 from, Vec3 to, double wide) {
        Vec3 way = to.subtract(from);
        double far = way.length(), flat = way.horizontalDistance();
        double dx = flat < 1e-3 ? 0 : way.x / flat, dz = flat < 1e-3 ? 1 : way.z / flat;
        for (double d = 0; d <= far; d += STEP) {
            Vec3 at = from.lerp(to, d / Math.max(far, 1e-3));
            if (touches(at.x, at.y, at.z, dx, dz, wide)) return false;
        }
        return true;
    }

    private boolean touches(double x, double y, double z, double dx, double dz, double wide) {
        for (double s : WINGS) if (solid(x - dz * wide * s, y, z + dx * wide * s)) return true;
        return false;
    }

    private boolean solid(double x, double y, double z) {
        BlockPos.MutableBlockPos p = new BlockPos.MutableBlockPos(x, y + low, z);
        if (!level.hasChunkAt(p) || level.getHeight(Heightmap.Types.MOTION_BLOCKING, p.getX(), p.getZ()) <= p.getY()) return false;
        for (double up : new double[]{low, middle, top}) {
            p.setY(Mth.floor(y + up));
            if (!level.getBlockState(p).getCollisionShape(level, p).isEmpty()) return true;
        }
        return false;
    }
}
