package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import net.minecraft.core.BlockPos;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.tags.FluidTags;
import net.minecraft.util.Mth;
import net.minecraft.util.RandomSource;
import net.minecraft.world.entity.MoverType;
import net.minecraft.world.entity.player.Input;
import net.minecraft.world.level.ClipContext;
import net.minecraft.world.level.levelgen.Heightmap;
import net.minecraft.world.level.pathfinder.PathType;
import net.minecraft.world.phys.HitResult;
import net.minecraft.world.phys.Vec3;

/**
 * Swimming: in water that is deep enough the server moves the creature in every direction, or over the surface. In
 * shallow water and on land it walks, gasps or lies still, as {@code land} says. It never drowns.
 */
public final class Swim implements Behavior {
    private static final int GASPS = 20 * 15, STALLED = 40, DEEP = 48;

    private final CarriedMob mob;
    private final double speed, sink;                    // blocks per tick; how much of its height lies under water at the surface
    private final float turn;                            // degrees per tick
    private final boolean surface, gasps, walks;
    private Vec3 goal, last;
    private double pace;
    private int dry, hop, stalled;
    private boolean in;

    Swim(CarriedMob mob, Behaviors.Params p) {
        this.mob = mob;
        speed = Behaviors.clampFinite(p.number("speed", 4), 4, 0.2, 40) / 20;
        turn = (float) Behaviors.clampFinite(p.number("turn", 180), 180, 10, 1080) / 20;
        sink = Behaviors.clampFinite(p.number("sink", 0.4), 0.4, 0.05, 0.95);
        surface = p.flag("surface", false);
        String land = p.text("land", "walk");
        gasps = land.equals("gasp");
        walks = land.equals("walk");
        mob.swim(this);
        mob.setPathfindingMalus(PathType.WATER, 0);
        mob.setPathfindingMalus(PathType.WATER_BORDER, 0);
    }

    /** In water deep enough to swim, and not flying over it: the server moves it. */
    public boolean swimming() {
        return in && (mob.flight() == null || !mob.flight().airborne());
    }

    /** Whether it can go on land by itself. */
    public boolean walks() {
        return walks;
    }

    public double speed() {
        return speed;
    }

    /** Swim to a place, at a share of its top speed. Out of the water, or into the ground, it comes as near as it can. */
    public void goTo(Vec3 at, double share) {
        if (!Behaviors.finite(at)) return;
        if (goal == null || goal.distanceToSqr(at) > 1) stalled = 0;
        goal = at;
        pace = speed * Behaviors.clampFinite(share, 0.5, 0.05, 2);
    }

    /** Lie still in the water. */
    public void rest() {
        goal = null;
    }

    /** It is there, or it gets no further. */
    public boolean arrived() {
        if (goal == null || stalled > STALLED) return true;
        Vec3 to = goal.subtract(mob.position());
        return (surface ? to.horizontalDistance() : to.length()) < 0.6 + mob.getBbWidth() / 2;
    }

    private boolean water(BlockPos at) {
        return mob.level().hasChunkAt(at) && mob.level().getFluidState(at).is(FluidTags.WATER);
    }

    /** Height of the water that this place lies in, or NaN when it is dry. */
    private double top(Vec3 at) {
        BlockPos.MutableBlockPos p = new BlockPos.MutableBlockPos(Mth.floor(at.x), Mth.floor(at.y + 0.05), Mth.floor(at.z));
        if (!water(p)) return Double.NaN;
        for (int i = 0; i < DEEP && water(p.above()); i++) p.move(0, 1, 0);
        return p.getY() + mob.level().getFluidState(p).getHeight(mob.level(), p);
    }

    @Override
    public void tick(CarriedMob mob) {
        mob.setAirSupply(mob.getMaxAirSupply());
        Vec3 at = mob.position();
        if (!Behaviors.finite(at) || mob.isDeadOrDying()) return;
        double top = top(at), need = (surface ? sink : 0.5) * mob.getBbHeight();
        boolean was = in;
        in = !Double.isNaN(top) && top - at.y > need * (in ? 0.3 : 0.8);
        if (in != was) {
            goal = null;
            mob.getNavigation().stop();
            mob.resetFallDistance();
            mob.goOn();                                    // somebody sent it somewhere: the other half goes another way
        }
        if (in) {
            dry = 0;
            stalled = goal != null && last != null && last.distanceToSqr(at) < 0.0009 ? stalled + 1 : 0;
        } else if (gasps && Double.isNaN(top)) {
            gasp();
        }
        last = at;
    }

    /** A fish on land jumps about, towards water when that is near, and dries out. */
    private void gasp() {
        if (mob.onGround() && --hop <= 0) {
            RandomSource r = mob.getRandom();
            Vec3 way = nearWater(4);
            double a = way == null ? r.nextDouble() * Math.PI * 2 : Math.atan2(way.z - mob.getZ(), way.x - mob.getX());
            mob.setDeltaMovement(Math.cos(a) * 0.16, 0.34, Math.sin(a) * 0.16);
            face(mob, r.nextDouble() * 360, 180);
            hop = 8 + r.nextInt(12);
        }
        if (++dry > GASPS && dry % 20 == 0 && mob.level() instanceof ServerLevel level) mob.hurtServer(level, mob.damageSources().dryOut(), 1);
    }

    /** Move one tick through the water. Called by the creature instead of walking. */
    public void travel() {
        Vec3 want = Vec3.ZERO;
        if (goal != null) {
            Vec3 to = goal.subtract(mob.position());
            if (surface) to = to.multiply(1, 0, 1);
            double d = to.length();
            if (Behaviors.finite(d) && d > 0.05) want = to.scale(Math.min(pace, d * 0.12) / d);
        }
        move(want, walks && goal != null && mob.horizontalCollision && Double.isNaN(top(goal)));
        face(mob, want.horizontalDistance() > 0.02 ? Math.toDegrees(Math.atan2(-want.x, want.z)) : mob.getYRot(), turn);
    }

    /** Swim as a rider steers: where the rider looks, jump to rise. On the surface it stays there. */
    public void steer(Input input, float yaw, float pitch, double share) {
        double fast = speed * Behaviors.clampFinite(share, 1, 0.05, 10) * (input.sprint() ? 1.5 : 1);
        Vec3 look = Vec3.directionFromRotation(surface ? 0 : Math.clamp(pitch, -60, 60), yaw);
        Vec3 want = input.forward() ? look.scale(fast) : input.backward() ? look.scale(-fast * 0.4) : Vec3.ZERO;
        if (input.jump() && !surface) want = new Vec3(want.x, Math.max(want.y, fast * 0.6), want.z);
        goal = null;
        move(want, walks && input.forward());
        face(mob, yaw, turn);
    }

    private void move(Vec3 want, boolean ashore) {
        Vec3 at = mob.position(), v = Behaviors.finite(mob.getDeltaMovement()) ? mob.getDeltaMovement() : Vec3.ZERO;
        double top = top(at), high = mob.getBbHeight();
        if (Double.isNaN(top)) top = at.y;
        if (surface) want = new Vec3(want.x, Math.clamp((top - sink * high - at.y) * 0.25, -0.15, 0.25), want.z);
        else want = new Vec3(want.x, Math.min(want.y, Math.max(-0.15, (top - high * 0.9 - at.y) * 0.3)), want.z);
        v = v.add(want.subtract(v).scale(0.15));
        // Over the edge of the shore, when there is room above it
        if (ashore && mob.horizontalCollision && top - at.y < high + 0.6
                && mob.level().noCollision(mob, mob.getBoundingBox().move(want.x * 4, 1.3, want.z * 4))) v = new Vec3(v.x, 0.32, v.z);
        mob.setDeltaMovement(v);
        mob.move(MoverType.SELF, v);
        mob.resetFallDistance();
    }

    static void face(CarriedMob mob, double yaw, float turn) {
        if (!Behaviors.finite(yaw)) return;
        float now = Float.isFinite(mob.getYRot()) ? mob.getYRot() : (float) yaw, to = Mth.approachDegrees(now, (float) yaw, turn);
        mob.setYRot(to);
        mob.setYBodyRot(to);
    }

    /** Somewhere in this water that it can swim to in a straight line, not too far from {@code home}, or null. */
    Vec3 somewhere(Vec3 home, double far) {
        RandomSource r = mob.getRandom();
        Vec3 at = mob.position();
        double middle = mob.getBbHeight() / 2;
        for (int i = 0; i < 12; i++) {
            double a = r.nextDouble() * Math.PI * 2, d = 3 + r.nextDouble() * far;
            Vec3 to = at.add(Math.cos(a) * d, surface ? 0 : (r.nextDouble() - 0.5) * 8, Math.sin(a) * d);
            if (home != null && to.distanceToSqr(home) > 48 * 48 || !water(BlockPos.containing(to)) || !water(BlockPos.containing(to.add(0, surface ? 0 : middle, 0)))) continue;
            if (mob.level().clip(new ClipContext(at.add(0, middle, 0), to.add(0, middle, 0), ClipContext.Block.COLLIDER, ClipContext.Fluid.NONE, mob)).getType() == HitResult.Type.MISS) return to;
        }
        return null;
    }

    /** The best of some places to swim to when something comes from there, or null. */
    Vec3 away(Vec3 from) {
        Vec3 best = null;
        for (int i = 0; i < 6; i++) {
            Vec3 to = somewhere(null, 14);
            if (to != null && (best == null || to.distanceToSqr(from) > best.distanceToSqr(from))) best = to;
        }
        return best;
    }

    /** Water nearby to go into, or null. */
    Vec3 nearWater(double far) {
        for (int i = 0; i < 16; i++) {
            Vec3 to = around(far);
            for (int y = 1; y >= -3; y--) {
                BlockPos p = BlockPos.containing(to.x, mob.getY() + y, to.z);
                if (water(p)) return Vec3.atBottomCenterOf(p);
            }
        }
        return null;
    }

    /** Dry ground nearby to climb on, or null. */
    Vec3 nearLand(double far) {
        for (int i = 0; i < 16; i++) {
            Vec3 to = around(far);
            BlockPos column = BlockPos.containing(to);
            if (!mob.level().hasChunkAt(column)) continue;
            BlockPos on = mob.level().getHeightmapPos(Heightmap.Types.MOTION_BLOCKING_NO_LEAVES, column);
            if (mob.level().getFluidState(on.below()).isEmpty() && Math.abs(on.getY() - mob.getY()) < 3) return Vec3.atBottomCenterOf(on);
        }
        return null;
    }

    private Vec3 around(double far) {
        double a = mob.getRandom().nextDouble() * Math.PI * 2, d = 2 + mob.getRandom().nextDouble() * far;
        return mob.position().add(Math.cos(a) * d, 0, Math.sin(a) * d);
    }
}
