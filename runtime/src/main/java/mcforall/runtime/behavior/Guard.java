package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.Mob;

import java.util.Comparator;
import java.util.List;

/** Watches over the kinds in {@code of} within {@code within} blocks: it fights who hurts or attacks them, and stays near the closest one when {@code follow} is more than 0. */
final class Guard implements Behavior {
    private static final int RECENT = 100, LOOK = 10;      // ticks

    private final CarriedMob mob;
    private final Names.Kinds of;
    private final double within, follow;
    private final String when;
    private List<LivingEntity> wards = List.of();
    private int looked = -LOOK;

    Guard(CarriedMob mob, Behaviors.Params p) {
        this.mob = mob;
        of = Names.kinds(p.json(), "of");
        within = Behaviors.clampFinite(p.number("within", 16), 16, 1, 48);
        follow = Behaviors.clampFinite(p.number("follow", 1), 1, 0, 5);
        when = p.text("when", null);
    }

    @Override
    public void attach(CarriedMob mob) {
        mob.targetGoal(1, new Help(mob, this::enemy));
        if (follow > 0) mob.goal(4, new Follow(mob, () -> wards().stream().min(Comparator.comparingDouble(e -> e.distanceToSqr(mob))).orElse(null), within / 2, within / 4, follow, false));
    }

    private List<LivingEntity> wards() {
        if (!mob.holds(when)) return List.of();
        if (mob.tickCount - looked >= LOOK) {
            looked = mob.tickCount;
            wards = mob.level().getEntitiesOfClass(LivingEntity.class, mob.getBoundingBox().inflate(within * 1.5), e -> e != mob && of.has(e) && !e.isSpectator());
        }
        return wards;
    }

    private LivingEntity enemy() {
        for (LivingEntity e : wards()) {
            LivingEntity by = e.getLastHurtByMob();
            if (by != null && e.tickCount - e.getLastHurtByMobTimestamp() < RECENT && fits(by)) return by;
        }
        List<Mob> near = wards().isEmpty() ? List.of() : mob.level().getEntitiesOfClass(Mob.class, mob.getBoundingBox().inflate(within), m -> m.getTarget() != null && wards.contains(m.getTarget()) && fits(m));
        return near.stream().min(Comparator.comparingDouble(e -> e.distanceToSqr(mob))).orElse(null);
    }

    /** One of those that it guards is no enemy, even when it hurts another of them. */
    private boolean fits(LivingEntity e) {
        return Help.fits(mob, e) && !of.has(e);
    }
}
