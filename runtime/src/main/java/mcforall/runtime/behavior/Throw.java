package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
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
        Vec3 v = target != null && target.isAlive() ? arc(at, target, ball.body().gravity()) : direction(mob).add(0, 0.3, 0).normalize().scale(speed);
        if (spread > 0) {
            double turn = Math.toRadians(spread) * v.length();
            v = v.add((mob.getRandom().nextDouble() * 2 - 1) * turn, (mob.getRandom().nextDouble() * 2 - 1) * turn * 0.5, (mob.getRandom().nextDouble() * 2 - 1) * turn);
        }
        ball.setDeltaMovement(v);
        level.addFreshEntity(ball);
    }

    /** The low arc that ends at the target, a little ahead of it when it walks. Out of reach it throws as hard as it takes. */
    private Vec3 arc(Vec3 from, LivingEntity target, double g) {
        Vec3 aim = target.getBoundingBox().getCenter();
        Vec3 walks = target.getKnownMovement().multiply(1, 0, 1);
        Vec3 v = Vec3.ZERO;
        for (int i = 0; i < 2; i++) {
            Vec3 to = aim.subtract(from);
            double d = Math.max(0.1, to.horizontalDistance()), h = to.y, s = speed;
            double needed = Math.sqrt(g * (h + Math.sqrt(h * h + d * d)));
            if (s < needed * 1.02) s = needed * 1.02;
            double root = Math.sqrt(Math.max(0, s * s * s * s - g * (g * d * d + 2 * h * s * s)));
            double angle = g < 1e-6 ? Math.atan2(h, d) : Math.atan2(s * s - root, g * d);
            double flat = s * Math.cos(angle);
            v = new Vec3(to.x / d * flat, s * Math.sin(angle), to.z / d * flat);
            double time = d / Math.max(flat, 1e-3);
            aim = target.getBoundingBox().getCenter().add(walks.scale(Math.min(time, 30) * 0.7));
        }
        return v;
    }
}
