package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import mcforall.runtime.Deed;
import mcforall.runtime.McForAll;
import mcforall.runtime.rig.Rig;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntitySpawnReason;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.phys.Vec3;

/** Throws another entity, one with a {@link Body}, in an arc to its target: at the mark "throw" of its clip. */
final class Throw extends Attack {
    private final Identifier what;
    private final double speed, range, spread;

    Throw(CarriedMob mob, Behaviors.Params p) {
        super(mob, p);
        what = Identifier.parse(p.text("what", ""));
        speed = Behaviors.clampFinite(p.number("speed", 16), 16, 1, 100) / 20;
        range = Behaviors.clampFinite(p.number("range", 20), 20, 1, 100);
        spread = Behaviors.clampFinite(p.number("spread", 0), 0, 0, 90);
    }

    @Override
    public double near() {
        return Math.min(4, range / 2);
    }

    @Override
    public double far() {
        return range;
    }

    @Override
    public void mark(CarriedMob mob, Rig.Clip c, String name) {
        if (clip == null || !clip.equals(c.name()) || !name.equals("throw") || mob.isDeadOrDying() || !(mob.level() instanceof ServerLevel level)) return;
        EntityType<?> type = BuiltInRegistries.ENTITY_TYPE.getOptional(what).orElse(null);
        Entity thrown = type == null ? null : type.create(level, EntitySpawnReason.TRIGGERED);
        if (!(thrown instanceof CarriedMob ball) || ball.body() == null) {
            McForAll.LOGGER.warn("[MCForAll] {} cannot throw {}: it is not an entity with the behavior body", mob.definition().id(), what);
            return;
        }
        Vec3 at = origin(mob);
        ball.setPos(at.x, at.y - ball.getBbHeight() / 2, at.z);
        ball.body().thrownBy(mob);
        LivingEntity target = mob.getTarget();
        Vec3 v = target != null && target.isAlive() ? Deed.arc(at, target.getBoundingBox().getCenter(), target.getKnownMovement().multiply(1, 0, 1), speed, ball.body().gravity()) : direction(mob).add(0, 0.3, 0).normalize().scale(speed);
        if (spread > 0) {
            double turn = Math.toRadians(spread) * v.length();
            v = v.add((mob.getRandom().nextDouble() * 2 - 1) * turn, (mob.getRandom().nextDouble() * 2 - 1) * turn * 0.5, (mob.getRandom().nextDouble() * 2 - 1) * turn);
        }
        ball.setDeltaMovement(v);
        level.addFreshEntity(ball);
    }
}
