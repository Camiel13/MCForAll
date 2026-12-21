package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import mcforall.runtime.rig.Rig;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.phys.Vec3;

/** A bite or a blow: at the mark "hit" of its clip it hurts everything within {@code reach} blocks of the locator. */
final class Melee extends Attack {
    private final double reach, knockback;

    Melee(CarriedMob mob, Behaviors.Params p) {
        super(mob, p);
        reach = Behaviors.clampFinite(p.number("reach", 2), 2, 0, 32);
        knockback = Behaviors.clampFinite(p.number("knockback", 0.5), 0.5, 0, 10);
    }

    @Override
    public double near() {
        return 0;
    }

    @Override
    public double far() {
        return reach * 1.6;                            // it starts a little early: the wind-up takes time
    }

    @Override
    public void mark(CarriedMob mob, Rig.Clip c, String name) {
        if (clip == null || !clip.equals(c.name()) || !name.equals("hit") || mob.isDeadOrDying() || mob.isRemoved()) return;
        Vec3 at = origin(mob);
        if (!Behaviors.finite(at)) return;
        double reachSq = reach * reach;
        for (LivingEntity e : victims(mob, at, reach + 2)) {
            double distSq = e.getBoundingBox().distanceToSqr(at);
            Vec3 center = e.getBoundingBox().getCenter();
            if (!Behaviors.finite(distSq) || distSq > reachSq || !clear(mob, at, center)) continue;
            hurt(mob, e, damage);
            Vec3 away = e.position().subtract(mob.position());
            if (knockback > 0 && Behaviors.finite(away) && away.horizontalDistanceSqr() > 1e-4) {
                //? if >=26.2
                e.knockback(knockback, -away.x, -away.z, mob.damageSources().mobAttack(mob), 1f);
                //? else
                //~ e.knockback(knockback, -away.x, -away.z);
                //? end
            }
        }
    }
}
