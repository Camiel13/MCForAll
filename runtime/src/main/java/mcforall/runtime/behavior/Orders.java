package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import net.minecraft.util.Mth;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.ai.goal.Goal;
import net.minecraft.world.entity.ai.util.DefaultRandomPos;
import net.minecraft.world.phys.Vec3;

import java.util.EnumSet;

/** Moves a creature as its {@link Mind} told it, tick after tick, until it is told something else: over land, through water and through the air. While it is told nothing, or "usual", its other goals go on. */
final class Orders extends Goal {
    private static final double WALK = 1.7;                // times its walking speed: that of a fight
    private static final int PUSHED = 6;                   // ticks in which a push is not braked

    private enum Kind { USUAL, STAY, GO, AWAY, CIRCLE, STEP }

    private final CarriedMob mob;
    private final Legs legs;
    private Kind kind = Kind.USUAL;
    private Object to, look;                               // a creature or a place
    private double speed, near, height, ahead, aside;
    private int side, loose, blocked;
    private boolean lying;                                 // in a jump, or pushed: until it is on the ground again
    private Vec3 away;
    private Attack mine;                                   // the last one that the mind began
    private boolean told;                                  // where to go, since then

    Orders(CarriedMob mob) {
        this.mob = mob;
        legs = new Legs(mob);
        setFlags(EnumSet.of(Flag.MOVE, Flag.LOOK));
    }

    // ---- what it is told ----

    private void set(Kind k, Object to, double speed) {
        if (k != kind || !(to == this.to || to instanceof Vec3)) {
            legs.fresh();
            away = null;
        }
        kind = k;
        told = true;
        this.to = to;
        this.speed = Behaviors.clampFinite(speed, 1, 0, 5);
        near = 0;
        height = -1;
    }

    void began(Attack a) {
        mine = a;
        told = false;
    }

    void usual() {
        set(Kind.USUAL, null, 1);
        look = null;
    }

    void stay() {
        set(Kind.STAY, null, 0);
    }

    /** True once it is there. */
    boolean go(Object to, double speed, double near, double height) {
        set(Kind.GO, to, speed);
        this.near = Math.max(0, near);
        this.height = height;
        return there();
    }

    void away(Object from, double speed) {
        set(Kind.AWAY, from, speed);
    }

    void circle(Object around, double blocks, int side, double speed, double height) {
        boolean goes = kind == Kind.CIRCLE;
        set(Kind.CIRCLE, around, speed);
        near = Math.max(0.5, blocks);
        this.height = height;
        if (!goes || side != this.side && mob.tickCount > blocked) this.side = side;
    }

    void step(double ahead, double aside, double speed) {
        set(Kind.STEP, null, speed);
        this.ahead = Math.clamp(ahead, -1, 1);
        this.aside = Math.clamp(aside, -1, 1);
    }

    void look(Object at) {
        look = at;
    }

    void push(Vec3 v) {
        mob.setDeltaMovement(v);
        mob.needsSync = true;
        loose = mob.tickCount + PUSHED;
        if (mob.flight() != null) mob.flight().slip(PUSHED * 2);
        if (mob.swim() != null) mob.swim().slip(PUSHED * 2);
        lying = v.y > 0.1;
        if (lying) mob.setOnGround(false);
        mob.getNavigation().stop();
    }

    void jump(Vec3 there) {
        Swim s = mob.swimming() ? mob.swim() : null;
        if (s == null ? !mob.onGround() : !s.leaps()) return;
        Vec3 way = there == null ? new Vec3(0, 1.2, 0) : there.subtract(mob.position());
        double flat = way.horizontalDistance(), share = Math.min(1, 12 / Math.max(flat, 1e-3));
        int ticks = 11 + (int) (Math.max(0, way.y) * 3 + flat * 0.6);
        double[] v = Cast.speeds(flat * share, Math.clamp(way.y, -16, 5) + 0.2, ticks, mob.getGravity());
        double up = there == null ? s == null ? 0.42 : Math.min(1, 0.45 + mob.getBbHeight() * 0.12) : v[1];
        Vec3 by = new Vec3(way.x / Math.max(flat, 1e-3) * v[0], up, way.z / Math.max(flat, 1e-3) * v[0]);
        if (s != null) s.leap(by);
        else push(by);
    }

    boolean stuck() {
        return kind != Kind.USUAL && legs.slow >= 2;
    }

    // ---- where things are ----

    static Vec3 spot(Object o) {
        if (o instanceof LivingEntity e) return e.position();
        Vec3 p = Script.place(o);
        if (p == null || !Behaviors.finite(p)) throw new Script.Mistake("this is for somebody or a place, and not for " + Script.what(o));
        return p;
    }

    /** Blocks between it and somebody, or a place. */
    double gap(Object o) {
        if (!(o instanceof LivingEntity e)) return spot(o).distanceTo(mob.position());
        var a = mob.getBoundingBox();
        var b = e.getBoundingBox();
        double x = Math.max(0, Math.max(a.minX - b.maxX, b.minX - a.maxX)), y = Math.max(0, Math.max(a.minY - b.maxY, b.minY - a.maxY)), z = Math.max(0, Math.max(a.minZ - b.maxZ, b.minZ - a.maxZ));
        return Math.sqrt(x * x + y * y + z * z);
    }

    private boolean up() {
        return mob.flight() != null && mob.flight().airborne();
    }

    private boolean there() {
        if (to instanceof LivingEntity) return gap(to) <= Math.max(near, 0.5);
        Vec3 way = spot(to).subtract(mob.position());
        if (up() && height >= 0) way = way.multiply(1, 0, 1);
        if (mob.swimming()) way = mob.swim().reachable(spot(to)).subtract(mob.position());
        if (near > 0) return way.length() <= near;
        return up() || mob.swimming() ? way.length() < 1 + mob.getBbWidth() / 2 : way.horizontalDistance() < 0.7 && Math.abs(way.y) < 1.5;
    }

    private float yaw(Vec3 at) {
        return (float) Math.toDegrees(Math.atan2(-(at.x - mob.getX()), at.z - mob.getZ()));
    }

    // ---- moving ----

    @Override
    public boolean canUse() {
        return (kind != Kind.USUAL || goes() instanceof Attack a && a == mine && (a.holds() || plants(a))) && !mob.isVehicle() && !mob.isDeadOrDying();
    }

    /** An attack for which it stands on its feet: what it was told before that waits until it is over, or its feet would slide. */
    private boolean plants(Attack a) {
        return a == mine && !told && !up() && !mob.swimming() && !mob.definition().roams().contains(a.clip());
    }

    private Attack goes() {
        for (Attack a : mob.attacks()) if (a.running(mob)) return a;
        return null;
    }

    /** Where an attack warned on the ground, or came down, it stays until that is over. */
    private void hold() {
        if (up()) {
            mob.flight().led();
            mob.flight().watchAt(mob.position().add(Vec3.directionFromRotation(0, mob.getYRot()).scale(8)));
            mob.flight().hover();
        } else if (!mob.swimming()) {
            legs.here();
            mob.getNavigation().stop();
            mob.steps().still();
        }
    }

    @Override
    public boolean requiresUpdateEveryTick() {
        return true;
    }

    @Override
    public void stop() {
        mob.steps().still();
        mob.getNavigation().stop();
        if (mob.flight() != null) mob.flight().watch(null);
    }

    @Override
    public void tick() {
        if (to instanceof LivingEntity e && (e.isRemoved() || !e.isAlive())) stay();
        if (look instanceof LivingEntity e && (e.isRemoved() || !e.isAlive())) look = null;
        if (lying && mob.onGround() && mob.tickCount >= loose - PUSHED + 2) lying = false;
        Flight f = mob.flight();
        if (f != null && f.state() != Flight.State.GROUND && f.state() != Flight.State.AIR || mob.swim() != null && (mob.swim().gasping() || mob.swim().leaping())) return;
        Attack goes = goes();
        if (goes != null && goes.holds() && !(goes == mine && told)) {
            hold();
            return;
        }
        Object eyes = look != null ? look : kind == Kind.STAY || kind == Kind.CIRCLE && !up() && !mob.swimming() || goes != null && goes.turnsAlong() ? kind == Kind.CIRCLE ? to : mob.getTarget() : null;
        if (eyes instanceof LivingEntity e) mob.getLookControl().setLookAt(e, mob.turning() * 1.5f + 4, 30);
        else if (eyes != null) mob.getLookControl().setLookAt(spot(eyes).x, spot(eyes).y, spot(eyes).z, mob.turning() * 1.5f + 4, 30);
        if (goes != null && goes.drives(mob)) return;
        // Else its body goes where its nose points, and only its head looks. Also when it was sent to a place while it attacks: that is a run past them, and not sideways or backwards
        boolean aims = kind == Kind.STAY || kind == Kind.GO && there() || goes != null && goes.aims(mob) && !(up() && kind == Kind.GO && told && goes == mine && !(to instanceof LivingEntity));
        if (up()) inAir(f, aims || f.drifts() ? eyes : null);
        else if (mob.swimming()) inWater(mob.swim(), aims || mob.swim().drifts() ? eyes : null);
        else if (!lying && mob.tickCount >= loose) {
            if (goes != null && plants(goes)) stand(eyes);
            else onFoot(eyes);
        }
    }

    private void inAir(Flight f, Object eyes) {
        f.led();
        if (eyes instanceof LivingEntity e) f.watch(e);
        else if (eyes != null) f.watchAt(spot(eyes));
        else f.watch(null);
        Vec3 at = mob.position();
        double above = height >= 0 ? height : 0.3;
        switch (kind) {
            case GO -> {
                if (there()) f.hover();
                else f.goTo(short_(spot(to)), speed, above);
            }
            case AWAY -> f.goTo(at.add(from(spot(to)).scale(16)), speed, Math.max(f.low(), f.above()));
            case CIRCLE -> {
                Vec3 c = spot(to);
                double around = near + mob.getBbWidth() / 2, a = Math.atan2(at.z - c.z, at.x - c.x) + side * Math.min(1.1, Math.max(4, f.speed() * 14) / around);
                f.goTo(new Vec3(c.x + Math.cos(a) * around, c.y, c.z + Math.sin(a) * around), speed, height >= 0 ? height : f.low());
            }
            case STEP -> f.goTo(at.add(turned(look == null ? mob.getYRot() : yaw(spot(look)), f.drifts()).scale(8)), speed, Math.max(1, f.above()));
            default -> f.hover();
        }
    }

    private void inWater(Swim s, Object eyes) {
        if (eyes != null) s.look(spot(eyes));
        Vec3 at = mob.position();
        switch (kind) {
            case GO -> {
                if (there()) s.rest();
                else s.goTo(short_(spot(to)), speed);
            }
            case AWAY -> {
                if (away == null || s.arrived()) away = s.away(spot(to));
                s.goTo(away == null ? at.add(from(spot(to)).scale(8)) : away, speed);
            }
            case CIRCLE -> {
                Vec3 c = spot(to);
                double around = near + mob.getBbWidth() / 2, a = Math.atan2(at.z - c.z, at.x - c.x) + side * Math.min(1.1, 4 / around);
                s.goTo(new Vec3(c.x + Math.cos(a) * around, c.y, c.z + Math.sin(a) * around), speed);
            }
            case STEP -> s.goTo(at.add(turned(look == null ? mob.getYRot() : yaw(spot(look)), s.drifts()).scale(5)), speed);
            default -> s.rest();
        }
    }

    /** Not inside them, but beside them at the distance that is asked. */
    private Vec3 short_(Vec3 there) {
        if (!(to instanceof LivingEntity e)) return there;
        Vec3 way = mob.position().subtract(there).multiply(1, 0, 1);
        double d = way.length(), keep = Math.min(d, (e.getBbWidth() + mob.getBbWidth()) / 2 + near * 0.8);
        return d < 1e-3 ? there : there.add(way.scale(keep / d)).add(0, e.getBbHeight() * 0.3, 0);
    }

    private Vec3 from(Vec3 danger) {
        Vec3 way = mob.position().subtract(danger).multiply(1, 0, 1);
        return way.lengthSqr() < 1e-4 ? new Vec3(1, 0, 0) : way.normalize();
    }

    /** The way of a step, for who looks this way. Without a place to look at, what turns to where it goes would turn round and round for a step back: it brakes. */
    private Vec3 turned(float yaw, boolean drifts) {
        double r = Math.toRadians(yaw), ahead = drifts || look != null ? this.ahead : Math.max(0, this.ahead);
        return new Vec3(-Math.sin(r) * ahead - Math.cos(r) * aside, 0, Math.cos(r) * ahead - Math.sin(r) * aside);
    }

    private void onFoot(Object eyes) {
        switch (kind) {
            case GO -> {
                if (there()) stand(eyes);
                else walk(spot(to), eyes);
            }
            case AWAY -> {
                Vec3 danger = spot(to);
                float back = yaw(danger);
                if (eyes != null && legs.steps(-1, 0, back) && Math.abs(Mth.wrapDegrees(yaw(spot(eyes)) - back)) < 60) {
                    mob.getNavigation().stop();
                    mob.steps().step(-1, 0, speed, back);  // backwards, with its eyes on them
                    return;
                }
                if (away == null || away.subtract(mob.position()).horizontalDistance() < 2 || legs.slow >= 3) {
                    away = DefaultRandomPos.getPosAway(mob, 16, 7, danger);
                    legs.fresh();
                }
                Vec3 there = away == null ? mob.position().add(from(danger).scale(6)) : away;
                legs.follow(there, there, speed);
            }
            case CIRCLE -> {
                Vec3 c = spot(to);
                double apart = mob.position().subtract(c).horizontalDistance(), want = near + mob.getBbWidth() / 2 + (to instanceof LivingEntity e ? e.getBbWidth() / 2 : 0);
                if (apart > want + 3 || Math.abs(c.y - mob.getY()) > 3) {      // first it has to come there
                    walk(c, eyes);
                    return;
                }
                float yaw = yaw(c);
                double in = Math.clamp((apart - want) * 0.6, -1, 1), by = -side;
                if (!legs.steps(in, by, yaw)) {
                    if (mob.tickCount > blocked) {         // something in its way: around the other way, for a while
                        side = -side;
                        blocked = mob.tickCount + 30;
                    }
                    by = 0;
                    if (!legs.steps(in, 0, yaw)) in = 0;
                }
                mob.getNavigation().stop();
                mob.steps().step(in, by, speed, yaw);
            }
            case STEP -> {
                mob.getNavigation().stop();
                float yaw = eyes == null ? mob.getYRot() : yaw(spot(eyes));
                boolean free = legs.steps(ahead, -aside, yaw);
                mob.steps().step(free ? ahead : 0, free ? -aside : 0, speed, yaw);
            }
            default -> stand(eyes);
        }
    }

    private void stand(Object eyes) {
        legs.here();
        mob.getNavigation().stop();
        if (eyes == null || spot(eyes).subtract(mob.position()).horizontalDistance() < 0.3) mob.steps().still();
        else mob.steps().step(0, 0, 0, yaw(spot(eyes)));
    }

    /** There, sideways or backwards when it looks elsewhere and nothing is in between. */
    private void walk(Vec3 there, Object eyes) {
        if (look != null && eyes != null && legs.straight(there)) {
            double r = Math.toRadians(yaw(there) - yaw(spot(eyes))), a = Math.cos(r), b = -Math.sin(r);
            mob.getNavigation().stop();
            legs.here();
            mob.steps().step(a, b, speed * (a > 0.7 ? WALK : 1), yaw(spot(eyes)));
            return;
        }
        legs.follow(there, there, speed * WALK);
    }
}
