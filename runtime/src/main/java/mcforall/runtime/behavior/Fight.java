package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import net.minecraft.util.Mth;
import net.minecraft.util.RandomSource;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.ai.goal.Goal;
import net.minecraft.world.phys.Vec3;

import java.util.EnumSet;
import java.util.List;

/**
 * Fights its enemy. It first makes up its mind which attack it wants to do next, and then goes to where that one works: closer, further away, or up in the air. So it uses all that it
 * has, and there is a reason for where it goes. Between two attacks it moves around its enemy in its own {@link Style}. When it gets no further it goes around, jumps, flies or takes an
 * attack from afar; it only forgets its enemy when that is really gone.
 */
public final class Fight extends Goal {
    private static final double WALK = 1.7, SIDE = 0.56;   // times its walking speed
    private static final int THINK = 5;                    // ticks between two thoughts
    private static final int PATIENCE = 70;                // ticks after which it takes any attack that fits, instead of the one that it wanted
    private static final int CYCLE = 20 * 22;              // ticks in which it is once in the air and once on the ground
    private static final int GONE = 20 * 12;               // ticks without a sight of its enemy, or of a way, before it lets go
    private static final double TOO_FAR = 24, TOO_HIGH = 4;

    private final CarriedMob mob;
    private final List<Attack> attacks;
    private final Style usual;
    private final List<Style> styles;
    private final double[] dice;
    private final Legs legs;
    private LivingEntity enemy;
    private Attack next, last, on;
    private int since, rests, lost, came, turns, switches, side = 1, sideUntil;
    private boolean wasUp, going;
    private Vec3 middle;

    public Fight(CarriedMob mob, List<Attack> attacks) {
        this.mob = mob;
        this.attacks = attacks;
        styles = mob.behaviors(Style.class);
        usual = new Style(mob, new Behaviors.Params(new com.google.gson.JsonObject(), -1));
        dice = new double[attacks.size()];
        legs = new Legs(mob);
        setFlags(EnumSet.of(Flag.MOVE, Flag.LOOK));
    }

    @Override
    public boolean canUse() {
        LivingEntity t = mob.getTarget();
        return t != null && t.isAlive() && !t.isRemoved() && !mob.trusts(t) && !mob.isVehicle() && !mob.isDeadOrDying();
    }

    @Override
    public boolean requiresUpdateEveryTick() {
        return true;
    }

    @Override
    public void stop() {
        enemy = null;
        next = on = null;
        mob.steps().still();
        if (mob.flight() != null) mob.flight().watch(null);
        mob.halt();
    }

    private void begin(LivingEntity target) {
        enemy = target;
        next = null;
        lost = 0;
        legs.fresh();
        middle = mob.position();
        since = mob.tickCount;
        wasUp = up();
        switches = mob.tickCount + (wasUp ? span(style().air) : mob.getRandom().nextInt(20));
        side = mob.getId() % 2 == 0 ? 1 : -1;              // two of them go around both ways
        roll();
    }

    private Style style() {
        for (Style s : styles) if (s.fits(mob)) return s.resolve(mob, attacks);
        return usual.resolve(mob, attacks);
    }

    private boolean up() {
        return mob.flight() != null && mob.flight().airborne();
    }

    @Override
    public void tick() {
        LivingEntity target = mob.getTarget();
        if (target == null || !target.isAlive() || target.isRemoved() || mob.trusts(target) || !Behaviors.finite(target.position()) || !Behaviors.finite(mob.position())) {
            mob.setTarget(null);
            return;
        }
        if (target != enemy) begin(target);
        if (mob.swim() != null && mob.swim().gasping()) {  // a fish on land has something else to do
            mob.steps().still();
            mob.getNavigation().stop();
            return;
        }
        Style style = style();
        Flight f = mob.flight();
        mob.getLookControl().setLookAt(target, mob.turning() * 1.5f + 4, 30);
        if (up() && inside(mob.position(), style) != mob.position()) f.settle();
        Attack goes = null;
        for (Attack a : attacks) if (a.running(mob)) goes = a;
        if (goes != null) {
            during(goes, target, style);
            return;
        }
        if (on != null) {                                  // that was one: it breathes, and thinks of another
            RandomSource r = mob.getRandom();
            rests = mob.tickCount + (int) Math.round((style.restLeast + r.nextDouble() * (style.restMost - style.restLeast)) * 20);
            last = on;
            on = null;
            next = null;
            roll();
        }
        if (f != null && f.state() != Flight.State.GROUND && f.state() != Flight.State.AIR) return;         // let it come up or down
        boolean sees = mob.hasLineOfSight(target);
        if (f != null) rises(f, target, style);
        if (f != null && f.state() != Flight.State.GROUND && f.state() != Flight.State.AIR) return;
        if (next == null || !open(next, style) || (mob.tickCount + mob.getId()) % THINK == 0) think(target, style, sees);
        if (mob.tickCount >= rests && strike(target, style)) return;
        lost = sees && !legs.cut || reaches(target) ? 0 : lost + 1;
        if (lost > (sees ? GONE * 3 : GONE)) {
            mob.setTarget(null);
            return;
        }
        if (up()) inTheOpen(target, style, true);
        else if (mob.swimming()) inTheOpen(target, style, false);
        else onFoot(target, style);
    }

    // ---- which attack ----

    private void roll() {
        for (int i = 0; i < dice.length; i++) dice[i] = 0.6 + mob.getRandom().nextDouble() * 0.8;
    }

    /** How much it wants to do this one now: what is quickly there, what it did not do for a while, and not the same one again. */
    private double wish(int i, LivingEntity target, boolean sees) {
        Attack a = attacks.get(i);
        if (!a.open(mob) || !a.possible(mob)) return 0;
        double d = a.distance(mob, target), more = d - a.far(), less = a.near() - d;
        double speed = up() ? mob.flight().speed() * 20 : mob.swimming() ? mob.swim().speed() * 20 : mob.getAttributeValue(net.minecraft.world.entity.ai.attributes.Attributes.MOVEMENT_SPEED) * 14;
        double way = (more > 0 ? more : less > 0 ? less * 1.6 : 0) / Math.max(1, speed), wait = Math.max(0, a.waits(mob) - Math.max(0, rests - mob.tickCount)) / 20.0;
        double fresh = a.used() < 0 ? 1.4 : Math.min(1.2, 0.1 + (mob.tickCount - a.used()) / 300.0);
        if (a == last && attacks.size() > 1) fresh *= 0.3;
        double wish = a.weight() * fresh * dice[i] * Math.exp(-(way + wait) / 2.5);
        if (legs.cut && more > 0) wish *= 0.1;                  // it cannot come there
        if (!sees && a.far() > 5) wish *= 0.5;
        return wish;
    }

    /** Whether it may do this one now. Who goes through them in turn may have to take off or to land for it first. */
    private boolean open(Attack a, Style style) {
        return a.open(mob) || style.pick == Style.Pick.TURNS && mob.flight() != null && a.opens(mob, !up());
    }

    /** Whether it would do the same twice in a row, while it is one that does not and there is something else. */
    private boolean again(Attack a, Style style) {
        return a == last && style.pick == Style.Pick.OTHER && attacks.stream().anyMatch(o -> o != a && o.open(mob) && o.possible(mob));
    }

    private void think(LivingEntity target, Style style, boolean sees) {
        Attack best = null;
        if (style.pick == Style.Pick.TURNS) {
            if (next != null && open(next, style) && mob.tickCount - since < PATIENCE * 2) return;
            if (next != null) turns = attacks.indexOf(next) + 1;                                            // it did not come to that one
            else if (last != null) turns = attacks.indexOf(last) + 1;
            for (int i = 0; i < attacks.size() && best == null; i++) {
                Attack a = attacks.get((turns + i) % attacks.size());
                if (open(a, style) && a.possible(mob) && a.waits(mob) < 60) best = a;
            }
        } else if (style.pick == Style.Pick.FIRST) {
            for (Attack a : attacks) if (best == null && a.open(mob) && a.possible(mob) && a.waits(mob) <= 0 && a.fits(mob, target)) best = a;
            for (Attack a : attacks) if (best == null && a.open(mob) && a.possible(mob) && a.waits(mob) < 20) best = a;
        } else {
            double most = 0;
            for (int i = 0; i < attacks.size(); i++) {
                if (again(attacks.get(i), style)) continue;
                double w = wish(i, target, sees) * (attacks.get(i) == next ? 1.3 : 1);                       // it does not change its mind for nothing
                if (w <= most) continue;
                most = w;
                best = attacks.get(i);
            }
        }
        if (best == next) return;
        next = best;
        since = mob.tickCount;
    }

    /** Whether any attack that it may do now gets there from here. */
    private boolean reaches(LivingEntity target) {
        return attacks.stream().anyMatch(a -> a.open(mob) && a.fits(mob, target));
    }

    /** Begins the attack that it wants when that fits, or another one that fits when it waited long enough. */
    private boolean strike(LivingEntity target, Style style) {
        if (next == null || style.pack > 0 && others(target) >= style.pack) return false;
        Attack go = next.ready(mob) && next.fits(mob, target) ? next : null;
        if (go == null && style.pick != Style.Pick.TURNS && mob.tickCount - Math.max(since, rests) > PATIENCE / 2) {
            for (Attack a : attacks) {
                if (a.ready(mob) && a.fits(mob, target) && (a != last || mob.tickCount - rests > PATIENCE && !again(a, style)) && (go == null || a.used() < go.used())) go = a;
            }
        }
        if (go == null) return false;
        if (off(target) > (go.warns() ? 15 : go.turnsAlong() ? 55 : 150)) {  // first it looks at whom it is for
            face(target);
            return true;
        }
        go.start(mob);
        on = go;
        legs.here();
        mob.steps().still();
        mob.getNavigation().stop();
        if (mob.swim() != null) mob.swim().rest();
        return true;
    }

    /** How many of its own kind are at the same enemy right now. */
    private int others(LivingEntity target) {
        return mob.level().getEntitiesOfClass(CarriedMob.class, target.getBoundingBox().inflate(16),
                m -> m != mob && m.getType() == mob.getType() && m.getTarget() == target && m.attacks().stream().anyMatch(a -> a.running(m))).size();
    }

    // ---- while an attack goes on ----

    private void during(Attack goes, LivingEntity target, Style style) {
        on = goes;
        legs.here();
        if (goes.drives(mob)) return;
        if (goes.holds()) {                                // where it warned, there the blow comes
            if (up()) {
                mob.flight().watchAt(mob.position().add(Vec3.directionFromRotation(0, mob.getYRot()).scale(8)));
                if (mob.flight().state() == Flight.State.AIR) mob.flight().hover();
            } else if (!mob.swimming()) {
                mob.getNavigation().stop();
                mob.steps().still();
            }
            return;
        }
        if (up()) {                                        // what flies does not hang still in the air: it glides on, and looks at its enemy
            boolean aims = goes.aims(mob);
            mob.flight().watch(aims ? target : null);
            Vec3 way = mob.getDeltaMovement().multiply(1, 0, 1);
            if (!aims) mob.flight().goTo(inside(mob.position().add(Vec3.directionFromRotation(0, mob.getYRot()).scale(12)), style), 0.8, Math.max(1, height(style)));     // on past them
            else if (goes.far() < 5) mob.flight().goTo(beside(target, goes.far()), 0.5, 0.3);
            else mob.flight().goTo(inside(mob.position().add(way.scale(8)), style), 0.35, Math.max(1, mob.flight().above()));
        } else if (!mob.swimming()) {
            mob.getNavigation().stop();
            if (!goes.turnsAlong()) return;
            // A blow from near goes along with who walks away: it steps in until it lands
            float yaw = yaw(target.position());
            double apart = goes.distance(mob, target);
            boolean in = goes.far() < 5 && goes.before(mob) > 0 && apart > goes.far() * 0.4 && off(target) < 45 && mob.onGround() && legs.steps(1, 0, yaw);
            if (in || !walksOn(goes, target, style, yaw)) mob.steps().step(in ? 1 : 0, 0, in ? WALK : 0, yaw);
        } else if (goes.far() < 5) {
            mob.swim().goTo(beside(target, goes.far()), 0.6);
        } else if (goes.aims(mob)) {
            mob.swim().look(target);
        }
    }

    /** While its legs are free, such as for a shot, it goes on around its enemy, and backwards from who comes too near. */
    private boolean walksOn(Attack goes, LivingEntity target, Style style, float yaw) {
        if (goes.far() < 5 || !mob.definition().roams().contains(goes.clip()) || !mob.onGround()) return false;
        double ahead = mob.distanceTo(target) < style.near ? -0.7 : 0, aside = side * style.circle;
        if (ahead == 0 && Math.abs(aside) < 0.05 || !legs.steps(ahead, aside, yaw)) return false;
        mob.steps().step(ahead, aside, SIDE, yaw);
        return true;
    }

    /** Where it is close enough, on its own side of them: not inside them. */
    private Vec3 beside(LivingEntity target, double far) {
        Vec3 to = target.position().add(0, target.getBbHeight() * 0.3, 0), way = mob.position().subtract(to).multiply(1, 0, 1);
        double d = way.length();
        return d < 1e-3 ? to : to.add(way.scale(Math.min(d, target.getBbWidth() / 2 + mob.getBbWidth() / 2 + far * 0.25) / d));
    }

    private float yaw(Vec3 to) {
        return (float) Math.toDegrees(Math.atan2(-(to.x - mob.getX()), to.z - mob.getZ()));
    }

    /** Degrees between where its body looks and its enemy. */
    private float off(LivingEntity target) {
        return Math.abs(Mth.wrapDegrees(yaw(target.position()) - mob.yBodyRot));
    }

    private void face(LivingEntity target) {
        boolean near = target.position().subtract(mob.position()).horizontalDistance() < 3;
        if (up() && !near && !mob.flight().drifts()) {     // it turns to them as it flies: a curve
            mob.flight().watch(null);
            mob.flight().goTo(target.position(), 0.5, Math.max(1, mob.flight().above()));
        } else if (up()) mob.flight().watch(target);
        else if (mob.swimming()) mob.swim().look(target);
        else {                                             // it goes on as it turns, in a bend
            float yaw = yaw(target.position());
            boolean on = !near && legs.steps(1, 0, mob.getYRot());
            mob.steps().step(on ? 0.6 : 0, 0, on ? 1 : 0, yaw);
        }
    }

    // ---- up and down ----

    private int span(double share) {
        return (int) (CYCLE * share * (0.75 + mob.getRandom().nextDouble() * 0.5));
    }

    /** Ticks until it can do something in the air, or on the ground; -1 when there is nothing for there. */
    private int soonest(boolean air) {
        int least = -1;
        for (Attack a : attacks) if (a.opens(mob, air) && (least < 0 || a.waits(mob) < least)) least = a.waits(mob);
        return least;
    }

    /** It is in the air for its share of the time, it flies when that is the only way, and it goes to where it has something to do. */
    private void rises(Flight f, LivingEntity target, Style style) {
        boolean up = f.airborne();
        if (up != wasUp) {
            switches = mob.tickCount + Math.max(40, span(up ? style.air : 1 - style.air));
            came = mob.tickCount;
        }
        wasUp = up;
        int here = soonest(up), there = soonest(!up);
        boolean stays = style.air >= 0.95 && up || style.air <= 0 && !up;
        boolean goes = there >= 0 && (here < 0 || !stays && here > 60 && there < 20 && mob.tickCount - came > 60 || next != null && !next.open(mob) && next.opens(mob, !up));
        boolean time = (there >= 0 || here < 0) && !stays && mob.tickCount >= switches;
        double d = mob.distanceTo(target);
        boolean needs = d > TOO_FAR || target.getY() > mob.getY() + TOO_HIGH || legs.cut || legs.slow >= 2;
        if (!up) {
            if (needs || goes || time) {
                legs.here();
                mob.steps().still();
                f.takeOff();
            }
        } else if ((goes || time) && !needs && target.onGround() && d < 16 && (mob.tickCount + mob.getId()) % 10 == 0) {
            f.watch(null);
            f.land();
        }
    }

    // ---- moving: through the air and through water ----

    /** Around its enemy, and at it for an attack: a run from the side, not from a standstill. */
    private void inTheOpen(LivingEntity target, Style style, boolean air) {
        boolean ready = next != null && next.waits(mob) < 10 && mob.tickCount >= rests - 10;
        double half = mob.getBbWidth() / 2, reach = mob.definition().span() * mob.getScale(), d = next == null ? mob.distanceTo(target) : next.distance(mob, target);
        Vec3 at = mob.position(), to = target.position();
        if (air) mob.flight().watch(null);
        boolean sees = mob.hasLineOfSight(target);
        if (ready && d > next.far() * 0.85) {
            boolean close = next.far() < 5;
            Vec3 there = close ? beside(target, next.far()) : at.add(to.subtract(at).multiply(1, 0, 1).normalize().scale(Math.min(8, d - next.far() * 0.7)));
            go(inside(there, style), 1, close ? 0.4 : height(style), air);
            return;
        }
        if (ready && sees && d >= next.near()) {                 // here it works: turn to them while it goes on
            if (air) {
                go(inside(to, style), 0.5, next.far() < 5 ? 0.4 : height(style), true);
            } else {
                go(to, 0.3, 0, false);
            }
            return;
        }
        double around = Math.max(air ? 5 + reach : 2.5 + half, (style.near + style.far) / 2);
        if (ready && next.near() > 0) around = Math.max(around, Math.min(next.near() + 2, next.far()));
        if (!sees) around *= 0.6;                          // closer and lower, until it sees them again
        if (mob.tickCount > sideUntil || mob.horizontalCollision && mob.tickCount % 10 == 0) {
            if (mob.getRandom().nextInt(3) == 0 || mob.horizontalCollision) side = -side;
            sideUntil = mob.tickCount + 100 + mob.getRandom().nextInt(100);
        }
        double fast = air ? mob.flight().speed() : mob.swim().speed(), ahead = Math.min(1.1, Math.max(4, fast * 14) / around);
        double a = Math.atan2(at.z - to.z, at.x - to.x) + side * ahead;
        Vec3 there = new Vec3(to.x + Math.cos(a) * around, air ? to.y : to.y + Math.sin(mob.tickCount * 0.04 + mob.getId()) * 1.5, to.z + Math.sin(a) * around);
        go(inside(there, style), air ? 0.75 : 0.6, sees ? height(style) : 1, air);
    }

    private void go(Vec3 there, double share, double above, boolean air) {
        if (air) mob.flight().goTo(there, share, above);
        else mob.swim().goTo(there, share);
    }

    /** Somewhere between its lowest and its highest, slowly up and down. */
    private double height(Style s) {
        return s.low < 0 ? 4 : s.low + (s.high - s.low) * (0.5 + 0.5 * Math.sin(mob.tickCount * 0.02 + mob.getId()));
    }

    /** The nearest place on the ground that it does not leave. */
    private Vec3 inside(Vec3 there, Style style) {
        if (style.area <= 0) return there;
        Vec3 from = mob.home() != null && mob.home().place() != null ? mob.home().place() : middle, way = there.subtract(from).multiply(1, 0, 1);
        double d = way.length();
        return d <= style.area ? there : new Vec3(from.x + way.x / d * style.area, there.y, from.z + way.z / d * style.area);
    }

    // ---- moving: on foot ----

    private void onFoot(LivingEntity target, Style style) {
        boolean ready = next != null && next.waits(mob) < 15 && mob.tickCount >= rests - 10;
        double apart = Math.sqrt(target.getBoundingBox().distanceToSqr(mob.position().add(0, mob.getBbHeight() / 2, 0))) - mob.getBbWidth() / 2;
        double d = ready ? next.distance(mob, target) : apart, least = ready ? next.near() : style.near, most = ready ? next.far() * 0.85 : style.far;
        boolean sees = mob.hasLineOfSight(target);
        Vec3 there = inside(target.position(), style);
        if (there != target.position() && mob.position().subtract(there).horizontalDistance() < 1.5) {        // as far as it goes: it waits there, and looks
            face(target);
            mob.getNavigation().stop();
            return;
        }
        boolean goes = going;                              // once it goes it comes well within reach, or it would start and stop at the border
        if (d > (goes ? most * 0.8 : most) || !sees || Math.abs(target.getY() - mob.getY()) > 1.5 + mob.getBbHeight() * 0.5 && (next == null || next.far() < 6)) {      // right above them is not near them
            going = true;
            legs.follow(target.position(), there, WALK);
            return;
        }
        going = false;
        mob.getNavigation().stop();
        legs.here();
        boolean back = d < least;
        double around = back ? 0.35 : style.circle;
        if (mob.tickCount > sideUntil) {                   // now this way, now that way, and now and then it stands and looks
            RandomSource r = mob.getRandom();
            side = r.nextDouble() < style.circle ? r.nextBoolean() ? 1 : -1 : 0;
            sideUntil = mob.tickCount + 25 + r.nextInt(50);
        }
        double ahead = back ? -1 : d > most * 0.9 ? 0.4 : 0, aside = side * around;
        float yaw = yaw(target.position());
        if ((ahead != 0 || aside != 0) && !legs.steps(ahead, aside, yaw)) {
            side = -side;
            aside = 0;
            if (ahead != 0 && !legs.steps(ahead, 0, yaw)) ahead = 0;
        }
        mob.steps().step(ahead, aside, back ? 1 : SIDE, yaw);
    }
}
