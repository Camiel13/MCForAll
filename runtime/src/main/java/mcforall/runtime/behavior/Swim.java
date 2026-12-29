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
import net.minecraft.world.level.material.FluidState;
import net.minecraft.world.level.pathfinder.PathType;
import net.minecraft.world.phys.HitResult;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;

import java.util.ArrayList;
import java.util.List;

/**
 * Swimming, in water, lava or any liquid: where that is deep enough the server moves the creature in every direction, or over the surface. In
 * shallow water and on land it walks, gasps or lies still, as {@code land} says. It never drowns.
 */
public final class Swim implements Behavior {
    private static final int GASPS = 20 * 15, STALLED = 40, DEEP = 48;
    private static final int LEAP = 80, LOOK = 20, SOON = 5, MOST = 500;      // ticks between two searches for a way, also when it suddenly goes elsewhere, and how many places one looks at
    private static final double ELSEWHERE = 4;           // blocks
    private static final double SLIDE = 0.3, AIMS = 0.15; // of what goes another way than its nose, lost in a tick; of its speed, the most that it goes sideways while it looks at somebody
    private static final float LEANS = 4;                // degrees per tick

    private final CarriedMob mob;
    private final double speed, sink;                    // blocks per tick; how much of its height lies under water at the surface
    private final float turn;                            // degrees per tick
    private final boolean surface, gasps, walks;
    private final float tilt;                            // degrees that its body leans up or down at most
    private Vec3 goal, last, planned;                    // planned: the goal that the way is for
    private List<Vec3> way = List.of();                  // places on the way there, empty when it can go straight
    private int looked = -LOOK;
    private float lean;
    private double pace;
    private int dry, hop, stalled;
    private boolean in;
    private Vec3 watched;
    private float flop;                                    // the way that it turns in a jump on land
    private int watches;
    private Vec3 driven;
    private final boolean drifts, any, lava, water;             // it goes any way without turning, as a jellyfish; what it swims in
    private int slips, leapt;                              // ticks in which a push is not braked; ticks of a leap, 0 when there is none

    Swim(CarriedMob mob, Behaviors.Params p) {
        this.mob = mob;
        speed = Behaviors.clampFinite(p.number("speed", 4), 4, 0.2, 40) / 20;
        turn = (float) Behaviors.clampFinite(p.number("turn", 180), 180, 10, 1080) / 20;
        sink = Behaviors.clampFinite(p.number("sink", 0.4), 0.4, 0.05, 0.95);
        surface = p.flag("surface", false);
        tilt = (float) Behaviors.clampFinite(p.number("tilt", 0), 0, 0, 85);
        String land = p.text("land", "walk");
        gasps = land.equals("gasp");
        walks = land.equals("walk");
        drifts = p.flag("drift", false);
        String liquid = p.text("liquid", "water");
        lava = !liquid.equals("water");
        water = !liquid.equals("lava");
        any = liquid.equals("any");
        mob.swim(this);
        if (water) {
            mob.setPathfindingMalus(PathType.WATER, 0);
            mob.setPathfindingMalus(PathType.WATER_BORDER, 0);
        }
        if (lava && mob.fireImmune()) for (PathType t : PathType.values()) if (t.name().contains("LAVA") || t.name().contains("FIRE")) mob.setPathfindingMalus(t, 0);
    }

    /** In water deep enough to swim, and not flying over it: the server moves it. */
    public boolean swimming() {
        return in && (mob.flight() == null || !mob.flight().airborne());
    }

    boolean drifts() {
        return drifts;
    }

    /** It got a push: that goes on for a moment. */
    void slip(int ticks) {
        slips = ticks;
    }

    /** Whether it swims in this. */
    boolean swimsIn(FluidState f) {
        return any ? !f.isEmpty() : lava && f.is(FluidTags.LAVA) || water && f.is(FluidTags.WATER);
    }

    /** Near enough to the surface to jump out. */
    boolean leaps() {
        double top = top(mob.position());
        return in && leapt == 0 && !Double.isNaN(top) && top - mob.getY() < mob.getBbHeight() + 2.5;
    }

    /** Out of the water, this fast: it comes down by itself. */
    void leap(Vec3 v) {
        rest();
        leapt = 1;
        mob.setDeltaMovement(v);
        mob.needsSync = true;
    }

    public boolean leaping() {
        return leapt > 0;
    }

    /** One tick of a leap. */
    public void fly() {
        Vec3 v = Behaviors.finite(mob.getDeltaMovement()) ? mob.getDeltaMovement() : Vec3.ZERO;
        if (Double.isNaN(top(mob.position()))) v = new Vec3(v.x * 0.99, (v.y - mob.getGravity()) * 0.98, v.z * 0.99);
        mob.setDeltaMovement(v);
        mob.move(MoverType.SELF, v);
        mob.resetFallDistance();
        if (v.horizontalDistance() > 0.05) face(mob, Math.toDegrees(Math.atan2(-v.x, v.z)), turn * 2);
        if (++leapt > LEAP || leapt > 4 && mob.onGround() || v.y < 0 && !Double.isNaN(top(mob.position()))) leapt = 0;
    }

    /** The nearest that its feet can come to a place: not above the surface, and only sideways for what stays there. */
    Vec3 reachable(Vec3 to) {
        double top = top(mob.position());
        if (Double.isNaN(top)) return to;
        return new Vec3(to.x, surface ? mob.getY() : Math.min(to.y, top - mob.getBbHeight() * 0.9), to.z);
    }

    /** On dry land, where it can do nothing but jump about. */
    public boolean gasping() {
        return gasps && !in && leapt == 0 && Double.isNaN(top(mob.position()));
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

    /** Look at this one for a moment, instead of where it goes. */
    void look(net.minecraft.world.entity.LivingEntity who) {
        look(who.position());
    }

    void look(Vec3 at) {
        watched = at;
        watches = 3;
    }

    /** For this tick something else says how it moves. */
    void drive(Vec3 v) {
        driven = v;
    }

    /** Lie still in the water. */
    public void rest() {
        goal = planned = null;
        way = List.of();
    }

    /** It is there, or it gets no further. */
    public boolean arrived() {
        if (goal == null || stalled > STALLED) return true;
        Vec3 to = goal.subtract(mob.position());
        return (surface ? to.horizontalDistance() : to.length()) < 0.6 + mob.getBbWidth() / 2;
    }

    private boolean water(BlockPos at) {
        return mob.level().hasChunkAt(at) && swimsIn(mob.level().getFluidState(at));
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
            rest();
            mob.getNavigation().stop();
            mob.resetFallDistance();
            mob.goOn();                                    // somebody sent it somewhere: the other half goes another way
        }
        if (in) {
            dry = 0;
            stalled = goal != null && last != null && last.distanceToSqr(at) < 0.0009 ? stalled + 1 : 0;
        } else if (gasps && leapt == 0 && Double.isNaN(top)) {
            gasp();
        }
        last = at;
        if (tilt > 0) lean(mob);
    }

    /** Its body follows the way that it goes: down when it dives. */
    private void lean(CarriedMob mob) {
        Vec3 v = mob.getDeltaMovement();
        double flat = v.horizontalDistance();
        float want = !swimming() && leapt == 0 || v.length() < 0.03 ? 0 : (float) Math.clamp(Math.toDegrees(Math.atan2(v.y, Math.max(flat, 0.02))), -tilt, tilt);
        lean = Mth.approach(lean, want, LEANS);
        mob.lean(lean);
    }

    /** Whether its body has room here, all of it in water. {@code at}: the middle of its feet. */
    private boolean fits(Vec3 at) {
        double half = mob.getBbHeight() / 2;
        return water(BlockPos.containing(at.x, at.y + (surface ? 0.05 : Math.min(half, 0.5)), at.z)) && mob.level().noCollision(mob, body(at));
    }

    private AABB body(Vec3 at) {
        double r = mob.getBbWidth() / 2 - 0.05;
        return new AABB(at.x - r, at.y + 0.05, at.z - r, at.x + r, at.y + mob.getBbHeight() - 0.05, at.z + r);
    }

    /** Whether it can go from one place to the other in a straight line. */
    private boolean straight(Vec3 from, Vec3 to) {
        Vec3 way = to.subtract(from);
        int steps = Mth.ceil(way.length() / Math.max(0.5, mob.getBbWidth() / 2));
        for (int i = 1; i <= steps; i++) if (!mob.level().noCollision(mob, body(from.add(way.scale((double) i / steps))))) return false;
        return true;
    }

    /** Whether there is water all along that line: over a bank or a sill there is room, but nothing to swim in. */
    private boolean wet(Vec3 from, Vec3 to) {
        Vec3 way = to.subtract(from);
        int steps = Mth.ceil(way.length() / 0.5);
        for (int i = 1; i < steps; i++) if (!water(BlockPos.containing(from.add(way.scale((double) i / steps)).add(0, 0.05, 0)))) return false;
        return true;
    }

    /** Where to go now to come to the goal, around what is in between. */
    private Vec3 next() {
        Vec3 at = mob.position();
        boolean moved = planned == null || planned.distanceToSqr(goal) > 1;
        boolean elsewhere = planned != null && !way.isEmpty() && planned.distanceToSqr(goal) > ELSEWHERE * ELSEWHERE;       // it changed its mind: do not first go on around the old corner
        if (mob.tickCount - looked >= (elsewhere ? SOON : LOOK) && (moved || !way.isEmpty() || stalled > 5) || moved && way.isEmpty() && planned == null) {
            looked = mob.tickCount;
            planned = goal;
            Vec3 to = surface ? new Vec3(goal.x, at.y, goal.z) : goal;
            way = at.distanceToSqr(to) > 64 * 64 || straight(at, to) ? List.of() : search(at, to);
        }
        double near = 0.4 + mob.getBbWidth() / 4;
        while (!way.isEmpty() && (surface ? way.getFirst().subtract(at).horizontalDistance() : way.getFirst().distanceTo(at)) < near) way = way.subList(1, way.size());
        return way.isEmpty() ? goal : way.getFirst();
    }

    private List<Vec3> search(Vec3 at, Vec3 to) {
        Way.Cell from = cell(at), end = cell(to);
        double up = at.y - Math.floor(at.y);
        List<Vec3> all = new ArrayList<>(Way.find(from, end, (x, y, z) -> fits(new Vec3(x + 0.5, y + (surface ? up : 0.1), z + 0.5)), surface, MOST).stream()
                .map(c -> new Vec3(c.x() + 0.5, c.y() + (surface ? up : 0.1), c.z() + 0.5)).toList());
        List<Vec3> out = new ArrayList<>();               // only the corners
        Vec3 here = at;
        while (!all.isEmpty()) {
            int far = all.size() - 1;
            while (far > 0 && !(straight(here, all.get(far)) && wet(here, all.get(far)))) far--;
            out.add(here = all.get(far));
            all = all.subList(far + 1, all.size());
        }
        return out;
    }

    private static Way.Cell cell(Vec3 at) {
        return new Way.Cell(Mth.floor(at.x), Mth.floor(at.y + 0.05), Mth.floor(at.z));
    }

    /** A fish on land jumps about, towards water when that is near, and dries out. */
    private void gasp() {
        if (mob.onGround() && --hop <= 0) {
            RandomSource r = mob.getRandom();
            Vec3 way = nearWater(4);
            double a = way == null ? r.nextDouble() * Math.PI * 2 : Math.atan2(way.z - mob.getZ(), way.x - mob.getX());
            mob.setDeltaMovement(Math.cos(a) * 0.16, 0.34, Math.sin(a) * 0.16);
            flop = mob.getYRot() + (float) (r.nextDouble() - 0.5) * 160;
            hop = 8 + r.nextInt(12);
        }
        if (!mob.onGround()) face(mob, flop, turn);         // it turns while it is in the air, and not at once
        if (++dry > GASPS && dry % 20 == 0 && mob.level() instanceof ServerLevel level) mob.hurtServer(level, mob.damageSources().dryOut(), 1);
    }

    /** Move one tick through the water. Called by the creature instead of walking. */
    public void travel() {
        if (driven != null) {
            Vec3 by = driven;
            driven = null;
            double most = top(mob.position().add(0, by.y, 0));   // not out of the water, unless that is where it goes to
            if (Double.isNaN(most) && by.y > 0) by = by.multiply(1, 0, 1);
            mob.setDeltaMovement(by);
            mob.move(MoverType.SELF, by);
            mob.resetFallDistance();
            face(mob, Math.toDegrees(Math.atan2(-by.x, by.z)), turn * 2);
            return;
        }
        Vec3 want = Vec3.ZERO;
        if (goal != null) {
            Vec3 to = next().subtract(mob.position());
            if (surface) to = to.multiply(1, 0, 1);
            double d = to.length();
            if (Behaviors.finite(d) && d > 0.05) want = to.scale(Math.min(pace, way.size() > 1 ? pace : d * 0.12) / d);
        }
        boolean aims = watches > 0 && --watches >= 0 && watched != null;
        double flat = want.horizontalDistance();
        move(want, walks && goal != null && mob.horizontalCollision && Double.isNaN(top(goal)), aims ? asideAtMost() : flat > 0.04 ? 0 : Math.max(flat, 1e-3));
        if (aims) face(mob, Math.toDegrees(Math.atan2(-(watched.x - mob.getX()), watched.z - mob.getZ())), turn);
        else face(mob, want.horizontalDistance() > 0.02 ? Math.toDegrees(Math.atan2(-want.x, want.z)) : mob.getYRot(), turn);
    }

    /** Swim as a rider steers: where the rider looks, jump to rise. On the surface it stays there. */
    public void steer(Input input, float yaw, float pitch, double share) {
        double fast = speed * Behaviors.clampFinite(share, 1, 0.05, 10) * (input.sprint() ? 1.5 : 1);
        Vec3 look = Vec3.directionFromRotation(surface ? 0 : Math.clamp(pitch, -60, 60), yaw);
        Vec3 want = input.forward() ? look.scale(fast) : input.backward() ? look.scale(-fast * 0.4) : Vec3.ZERO;
        if (input.jump() && !surface) want = new Vec3(want.x, Math.max(want.y, fast * 0.6), want.z);
        goal = null;
        move(want, walks && input.forward(), input.forward() ? 0 : 1);
        face(mob, yaw, turn);
    }

    /** Blocks per tick that it goes sideways or backwards at most while it looks at somebody: something heavy hardly does. */
    private double asideAtMost() {
        return speed * AIMS * 5 / Math.max(5, mob.definition().heavy() * mob.getScale());
    }

    /** aside: blocks per tick that it may go sideways or backwards. */
    private void move(Vec3 want, boolean ashore, double aside) {
        Vec3 at = mob.position(), v = Behaviors.finite(mob.getDeltaMovement()) ? mob.getDeltaMovement() : Vec3.ZERO;
        double top = top(at), high = mob.getBbHeight();
        if (Double.isNaN(top)) top = at.y;
        if (surface) want = new Vec3(want.x, Math.clamp((top - sink * high - at.y) * 0.25, -0.15, 0.25), want.z);
        else want = new Vec3(want.x, Math.min(want.y, Math.max(-0.15, (top - high * 0.9 - at.y) * 0.3)), want.z);
        v = drifts ? v.add(want.subtract(v).scale(0.15)) : Steps.along(mob.getYRot(), v, want, 0.15, slips > 0 || mob.hurtTime > 0 ? 0.15 : SLIDE, aside, mob.gains(speed));
        if (slips > 0) slips--;
        // Over the edge of the shore, when there is room above it
        if (ashore && mob.horizontalCollision && top - at.y < high + 0.6
                && mob.level().noCollision(mob, mob.getBoundingBox().move(want.x * 4, 1.3, want.z * 4))) v = new Vec3(v.x, 0.32, v.z);
        mob.setDeltaMovement(v);
        mob.move(MoverType.SELF, v);
        mob.resetFallDistance();
    }

    static void face(CarriedMob mob, double yaw, float turn) {
        if (!Behaviors.finite(yaw)) return;
        float now = Float.isFinite(mob.getYRot()) ? mob.getYRot() : (float) yaw, to = mob.steer(now, (float) yaw, turn);
        mob.setYRot(to);
        mob.setYBodyRot(to);
    }

    /** Somewhere in this water that it can swim to in a straight line, not too far from {@code home}, or null. */
    Vec3 somewhere(Vec3 home, double far, double within) {
        RandomSource r = mob.getRandom();
        Vec3 at = mob.position();
        double middle = mob.getBbHeight() / 2;
        for (int i = 0; i < 12; i++) {
            double a = r.nextDouble() * Math.PI * 2, d = 3 + r.nextDouble() * far;
            Vec3 to = at.add(Math.cos(a) * d, surface ? 0 : (r.nextDouble() - 0.5) * 8, Math.sin(a) * d);
            if (home != null && to.distanceToSqr(home) > within * within || !water(BlockPos.containing(to)) || !water(BlockPos.containing(to.add(0, surface ? 0 : middle, 0)))) continue;
            if (mob.level().clip(new ClipContext(at.add(0, middle, 0), to.add(0, middle, 0), ClipContext.Block.COLLIDER, ClipContext.Fluid.NONE, mob)).getType() == HitResult.Type.MISS) return to;
        }
        return null;
    }

    /** The best of some places to swim to when something comes from there, or null. */
    Vec3 away(Vec3 from) {
        Vec3 best = null;
        for (int i = 0; i < 6; i++) {
            Vec3 to = somewhere(null, 14, 0);
            if (to != null && (best == null || to.distanceToSqr(from) > best.distanceToSqr(from))) best = to;
        }
        return best;
    }

    /** The nearest place where all of it fits in what it swims in, just below the surface, or null. */
    Vec3 pool(int far) {
        Vec3 from = mob.position(), best = null;
        BlockPos here = mob.blockPosition();
        int high = Mth.ceil(mob.getBbHeight() * (surface ? sink : 0.9));
        for (BlockPos p : BlockPos.betweenClosed(here.offset(-far, -8, -far), here.offset(far, 4, far))) {
            Vec3 at = Vec3.atBottomCenterOf(p);
            double d = at.distanceToSqr(from);
            if (d > far * far || best != null && d >= best.distanceToSqr(from) || !water(p) || !water(p.above(high - 1))) continue;
            if (mob.level().noCollision(mob, body(at))) best = at;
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
