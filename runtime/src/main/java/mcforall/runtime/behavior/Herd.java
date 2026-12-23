package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import net.minecraft.resources.Identifier;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.entity.LivingEntity;

import java.util.Comparator;
import java.util.List;

/**
 * Lives with others: those of its own kind, and everyone who names the same {@code leader}, within {@code within} blocks. They never fight each other. The rest
 * stay within {@code near} blocks of the leader; without one of that kind, one of themselves leads. {@code help}: a blow on one is a blow on all, so that
 * they fight or run together, and they share an enemy.
 */
public final class Herd implements Behavior {
    private static final int LOOK = 20;                    // ticks

    private final CarriedMob mob;
    private final Identifier leader;
    private final double within, near, speed;
    private final boolean help;
    private final String when;
    private List<CarriedMob> mates = List.of();
    private int looked = -LOOK;

    Herd(CarriedMob mob, Behaviors.Params p) {
        this.mob = mob;
        String name = p.text("leader", null);
        leader = name == null ? null : Identifier.parse(name);
        within = Behaviors.clampFinite(p.number("within", 24), 24, 2, 64);
        near = Behaviors.clampFinite(p.number("near", 7), 7, 1, 64);
        speed = Behaviors.clampFinite(p.number("speed", 1.1), 1.1, 0, 5);
        help = p.flag("help", true);
        when = p.text("when", null);
        mob.herd(this);
    }

    private Identifier group() {
        return leader != null ? leader : mob.definition().id();
    }

    /** Whether they belong together. Two tamed ones of different owners do not. */
    public boolean mate(LivingEntity e) {
        return e instanceof CarriedMob m && m != mob && m.herd() != null && m.herd().group().equals(group())
                && mob.holds(when) && m.holds(m.herd().when) && (mob.owner() == null || m.owner() == null || mob.owner().equals(m.owner()));
    }

    /** The others around it. */
    public List<CarriedMob> mates() {
        if (mob.tickCount - looked >= LOOK) {
            looked = mob.tickCount;
            mates = mob.level().getEntitiesOfClass(CarriedMob.class, mob.getBoundingBox().inflate(within), this::mate);
        }
        return mates.stream().filter(m -> m.isAlive() && mate(m)).toList();
    }

    /** Who goes first, or null when that is itself, or nobody. Every one of them comes to the same answer. */
    private CarriedMob first() {
        if (mob.definition().id().equals(leader)) return null;
        List<CarriedMob> all = mates();
        CarriedMob best = all.stream().filter(m -> leader == null || m.definition().id().equals(leader)).min(Comparator.comparing(CarriedMob::getUUID)).orElse(null);
        if (best == null && leader != null) best = all.stream().min(Comparator.comparing(CarriedMob::getUUID)).orElse(null);
        return best == null || !best.definition().id().equals(leader) && best.getUUID().compareTo(mob.getUUID()) > 0 ? null : best;
    }

    @Override
    public void attach(CarriedMob mob) {
        if (speed > 0) mob.goal(4, new Follow(mob, this::first, near, Math.max(2, near / 2), speed, false));
        if (help) mob.targetGoal(2, new Help(mob, () -> mates().stream().map(CarriedMob::getTarget).filter(e -> Help.fits(mob, e)).findFirst().orElse(null)));
    }

    /** What hurts one of them hurt them all: who hunts for revenge fights, and who flees runs. */
    @Override
    public void hurt(CarriedMob mob, DamageSource source, float amount) {
        if (!help || !(source.getEntity() instanceof LivingEntity by) || mate(by)) return;
        for (CarriedMob m : mates()) if (!m.trusts(by) && m.herd().help) m.setLastHurtByMob(by);
    }
}
