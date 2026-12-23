package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import net.minecraft.core.BlockPos;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.ai.goal.Goal;
import net.minecraft.world.level.pathfinder.PathType;
import net.minecraft.world.level.pathfinder.WalkNodeEvaluator;

import java.util.EnumSet;
import java.util.function.Supplier;

/** Goes to someone who is more than {@code start} blocks away, until they are {@code close}. {@code appears}: it comes beside them when they are far away. */
final class Follow extends Goal {
    private static final double FAR = 24;

    private final CarriedMob mob;
    private final Supplier<? extends LivingEntity> whom;
    private final double start, close, speed;
    private final boolean appears;
    private int path;

    Follow(CarriedMob mob, Supplier<? extends LivingEntity> whom, double start, double close, double speed, boolean appears) {
        this.mob = mob;
        this.whom = whom;
        this.start = start;
        this.close = close;
        this.speed = speed;
        this.appears = appears;
        setFlags(EnumSet.of(Flag.MOVE, Flag.LOOK));
    }

    private LivingEntity whom() {
        LivingEntity e = mob.busy() ? null : whom.get();
        return e == null || e.isSpectator() || !e.isAlive() ? null : e;
    }

    @Override
    public boolean canUse() {
        LivingEntity e = whom();
        return e != null && e.distanceToSqr(mob) > start * start;
    }

    @Override
    public boolean canContinueToUse() {
        LivingEntity e = whom();
        return e != null && (e.distanceToSqr(mob) > close * close || mob.flight() != null && mob.flight().airborne());
    }

    @Override
    public void start() {
        path = 0;
    }

    @Override
    public void stop() {
        mob.getNavigation().stop();
        if (mob.swim() != null) mob.swim().rest();
    }

    @Override
    public void tick() {
        LivingEntity e = whom();
        if (e == null) return;
        mob.getLookControl().setLookAt(e, 20, 30);
        if (--path > 0) return;
        path = 5;
        double d = Math.sqrt(e.distanceToSqr(mob));
        Flight f = mob.flight();
        boolean up = e instanceof CarriedMob m && m.flight() != null && m.flight().airborne();
        if (f != null && (f.airborne() || up || d > start * 2)) {
            if (f.state() == Flight.State.GROUND) f.takeOff();
            else if (d > start || up) f.goTo(e.position(), 1, up ? 0 : f.low());
            else f.land();
        } else if (appears && d > FAR && e.onGround()) {
            beside(e);
        } else {
            mob.head(e.position(), speed);
        }
    }

    private void beside(LivingEntity e) {
        for (int i = 0; i < 10; i++) {
            BlockPos at = e.blockPosition().offset(mob.getRandom().nextInt(7) - 3, mob.getRandom().nextInt(3) - 1, mob.getRandom().nextInt(7) - 3);
            if (WalkNodeEvaluator.getPathTypeStatic(mob, at) != PathType.WALKABLE
                    || !mob.level().noCollision(mob, mob.getBoundingBox().move(at.getX() + 0.5 - mob.getX(), at.getY() - mob.getY(), at.getZ() + 0.5 - mob.getZ()))) continue;
            mob.snapTo(at.getX() + 0.5, at.getY(), at.getZ() + 0.5, mob.getYRot(), mob.getXRot());
            mob.getNavigation().stop();
            return;
        }
    }
}
