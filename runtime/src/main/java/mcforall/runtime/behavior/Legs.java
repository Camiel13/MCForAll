package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import net.minecraft.core.BlockPos;
import net.minecraft.world.level.pathfinder.Path;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;

/** Gets a creature somewhere on foot: straight on when nothing is in between, around it when there is, and over it when that does not help. */
final class Legs {
    private static final int THINK = 5, PATH = 10;         // ticks between two looks whether it is free ahead, and between two looks for a way

    private final CarriedMob mob;
    private int path, hops;
    private boolean direct;
    private Vec3 mark, aimed;
    int slow;                                              // how often in a row it hardly came further
    boolean cut;                                           // no way leads there

    Legs(CarriedMob mob) {
        this.mob = mob;
    }

    /** As if it had not walked yet. */
    void fresh() {
        path = hops = 0;
        here();
    }

    /** It is where it wants to be. */
    void here() {
        slow = 0;
        cut = false;
        mark = mob.position();
    }

    private float yaw(Vec3 to) {
        return (float) Math.toDegrees(Math.atan2(-(to.x - mob.getX()), to.z - mob.getZ()));
    }

    /** Whether there is room and ground for a step that way. */
    boolean steps(double ahead, double aside, float yaw) {
        double r = Math.toRadians(yaw), x = -Math.sin(r) * ahead + Math.cos(r) * aside, z = Math.cos(r) * ahead + Math.sin(r) * aside, n = Math.hypot(x, z), far = 0.6 + mob.getBbWidth() * 0.3;
        if (n < 1e-3) return true;
        AABB there = mob.getBoundingBox().move(x / n * far, mob.maxUpStep() + 0.05, z / n * far);
        return mob.level().noCollision(mob, there) && !mob.level().noCollision(mob, there.move(0, -mob.maxUpStep() - 1.6, 0))
                && mob.level().getFluidState(BlockPos.containing(there.getCenter().x, mob.getY() - 0.5, there.getCenter().z)).isEmpty();
    }

    /** Whether it can walk there, or the next blocks of that, in a straight line. */
    boolean straight(Vec3 there) {
        Vec3 way = there.subtract(mob.position()).multiply(1, 0, 1);
        double d = way.length(), up = mob.maxUpStep(), y = 0, deep = up + (there.y < mob.getY() - 1 ? 3 : 1.2);      // it jumps down to who is below it
        if (d < 1e-3) return true;
        for (double far = 0.7; far < Math.min(d, 7); far += 0.7) {
            AABB body = mob.getBoundingBox().deflate(0.02, 0, 0.02).move(way.x / d * far, y + up + 0.02, way.z / d * far);
            if (!mob.level().noCollision(mob, body)) return false;
            double down = 0;
            while (down < deep && mob.level().noCollision(mob, body.move(0, -down - 0.25, 0))) down += 0.25;
            if (down >= deep || !mob.level().getFluidState(BlockPos.containing(body.getCenter().x, body.minY - down - 0.3, body.getCenter().z)).isEmpty()) return false;
            y += up - down;
        }
        return Math.abs(there.y - mob.getY() - y) < 2.5 || d > 7;
    }

    /** Over land to {@code there}, which is {@code target} or a place near it. When it hardly comes further in half a second it tries something else, and something more daring every time. */
    void follow(Vec3 target, Vec3 there, double speed) {
        if ((mob.tickCount + mob.getId()) % THINK == 0) direct = slow < 2 && mob.onGround() && straight(there);
        if (direct) {                                      // nothing in between: no steps from block to block, but straight at them
            mob.getNavigation().stop();
            mob.steps().step(1, 0, speed, yaw(there));
            path = 0;
        } else if (mob.getNavigation().isDone() && mob.onGround() && slow < 2) {                                   // no way there, such as to something very far: straight on then
            float yaw = yaw(there);
            boolean free = steps(1, 0, yaw);
            mob.steps().step(free ? 1 : 0, 0, speed, yaw);
        } else mob.steps().still();
        if ((mob.tickCount + mob.getId()) % PATH == 0) {
            Vec3 at = mob.position();
            boolean gets = at.subtract(mark).horizontalDistance() > 0.35 || Math.abs(at.y - mark.y) > 0.5 || !mob.onGround();
            slow = gets ? Math.max(0, slow - 1) : slow + 1;
            mark = at;
            if (slow >= 2 && slow % 2 == 0) hop(target);
        }
        if (direct) {
            cut = false;
            return;
        }
        if (--path > 0 && !(mob.getNavigation().isDone() && path < PATH - 4) && (aimed == null || aimed.distanceToSqr(there) < 9)) return;
        path = PATH * 2;
        aimed = there;
        Vec3 to = there;
        if (slow >= 3) {                                   // not straight at them: to a place beside them
            double a = mob.getRandom().nextDouble() * Math.PI * 2, r = 3 + mob.getBbWidth() * 2;
            to = there.add(Math.cos(a) * r, 0, Math.sin(a) * r);
        }
        Path way = mob.getNavigation().createPath(BlockPos.containing(to), 1);
        cut = way == null || !way.canReach();
        while (way != null && way.getNextNodeIndex() + 1 < way.getNodeCount()) {                             // a way begins where it stands: not back to that
            Vec3 at = mob.position(), one = way.getEntityPosAtNode(mob, way.getNextNodeIndex()), two = way.getEntityPosAtNode(mob, way.getNextNodeIndex() + 1);
            if (Math.abs(one.y - at.y) > 0.6 || Math.abs(two.y - at.y) > 0.6 || one.subtract(at).horizontalDistance() > 1 + mob.getBbWidth() / 2
                    || one.subtract(at).multiply(1, 0, 1).dot(two.subtract(one)) > 0) break;
            way.advance();
        }
        if (way != null) mob.getNavigation().moveTo(way, speed);
        // At the end of a way that does not come there
        if (cut && mob.getNavigation().isDone() && mob.onGround() && ++hops % 2 == 0) hop(target);
    }

    /** A jump to the best place that its legs can reach: over a ledge, out of a hole, across a gap. */
    private void hop(Vec3 target) {
        if (!mob.onGround()) return;
        Vec3 at = mob.position();
        boolean anywhere = slow >= 4;                      // nearer did not work: any other place then
        double best = at.distanceTo(target) + (anywhere ? 4 : -0.7), high = Math.min(4, 1.3 + mob.getBbHeight() * 0.6);
        Vec3 spot = null;
        float yaw = yaw(target);
        for (int turn : new int[]{0, 25, -25, 55, -55, 85, -85}) {
            double r = Math.toRadians(yaw + (anywhere ? turn * 2 + mob.getRandom().nextInt(20) : turn));
            for (double far = 1.5 + mob.getBbWidth() * 0.5; far <= 3.5 + mob.getBbWidth(); far += 1) {
                double x = at.x - Math.sin(r) * far, z = at.z + Math.cos(r) * far;
                for (double y = Math.floor(at.y + high); y >= at.y - 5; y--) {
                    AABB body = mob.getBoundingBox().move(x - at.x, y - at.y + 0.02, z - at.z);
                    if (!mob.level().noCollision(mob, body)) break;
                    if (mob.level().noCollision(mob, body.move(0, -1, 0))) continue;
                    Vec3 there = new Vec3(x, y, z);
                    // The room above it: it goes up first
                    double d = there.distanceTo(target);
                    if (d < best && mob.level().noCollision(mob, mob.getBoundingBox().move(0, Math.max(0.6, y - at.y + 0.5), 0))) {
                        best = d;
                        spot = there;
                    }
                    break;
                }
            }
        }
        if (spot == null) return;
        Vec3 way = spot.subtract(at);
        int ticks = 11 + (int) (Math.max(0, way.y) * 3);
        double[] v = Cast.speeds(way.horizontalDistance(), way.y + 0.3, ticks, mob.getGravity());
        double flat = Math.max(1e-3, way.horizontalDistance());
        mob.getNavigation().stop();
        path = ticks;
        mob.setOnGround(false);
        mob.setDeltaMovement(way.x / flat * v[0], v[1], way.z / flat * v[0]);
        mob.needsSync = true;
    }
}
