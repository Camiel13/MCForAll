package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.ai.goal.Goal;
import net.minecraft.world.entity.ai.util.DefaultRandomPos;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;

import java.util.Comparator;
import java.util.EnumSet;

/** Runs, or flies when it can, from whoever hurt it ({@code hurt}) and from the kinds in {@code of} that come within {@code within} blocks. */
final class Flee implements Behavior {
    private static final int SCARED = 100, LOOK = 10;       // ticks

    private final boolean hurt;
    private final Names.Kinds of;
    private final double within, speed;
    private final String when;

    Flee(CarriedMob mob, Behaviors.Params p) {
        hurt = p.flag("hurt", true);
        of = Names.kinds(p.json(), "of");
        within = Behaviors.clampFinite(p.number("within", 8), 8, 1, 48);
        speed = Behaviors.clampFinite(p.number("speed", 1.5), 1.5, 0.1, 5);
        when = p.text("when", null);
    }

    @Override
    public void attach(CarriedMob mob) {
        mob.goal(1, new Run(mob));
    }

    private final class Run extends Goal {
        private final CarriedMob mob;
        private int look, left;
        private Vec3 to;                                   // it goes there in start(): whatever ends before that also stops it

        Run(CarriedMob mob) {
            this.mob = mob;
            setFlags(EnumSet.of(Flag.MOVE));
        }

        private LivingEntity danger() {
            LivingEntity enemy = mob.getLastHurtByMob();
            if (hurt && enemy != null && enemy.isAlive() && mob.tickCount - mob.getLastHurtByMobTimestamp() < SCARED && !mob.trusts(enemy)) return enemy;
            if (of.none() || --look > 0) return null;
            look = LOOK / 2;                               // this is asked every other tick
            return mob.level().getEntitiesOfClass(LivingEntity.class, new AABB(mob.position(), mob.position()).inflate(within), e -> e != mob && e.isAlive()
                            && of.has(e) && !mob.trusts(e) && !e.isSpectator() && !(e instanceof Player p && p.isCreative())
                            && Math.sqrt(e.distanceToSqr(mob)) < within * e.getVisibilityPercent(mob) && mob.hasLineOfSight(e))
                    .stream().min(Comparator.comparingDouble(e -> e.distanceToSqr(mob))).orElse(null);
        }

        @Override
        public boolean canUse() {
            if (mob.isVehicle() || mob.isDeadOrDying() || !mob.holds(when)) return false;
            LivingEntity from = danger();
            if (from == null || !Behaviors.finite(from.position())) return false;
            if (mob.flight() != null) {
                Vec3 away = mob.position().subtract(from.position()).multiply(1, 0, 1);
                to = mob.position().add((away.lengthSqr() < 1e-4 ? new Vec3(1, 0, 0) : away.normalize()).scale(24));
            } else if (mob.swimming()) {
                to = mob.swim().away(from.position());
            } else {
                to = DefaultRandomPos.getPosAway(mob, 16, 7, from.position());
                if (to != null && from.distanceToSqr(to) < from.distanceToSqr(mob)) to = null;
            }
            return to != null;
        }

        @Override
        public void start() {
            Flight f = mob.flight();
            left = f != null ? 80 : mob.swimming() ? 50 : SCARED;
            if (f != null) {
                f.takeOff();
                f.goTo(to, 1, f.low());
            } else if (mob.swimming()) {
                mob.swim().goTo(to, speed);
            } else {
                mob.getNavigation().moveTo(to.x, to.y, to.z, speed);
            }
        }

        @Override
        public boolean canContinueToUse() {
            return --left > 0 && !mob.isDeadOrDying() && !mob.isVehicle() && (mob.flight() != null || (mob.swimming() ? !mob.swim().arrived() : !mob.getNavigation().isDone()));
        }

        @Override
        public boolean requiresUpdateEveryTick() {
            return true;
        }

        @Override
        public void stop() {
            if (mob.flight() == null) mob.getNavigation().stop();
        }
    }
}
