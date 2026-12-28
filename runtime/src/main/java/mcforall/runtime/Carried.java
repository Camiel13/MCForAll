package mcforall.runtime;

import mcforall.runtime.mixin.FlyingAccessor;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;

/**
 * Who stands on something that moves (behavior.body(carries=True)) goes along with it: a raft, a lift, a rolling crate. A player moves on their own computer, so there the client does it, and the
 * server only has to know that they do not fly.
 */
public final class Carried {
    private static final double NEAR = 0.12;               // blocks between the feet and the top, up and down

    private Carried() {}

    /** Whether somebody stood on it before it moved by {@code way}. */
    private static boolean on(CarriedMob m, Vec3 way, Entity e) {
        AABB was = m.getBoundingBox().move(way.scale(-1)), feet = e.getBoundingBox();
        return Math.abs(feet.minY - was.maxY) < NEAR && feet.maxX > was.minX && feet.minX < was.maxX && feet.maxZ > was.minZ && feet.minZ < was.maxZ && e.getDeltaMovement().y < 0.05
                && !e.isPassenger() && !e.isSpectator();
    }

    static void take(ServerLevel level, CarriedMob m, Vec3 way) {
        if (way.lengthSqr() < 1e-10) {                     // nobody has to move, but who stands there does not fly either
            for (ServerPlayer p : level.players()) if (on(m, way, p)) ((FlyingAccessor) p.connection).mcforall$ticks(0);
            return;
        }
        for (Entity e : level.getEntities(m, m.getBoundingBox().inflate(way.length() + 0.3), e -> !(e instanceof CarriedMob o && o.body() != null) && on(m, way, e))) {
            if (e instanceof ServerPlayer p) ((FlyingAccessor) p.connection).mcforall$ticks(0);
            else along(e, way, m.getBoundingBox().maxY);
        }
    }

    /** On a client, for its own player. */
    public static void take(CarriedMob m, Vec3 way, LivingEntity player) {
        if (on(m, way, player)) along(player, way, m.getBoundingBox().maxY);
    }

    /** With their feet on the {@code top} again: a step larger than the thing itself, as after a hitch of the computer, lets them drop a little first, and from inside it they would fall through. */
    private static void along(Entity e, Vec3 way, double top) {
        if (way.lengthSqr() < 1e-10) return;
        for (Vec3 part : new Vec3[]{way, new Vec3(0, way.y, 0)}) {                                      // against a wall it slips away from under them
            if (!e.level().noBlockCollision(e, e.getBoundingBox().move(part).deflate(1e-4))) continue;
            Vec3 to = e.position().add(part);
            e.setPos(to.x, Math.max(to.y, top), to.z);
            Vec3 speed = e.getDeltaMovement();
            if (speed.y < 0) e.setDeltaMovement(speed.x, 0, speed.z);
            e.resetFallDistance();
            return;
        }
    }
}
