package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import mcforall.runtime.rig.Rig;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.phys.Vec3;

/**
 * Fire, frost or poison from a locator: from mark {@code from} to mark {@code to} of its clip it hurts everything in a
 * cone of {@code angle} degrees and {@code range} blocks, wherever the locator looks at that moment.
 */
final class Breath extends Attack {
    private final double range, angle, burn;
    private final String from, to;
    private boolean on;
    private int onTicks;

    Breath(CarriedMob mob, Behaviors.Params p) {
        super(mob, p);
        range = Behaviors.clampFinite(p.number("range", 8), 8, 0, 64);
        angle = Behaviors.clampFinite(p.number("angle", 18), 18, 0, 180);
        burn = Behaviors.clampFinite(p.number("burn", 0), 0, 0, 60);
        from = p.text("from", null);
        to = p.text("to", null);
    }

    @Override
    public double near() {
        return range * 0.25;
    }

    @Override
    public double far() {
        return range * 0.85;
    }

    @Override
    public void mark(CarriedMob mob, Rig.Clip c, String name) {
        if (clip == null || !clip.equals(c.name()) || mob.isDeadOrDying() || mob.isRemoved()) return;
        if (name.equals(from)) {
            on = true;
            onTicks = 0;
        }
        if (name.equals(to)) {
            on = false;
            onTicks = 0;
        }
    }

    @Override
    public void tick(CarriedMob mob) {
        super.tick(mob);
        if (mob.isDeadOrDying() || mob.isRemoved()) {
            on = false;
            onTicks = 0;
            return;
        }
        if (from == null) {
            boolean now = running(mob);
            if (now != on) onTicks = 0;
            on = now;
        } else if (on && !running(mob)) {
            on = false;
            onTicks = 0;
        }
        if (on && ++onTicks > maxRunTicks(mob)) {
            on = false;
            onTicks = 0;
            mob.stopAction();
            return;
        }
        if (!on || mob.tickCount % 4 != 0) return;
        Vec3 at = origin(mob), way = direction(mob);
        if (!Behaviors.finite(at) || !Behaviors.finite(way) || way.lengthSqr() < 1e-6) return;
        double cos = Math.cos(Math.toRadians(angle));
        for (LivingEntity e : victims(mob, at.add(way.scale(range / 2)), range / 2 + 2)) {
            Vec3 center = e.getBoundingBox().getCenter();
            if (!Behaviors.finite(center)) continue;
            Vec3 delta = center.subtract(at);
            double d = delta.length();
            if (!Behaviors.finite(d)) continue;
            if (d > range + e.getBbWidth() || d > 0.5 && delta.normalize().dot(way) < cos - e.getBbWidth() / Math.max(d, 1)) continue;
            if (!clear(mob, at, center)) continue;
            hurt(mob, e, damage);
            if (burn > 0) e.igniteForSeconds((float) burn);
        }
    }
}
