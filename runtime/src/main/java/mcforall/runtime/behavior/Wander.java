package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import net.minecraft.world.entity.ai.goal.Goal;
import net.minecraft.world.entity.ai.goal.RandomLookAroundGoal;
import net.minecraft.world.entity.ai.goal.WaterAvoidingRandomStrollGoal;
import net.minecraft.world.phys.Vec3;

import java.util.EnumSet;

/** Walks around and looks about. With {@code fly}, it sometimes flies a few rounds as well: that share of its time. */
final class Wander implements Behavior {
    private final double speed, fly;
    private final String when;

    Wander(CarriedMob mob, Behaviors.Params p) {
        speed = Behaviors.clampFinite(p.number("speed", 1), 1, 0, 10);
        fly = Behaviors.clampFinite(p.number("fly", 0), 0, 0, 1);
        when = p.text("when", null);
    }

    @Override
    public void attach(CarriedMob mob) {
        CarriedMob self = mob;
        mob.goal(5, new WaterAvoidingRandomStrollGoal(mob, speed) {
            @Override
            public boolean canUse() {
                return !self.busy() && !self.isDeadOrDying() && self.holds(when)
                        && (self.flight() == null || self.flight().state() == Flight.State.GROUND)
                        && super.canUse();
            }
        });
        mob.goal(6, new RandomLookAroundGoal(mob));
        mob.goal(4, new Roam(mob));
    }

    /** Flies to points around it for a while, then lands. Also takes over a creature that is in the air for another reason. */
    private final class Roam extends Goal {
        private final CarriedMob mob;
        private int left, next;
        private Vec3 home;

        Roam(CarriedMob mob) {
            this.mob = mob;
            setFlags(EnumSet.of(Flag.MOVE));
        }

        @Override
        public boolean canUse() {
            Flight f = mob.flight();
            if (f == null || mob.busy() || mob.isDeadOrDying()) return false;
            return f.airborne() || fly > 0 && mob.holds(when) && mob.getRandom().nextFloat() < fly / 300;
        }

        @Override
        public boolean canContinueToUse() {
            Flight f = mob.flight();
            return f != null && !mob.busy() && !mob.isDeadOrDying() && f.state() != Flight.State.GROUND;
        }

        @Override
        public void start() {
            left = 240 + mob.getRandom().nextInt(360);
            next = 0;
            home = Behaviors.finite(mob.position()) ? mob.position() : Vec3.ZERO;
            Flight f = mob.flight();
            if (f != null && f.state() == Flight.State.GROUND) f.takeOff();
        }

        @Override
        public void tick() {
            Flight f = mob.flight();
            if (f == null || f.state() != Flight.State.AIR) return;
            if (--left <= 0) {
                if (left % Flight.DESCEND_INTERVAL == 0) f.descend();
                return;
            }
            if (--next <= 0) {
                Vec3 pos = mob.position();
                if (!Behaviors.finite(home) || (Behaviors.finite(pos) && pos.distanceToSqr(home) > 64 * 64)) {
                    home = Behaviors.finite(pos) ? pos : Vec3.ZERO;
                }
                double a = mob.getRandom().nextDouble() * Math.PI * 2, r = 8 + mob.getRandom().nextDouble() * 16;
                f.goTo(home.add(Math.cos(a) * r, 0, Math.sin(a) * r), 0.7, f.low() + mob.getRandom().nextDouble() * (f.high() - f.low()));
                next = 60 + mob.getRandom().nextInt(80);
            }
        }
    }
}
