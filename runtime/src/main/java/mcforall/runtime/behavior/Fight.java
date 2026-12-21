package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.ai.goal.Goal;
import net.minecraft.world.phys.Vec3;

import java.util.EnumSet;
import java.util.List;

/**
 * Fights its target with the attacks it has: the first one that fits the distance and is ready. Between attacks it
 * walks up to the target, or flies when it can and the target is far, above it, or cannot be reached on foot.
 */
public final class Fight extends Goal {
    private static final int MAX_STUCK_TICKS = 200;

    private final CarriedMob mob;
    private final List<Attack> attacks;
    private int path;
    private int stuckTicks;
    private LivingEntity lastTarget;
    private Vec3 lastPos;

    public Fight(CarriedMob mob, List<Attack> attacks) {
        this.mob = mob;
        this.attacks = attacks;
        setFlags(EnumSet.of(Flag.MOVE, Flag.LOOK));
    }

    @Override
    public boolean canUse() {
        LivingEntity t = mob.getTarget();
        return t != null && t.isAlive() && !t.isRemoved() && !mob.trusts(t) && !mob.isVehicle() && !mob.isDeadOrDying();
    }

    @Override
    public boolean requiresUpdateEveryTick() {
        return true;
    }

    @Override
    public void stop() {
        path = 0;
        stuckTicks = 0;
        lastTarget = null;
        lastPos = null;
        mob.getNavigation().stop();
        Flight f = mob.flight();
        if (f != null && f.state() == Flight.State.AIR) f.hover();
    }

    @Override
    public void tick() {
        LivingEntity target = mob.getTarget();
        if (target == null || !target.isAlive() || target.isRemoved() || mob.trusts(target)
                || !Behaviors.finite(target.position()) || !Behaviors.finite(mob.position())) {
            mob.setTarget(null);
            return;
        }
        if (target != lastTarget) {
            lastTarget = target;
            lastPos = mob.position();
            stuckTicks = 0;
            path = 0;
        }
        mob.getLookControl().setLookAt(target, 40, 40);
        Flight f = mob.flight();
        Flight.State fState = f == null ? Flight.State.GROUND : f.state();
        boolean air = f != null && f.airborne();
        if (attacks.stream().anyMatch(a -> a.running(mob))) {
            stuckTicks = 0;
            mob.getNavigation().stop();
            if (fState == Flight.State.AIR) f.hover();
            return;
        }
        for (Attack a : attacks) {
            if (a.ready(mob) && a.fits(mob, target)) {
                stuckTicks = 0;
                mob.getNavigation().stop();
                if (fState == Flight.State.AIR) f.hover();
                a.start(mob);
                return;
            }
        }
        // Let active takeoff or landing finish instead of overwriting its flight goal
        if (fState == Flight.State.RISING || fState == Flight.State.LANDING) return;

        if (lastPos != null && mob.position().distanceToSqr(lastPos) < 0.04) {
            // Standing still within reach is waiting for the next blow, not being stuck
            if (attacks.stream().anyMatch(a -> a.fits(mob, target))) stuckTicks = 0;
            else if (++stuckTicks > MAX_STUCK_TICKS) {
                stuckTicks = 0;
                mob.setTarget(null);
                return;
            }
        } else {
            lastPos = mob.position();
            stuckTicks = 0;
        }

        double d = mob.distanceTo(target);
        if (!Behaviors.finite(d)) {
            mob.setTarget(null);
            return;
        }
        if (f != null && fState == Flight.State.GROUND && (d > 24 || target.getY() > mob.getY() + 4 || stuck(target))) {
            f.takeOff();
            return;
        }
        if (air) {
            Attack range = attacks.stream().max((a, b) -> Double.compare(a.far(), b.far())).orElse(null);
            boolean ground = target.onGround() && attacks.stream().anyMatch(a -> a.far() < 5 && a.ready(mob));
            if (ground && d < 16 && f.land()) return;      // come down to bite
            double keep = range == null ? 3 : range.far() * 0.7;
            Vec3 away = mob.position().subtract(target.position()).multiply(1, 0, 1);
            away = !Behaviors.finite(away) || away.lengthSqr() < 1e-4 ? new Vec3(1, 0, 0) : away.normalize();
            Vec3 spot = target.position().add(away.scale(keep));
            f.goTo(spot, d > keep + 6 ? 1 : 0.5, 3);
        } else if (f == null || fState == Flight.State.GROUND) {
            if (--path <= 0) {
                mob.getNavigation().moveTo(target, 1.3);
                path = 10;
            }
        }
    }

    private boolean stuck(LivingEntity target) {
        return mob.getNavigation().isDone() && mob.distanceTo(target) > 6 && mob.getNavigation().createPath(target, 0) == null;
    }
}
