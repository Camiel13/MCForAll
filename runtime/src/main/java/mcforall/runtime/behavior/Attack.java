package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import mcforall.runtime.Deed;
import mcforall.runtime.McForAll;
import mcforall.runtime.rig.Rig;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.level.ClipContext;
import net.minecraft.world.phys.HitResult;
import net.minecraft.world.phys.Vec3;

import java.util.List;

/**
 * An attack with its own clip. It starts when a target is at the right distance, or when a rider asks for it; what it
 * hits depends only on where the clip puts the locator {@code at}, at the moments that the clip marks.
 */
public abstract class Attack implements Behavior {
    private static final int MAX_COOLDOWN_TICKS = 20 * 60;
    private static final int RUN_GRACE_TICKS = 20;
    private static final int DEFAULT_MAX_RUN_TICKS = 20 * 10;

    protected final String clip, at;
    private final String when, rest;                       // rest: the same without where it has to be for it
    private final int place;                               // 1 only in the air, -1 only on the ground, 0 anywhere
    private final List<Deed.Inflict> inflict;
    protected final float damage;
    private final int cooldown;
    private int ready;
    private int startedAt = -1, used = -1;
    private final double weight;

    protected Attack(CarriedMob mob, Behaviors.Params p) {
        clip = p.text("clip", null);
        at = p.text("at", null);
        when = p.text("when", null);
        List<String> asked = when == null ? List.of() : List.of(when.split("&"));
        place = asked.contains("is.flying") ? 1 : asked.contains("!is.flying") ? -1 : 0;
        String others = String.join("&", asked.stream().filter(s -> !s.endsWith("is.flying")).toList());
        rest = others.isEmpty() ? null : others;
        weight = Behaviors.clampFinite(p.number("weight", 1), 1, 0.01, 100);
        inflict = Deed.Inflict.of(p.json());
        damage = (float) Behaviors.clampFinite(p.number("damage", 4), 4, 0, 1000);
        cooldown = (int) Math.round(Behaviors.clampFinite(p.number("cooldown", 2), 2, 0, MAX_COOLDOWN_TICKS / 20.0) * 20);
    }

    public String clip() {
        return clip;
    }

    /** How often it comes against the others. */
    double weight() {
        return weight;
    }

    /** The tick in which it last began, or -1. */
    int used() {
        return used;
    }

    /** Ticks until the moment that it is all about, the first mark of its clip, or 0 when that is past. */
    int before(CarriedMob mob) {
        int i = clip == null || used < 0 ? -1 : mob.definition().clip(clip);
        if (i < 0) return 0;
        Rig.Clip c = mob.definition().clips().get(i);
        Float at = c.marks().containsKey("hit") ? c.marks().get("hit") : c.marks().values().stream().min(Float::compare).orElse(null);
        return at == null ? 0 : Math.max(0, used + Math.round(at * 20) - mob.tickCount);
    }

    /** Ticks before it may begin again. */
    int waits(CarriedMob mob) {
        return Math.max(0, ready - mob.tickCount);
    }

    /** Whether it could do this where it is now: on the ground, in the air or in the water. */
    boolean possible(CarriedMob mob) {
        return clip != null;
    }

    /** Whether it moves the creature by itself at this moment. */
    boolean drives(CarriedMob mob) {
        return false;
    }

    /** Whether it is for somebody in front of it, so that the body turns to them. */
    boolean turnsAlong() {
        return true;
    }

    /** It showed on the ground where the blow comes, from its own feet: from then on it stays there and does not turn along, or who gets out of the way is hit all the same. */
    boolean holds() {
        return false;
    }

    /** Whether it will do that: then it has to look at its enemy before it begins. */
    boolean warns() {
        return false;
    }

    /** Whether its body has to point at them now: until a blow from near lands, and all the time for what reaches far. */
    boolean aims(CarriedMob mob) {
        return turnsAlong() && !holds() && (far() >= 5 || before(mob) > 0);
    }

    /** Blocks from where it comes out to the target. */
    double distance(CarriedMob mob, LivingEntity target) {
        return Math.sqrt(target.getBoundingBox().distanceToSqr(origin(mob)));
    }

    /** Distances in blocks from the locator to a target at which it may start. */
    public abstract double near();

    public abstract double far();

    /** Whether its condition would hold in the air, or on the ground. */
    boolean opens(CarriedMob mob, boolean air) {
        return place != (air ? -1 : 1) && mob.holds(rest);
    }

    /** Whether its condition holds. */
    public boolean open(CarriedMob mob) {
        return mob.holds(when);
    }

    public boolean ready(CarriedMob mob) {
        return clip != null
                && mob.holds(when)
                && !mob.isDeadOrDying()
                && mob.tickCount >= ready
                && mob.action() == null
                && (mob.flight() == null || mob.flight().state() != Flight.State.RISING);
    }

    public boolean fits(CarriedMob mob, LivingEntity target) {
        if (target == null || !target.isAlive() || target.isRemoved()) return false;
        Vec3 from = origin(mob);
        Vec3 center = target.getBoundingBox().getCenter();
        if (!Behaviors.finite(from) || !Behaviors.finite(center)) return false;
        double distSq = target.getBoundingBox().distanceToSqr(from);
        if (!Behaviors.finite(distSq) || distSq < 0) return false;
        double d = Math.sqrt(distSq);
        return d >= near() && d <= far() && clear(mob, from, center);
    }

    public void start(CarriedMob mob) {
        if (clip == null || mob.isDeadOrDying() || mob.isRemoved()) return;
        int idx = mob.definition().clip(clip);
        if (idx < 0) {
            McForAll.LOGGER.warn("[MCForAll] {} attack references missing clip '{}'", mob.definition().id(), clip);
            return;
        }
        if (!mob.play(clip)) return;
        mob.striking(this);
        Rig.Clip c = mob.definition().clips().get(idx);
        int lengthTicks = Math.max(1, Math.round(c.length() * 20));
        startedAt = used = mob.tickCount;
        ready = mob.tickCount + lengthTicks + cooldown;
    }

    /** This attack right now, however far its enemy is and however short ago the last time was. enemy: null is the one that it has, or else the nearest player. */
    public static boolean order(CarriedMob mob, String clip, LivingEntity enemy) {
        if (mob.isDeadOrDying() || mob.action() != null) return false;
        for (Attack a : mob.attacks()) {
            if (!clip.equals(a.clip) || !a.open(mob) || !a.possible(mob)) continue;
            LivingEntity to = enemy != null ? enemy : mob.getTarget() != null ? mob.getTarget() : mob.level().getNearestPlayer(mob, 128);
            if (to != null && to != mob) mob.setTarget(to);
            a.start(mob);
            if (!a.running(mob)) return false;
            Mind.asked(mob, a, to);
            return true;
        }
        return false;
    }

    public boolean running(CarriedMob mob) {
        return clip != null && clip.equals(mob.action()) && mob.mine(this);
    }

    /** Whose clip this is when something else plays it, such as a command: the first that may begin now, or else the first. */
    public static Attack of(CarriedMob mob, List<Behavior> all, String clip) {
        Attack first = null;
        for (Behavior b : all) {
            if (!(b instanceof Attack a) || !clip.equals(a.clip)) continue;
            if (mob.holds(a.when)) return a;
            if (first == null) first = a;
        }
        return first;
    }

    @Override
    public void tick(CarriedMob mob) {
        enforceTimeout(mob);
    }

    /** Guarantee no attack clip (looping or interrupted) can stay active forever. */
    protected void enforceTimeout(CarriedMob mob) {
        if (!running(mob)) {
            startedAt = -1;
            return;
        }
        if (mob.isDeadOrDying() || mob.isRemoved()) {
            startedAt = -1;
            mob.stopAction();
            return;
        }
        if (startedAt < 0 || mob.tickCount < startedAt) {
            startedAt = mob.tickCount;
            return;
        }
        int maxRun = maxRunTicks(mob);
        if (mob.tickCount - startedAt > maxRun) {
            startedAt = -1;
            mob.stopAction();
            ready = Math.max(ready, mob.tickCount + Math.max(10, cooldown / 2));
        }
    }

    protected int maxRunTicks(CarriedMob mob) {
        if (clip == null) return DEFAULT_MAX_RUN_TICKS;
        int idx = mob.definition().clip(clip);
        if (idx < 0) return DEFAULT_MAX_RUN_TICKS;
        float length = mob.definition().clips().get(idx).length();
        if (!Float.isFinite(length) || length <= 0) return DEFAULT_MAX_RUN_TICKS;
        return Math.max(RUN_GRACE_TICKS, Math.round(length * 20) + RUN_GRACE_TICKS);
    }

    protected Vec3 origin(CarriedMob mob) {
        Vec3 p = at == null ? null : mob.locator(at);
        if (Behaviors.finite(p)) return p;
        Vec3 eye = mob.getEyePosition();
        return Behaviors.finite(eye) ? eye : Vec3.ZERO;
    }

    protected Vec3 direction(CarriedMob mob) {
        Vec3 d = at == null ? null : mob.locatorDirection(at);
        if (Behaviors.finite(d) && d.lengthSqr() > 1e-6) return d.normalize();
        Vec3 view = mob.getViewVector(1f);
        return Behaviors.finite(view) && view.lengthSqr() > 1e-6 ? view.normalize() : new Vec3(0, 0, 1);
    }

    /** Living things near a place that this creature may hurt: not itself, its riders, whom it trusts, or its own kind when it does not fight that. */
    protected static List<LivingEntity> victims(CarriedMob mob, Vec3 at, double radius) {
        if (!Behaviors.finite(at) || !Behaviors.finite(radius) || radius <= 0) return List.of();
        return mob.level().getEntitiesOfClass(LivingEntity.class, new net.minecraft.world.phys.AABB(at, at).inflate(radius),
                e -> e != mob && e.isAlive() && !mcforall.runtime.Deed.spares(mob, e) && !e.isSpectator());
    }

    protected static boolean clear(CarriedMob mob, Vec3 from, Vec3 to) {
        if (!Behaviors.finite(from) || !Behaviors.finite(to)) return false;
        return mob.level().clip(new ClipContext(from, to, ClipContext.Block.COLLIDER, ClipContext.Fluid.NONE, mob)).getType() == HitResult.Type.MISS;
    }

    protected void hurt(CarriedMob mob, LivingEntity victim, float damage) {
        if (!Float.isFinite(damage) || damage <= 0 || victim == null || !victim.isAlive()) return;
        if (!(mob.level() instanceof ServerLevel level) || !victim.hurtServer(level, mob.damageSources().mobAttack(mob), damage)) return;
        for (Deed.Inflict i : inflict) i.on(victim, mob);
    }
}
