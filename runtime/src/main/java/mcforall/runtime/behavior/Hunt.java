package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.ai.goal.target.HurtByTargetGoal;
import net.minecraft.world.entity.ai.goal.target.NearestAttackableTargetGoal;
import net.minecraft.world.entity.player.Player;

/** Whom it fights. {@code players}: "always", "hurt" (only those who hurt it) or "never". */
final class Hunt implements Behavior {
    private final String players;

    Hunt(CarriedMob mob, Behaviors.Params p) {
        players = p.text("players", "hurt");
    }

    @Override
    public void attach(CarriedMob mob) {
        CarriedMob self = mob;
        mob.targetGoal(1, new HurtByTargetGoal(mob) {
            @Override
            public boolean canUse() {
                LivingEntity attacker = self.getLastHurtByMob();
                return !self.isVehicle()
                        && !self.isDeadOrDying()
                        && attacker != null
                        && !self.trusts(attacker)
                        && !(players.equals("never") && attacker instanceof Player)
                        && super.canUse();
            }
        });
        if (players.equals("always")) {
            mob.targetGoal(2, new NearestAttackableTargetGoal<>(mob, Player.class, true,
                    (target, level) -> !self.isVehicle() && !self.isDeadOrDying() && !self.trusts(target)));
        }
    }

    @Override
    public void tick(CarriedMob mob) {
        LivingEntity target = mob.getTarget();
        if (target == null) return;
        if (mob.isVehicle()
                || mob.isDeadOrDying()
                || mob.trusts(target)
                || !target.isAlive()
                || target.isRemoved()
                || target.isSpectator()
                || !Behaviors.finite(target.position())
                || (target instanceof Player p && p.isCreative())) {
            mob.setTarget(null);
        }
    }
}
