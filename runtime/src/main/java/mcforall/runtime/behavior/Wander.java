package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import net.minecraft.world.entity.ai.goal.Goal;
import net.minecraft.world.entity.ai.goal.RandomLookAroundGoal;
import net.minecraft.world.entity.ai.goal.WaterAvoidingRandomStrollGoal;
import net.minecraft.world.phys.Vec3;

import java.util.EnumSet;

/** Walks around and looks about. {@code fly} and {@code swim}: the share of its time that it flies a few rounds, or is in the water. */
final class Wander implements Behavior {
    private final double speed, fly, swim;
    private final String when;

    Wander(CarriedMob mob, Behaviors.Params p) {
        speed = Behaviors.clampFinite(p.number("speed", 1), 1, 0, 10);
        fly = Behaviors.clampFinite(p.number("fly", 0), 0, 0, 1);
        swim = Behaviors.clampFinite(p.number("swim", 0.5), 0.5, 0, 1);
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
                        && !self.swimming() && (self.swim() == null || self.swim().walks())
                        && super.canUse();
            }
        });
        mob.goal(6, new RandomLookAroundGoal(mob));
        mob.goal(4, new Roam(mob));
        if (mob.swim() != null) mob.goal(4, new Paddle(mob));
    }

    /** Around which place it goes: its home, or where it is. */
    private static Vec3 middle(CarriedMob mob) {
        if (mob.home() != null && mob.home().place() != null) return mob.home().place();
        return Behaviors.finite(mob.position()) ? mob.position() : Vec3.ZERO;
    }

    /** Swims from place to place, now and then lying still. What can walk also goes ashore, and back into the water. */
    private final class Paddle extends Goal {
        private final CarriedMob mob;
        private int left, next;
        private Vec3 home, water;

        Paddle(CarriedMob mob) {
            this.mob = mob;
            setFlags(EnumSet.of(Flag.MOVE));
        }

        private boolean free() {
            return !mob.busy() && !mob.isDeadOrDying() && mob.holds(when) && (mob.flight() == null || mob.flight().state() == Flight.State.GROUND);
        }

        @Override
        public boolean canUse() {
            if (!free()) return false;
            if (mob.swimming()) return true;
            if (!mob.swim().walks() || swim <= 0 || mob.getRandom().nextFloat() >= swim / 150) return false;
            return (water = mob.swim().nearWater(16)) != null;
        }

        @Override
        public boolean canContinueToUse() {
            return free() && (mob.swimming() || !mob.getNavigation().isDone());
        }

        @Override
        public void start() {
            left = (int) ((200 + mob.getRandom().nextInt(600)) * swim * 2);
            next = 0;
            home = middle(mob);
            if (!mob.swimming()) mob.getNavigation().moveTo(water.x, water.y, water.z, speed);
        }

        @Override
        public void stop() {
            mob.swim().rest();
        }

        @Override
        public void tick() {
            if (!mob.swimming()) return;                   // on its way to the water
            Swim s = mob.swim();
            if (fly > 0 && mob.flight() != null && mob.getRandom().nextFloat() < fly / 150) {
                mob.flight().takeOff();
                return;
            }
            boolean ashore = s.walks() && swim < 1 && --left <= 0;
            if (--next > 0 && !(s.arrived() && next > 40 && !ashore)) return;
            Vec3 to = ashore ? s.nearLand(16) : mob.getRandom().nextInt(4) == 0 ? null : s.somewhere(home, 12, mob.home() == null || mob.home().place() == null ? 48 : mob.home().within());
            if (to == null) s.rest();
            else s.goTo(to, ashore ? 0.8 : 0.4 + mob.getRandom().nextDouble() * 0.4);
            next = to == null && !ashore ? 30 + mob.getRandom().nextInt(50) : ashore ? 100 : 60 + mob.getRandom().nextInt(100);
        }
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
            home = middle(mob);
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
                double far = mob.home() == null || mob.home().place() == null ? 24 : Math.min(24, mob.home().within());
                double above = f.low() + mob.getRandom().nextDouble() * (f.high() - f.low()), most = -1;
                Vec3 to = home;
                for (int i = 0; i < 4 && most < 1; i++) {                  // where its wings have room, when it comes upon such a place
                    double a = mob.getRandom().nextDouble() * Math.PI * 2, r = far / 3 + mob.getRandom().nextDouble() * far * 2 / 3;
                    Vec3 there = home.add(Math.cos(a) * r, 0, Math.sin(a) * r);
                    double room = f.room(there.add(0, above, 0));
                    if (room <= most) continue;
                    most = room;
                    to = there;
                }
                f.goTo(to, 0.7, above);
                next = 60 + mob.getRandom().nextInt(80);
            }
        }
    }
}
