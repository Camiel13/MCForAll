package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.ai.goal.Goal;

import java.util.EnumSet;
import java.util.function.Supplier;

/** Fights the enemy of somebody else, for as long as that is possible. */
final class Help extends Goal {
    private final CarriedMob mob;
    private final Supplier<LivingEntity> whose;
    private LivingEntity enemy;

    Help(CarriedMob mob, Supplier<LivingEntity> whose) {
        this.mob = mob;
        this.whose = whose;
        setFlags(EnumSet.of(Flag.TARGET));
    }

    /** Whether it would fight this one. */
    static boolean fits(CarriedMob mob, LivingEntity e) {
        return e != null && e.isAlive() && e != mob && !mob.trusts(e) && mob.canAttack(e) && e.distanceToSqr(mob) < 32 * 32;
    }

    @Override
    public boolean canUse() {
        if (mob.flag("sitting") || mob.isVehicle() || !mob.fights()) return false;
        enemy = whose.get();
        return fits(mob, enemy);
    }

    @Override
    public boolean canContinueToUse() {
        return fits(mob, enemy) && mob.getTarget() == enemy && !mob.isVehicle();
    }

    @Override
    public void start() {
        mob.setTarget(enemy);
    }

    @Override
    public void stop() {
        if (mob.getTarget() == enemy) mob.setTarget(null);
    }
}
