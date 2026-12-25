package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import net.minecraft.core.BlockPos;
import net.minecraft.util.Mth;
import net.minecraft.util.RandomSource;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.ai.goal.Goal;
import net.minecraft.world.level.pathfinder.Path;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;

import java.util.EnumSet;
import java.util.List;

/**
 * Fights its enemy. It first makes up its mind which attack it wants to do next, and then goes to where that one works: closer, further away, or up in the air. So it uses all that it
 * has, and there is a reason for where it goes. Between two attacks it moves around its enemy in its own {@link Style}. When it gets no further it goes around, jumps, flies or takes an
 * attack from afar; it only forgets its enemy when that is really gone.
 */
public final class Fight extends Goal {
    private static final double WALK = 1.3, SIDE = 0.75;   // times its walking speed
    private static final int THINK = 5, PATH = 10;         // ticks between two thoughts, and between two looks for a way
    private static final int PATIENCE = 70;                // ticks after which it takes any attack that fits, instead of the one that it wanted
    private static final int CYCLE = 20 * 22;              // ticks in which it is once in the air and once on the ground
    private static final int GONE = 20 * 12;               // ticks without a sight of its enemy, or of a way, before it lets go
    private static final double TOO_FAR = 24, TOO_HIGH = 4;

    private final CarriedMob mob;
    private final List<Attack> attacks;
    private final Style usual;
    private final List<Style> styles;
    private final double[] dice;
    private LivingEntity enemy;
    private Attack next, last, on;
    private int since, rests, path, slow, lost, turns, switches, side = 1, sideUntil, hops;
    private boolean cut, wasUp, going, direct;
    private Vec3 middle, mark, aimed;

    public Fight(CarriedMob mob, List<Attack> attacks) {
        this.mob = mob;
        this.attacks = attacks;
        styles = mob.behaviors(Style.class);
        usual = new Style(mob, new Behaviors.Params(new com.google.gson.JsonObject(), -1));
        dice = new double[attacks.size()];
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
        slow = lost = path = hops = 0;
        cut = false;
        mark = middle = mob.position();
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
        if (next == null || !next.open(mob) || (mob.tickCount + mob.getId()) % THINK == 0) think(target, style, sees);
        if (mob.tickCount >= rests && strike(target, style)) return;
        lost = sees && !cut || reaches(target) ? 0 : lost + 1;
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
        if (cut && more > 0) wish *= 0.1;                  // it cannot come there
        if (!sees && a.far() > 5) wish *= 0.5;
        return wish;
    }

    private void think(LivingEntity target, Style style, boolean sees) {
        Attack best = null;
        if (style.pick == Style.Pick.TURNS) {
            if (next != null && next.open(mob) && mob.tickCount - since < PATIENCE * 2) return;
            if (next != null) turns = attacks.indexOf(next) + 1;                                            // it did not come to that one
            else if (last != null) turns = attacks.indexOf(last) + 1;
            for (int i = 0; i < attacks.size() && best == null; i++) {
                Attack a = attacks.get((turns + i) % attacks.size());
                if (a.open(mob) && a.possible(mob) && a.waits(mob) < 60) best = a;
            }
        } else if (style.pick == Style.Pick.FIRST) {
            for (Attack a : attacks) if (best == null && a.open(mob) && a.possible(mob) && a.waits(mob) <= 0 && a.fits(mob, target)) best = a;
            for (Attack a : attacks) if (best == null && a.open(mob) && a.possible(mob) && a.waits(mob) < 20) best = a;
        } else {
            double most = 0;
            for (int i = 0; i < attacks.size(); i++) {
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
                if (a.ready(mob) && a.fits(mob, target) && (a != last || mob.tickCount - rests > PATIENCE) && (go == null || a.used() < go.used())) go = a;
            }
        }
        if (go == null) return false;
        if (off(target) > (go.turnsAlong() ? 55 : 150)) {  // first it looks at whom it is for
            face(target);
            return true;
        }
        go.start(mob);
        on = go;
        slow = 0;
        cut = false;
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
        slow = 0;
        mark = mob.position();
        if (goes.drives(mob)) return;
        if (up()) {                                        // what flies does not hang still in the air: it glides on, and looks at its enemy
            mob.flight().watch(target);
            Vec3 way = mob.getDeltaMovement().multiply(1, 0, 1);
            if (goes.far() < 5) mob.flight().goTo(beside(target, goes.far()), 0.5, 0.3);
            else mob.flight().goTo(inside(mob.position().add(way.scale(8)), style), 0.35, Math.max(1, mob.flight().above()));
        } else if (!mob.swimming()) {
            mob.getNavigation().stop();
            if (!goes.turnsAlong()) return;
            // A blow from near goes along with who walks away: it steps in until it lands
            float yaw = yaw(target.position());
            double apart = goes.distance(mob, target);
            boolean in = goes.far() < 5 && goes.before(mob) > 0 && apart > goes.far() * 0.4 && off(target) < 45 && mob.onGround() && steps(1, 0, yaw);
            mob.steps().step(in ? 1 : 0, 0, in ? WALK : 0, yaw);
        } else if (goes.far() < 5) {
            mob.swim().goTo(beside(target, goes.far()), 0.6);
        }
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
        if (up()) mob.flight().watch(target);
        else if (mob.swimming()) mob.swim().look(target);
        else mob.steps().step(0, 0, 0, yaw(target.position()));
    }

    // ---- up and down ----

    private int span(double share) {
        return (int) (CYCLE * share * (0.75 + mob.getRandom().nextDouble() * 0.5));
    }

    /** It is in the air for its share of the time, and it flies when that is the only way. */
    private void rises(Flight f, LivingEntity target, Style style) {
        boolean up = f.airborne();
        if (up != wasUp) switches = mob.tickCount + Math.max(40, span(up ? style.air : 1 - style.air));
        wasUp = up;
        double d = mob.distanceTo(target);
        boolean needs = d > TOO_FAR || target.getY() > mob.getY() + TOO_HIGH || cut || slow >= 2;
        if (!up) {
            if (needs || style.air > 0 && mob.tickCount >= switches) {
                slow = 0;
                cut = false;
                mob.steps().still();
                f.takeOff();
            }
        } else if (style.air < 0.95 && !needs && target.onGround() && d < 16 && mob.tickCount >= switches && (mob.tickCount + mob.getId()) % 10 == 0) {
            f.watch(null);
            f.land();
        }
    }

    // ---- moving: through the air and through water ----

    /** Around its enemy, and at it for an attack: a run from the side, not from a standstill. */
    private void inTheOpen(LivingEntity target, Style style, boolean air) {
        boolean ready = next != null && next.waits(mob) < 10 && mob.tickCount >= rests - 10;
        double half = mob.getBbWidth() / 2, reach = mob.definition().span(), d = next == null ? mob.distanceTo(target) : next.distance(mob, target);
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
                mob.flight().watch(target);
                go(inside(at.add(mob.getDeltaMovement().multiply(6, 0, 6)), style), 0.5, next.far() < 5 ? 0.4 : height(style), true);
            } else {
                mob.swim().look(target);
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
            follow(target, there, style);
            return;
        }
        going = false;
        mob.getNavigation().stop();
        slow = 0;
        cut = false;
        mark = mob.position();
        boolean back = d < least;
        double around = back ? 0.35 : style.circle;
        if (mob.tickCount > sideUntil) {                   // now this way, now that way, and now and then it stands and looks
            RandomSource r = mob.getRandom();
            side = r.nextDouble() < style.circle ? r.nextBoolean() ? 1 : -1 : 0;
            sideUntil = mob.tickCount + 25 + r.nextInt(50);
        }
        double ahead = back ? -1 : d > most * 0.9 ? 0.4 : 0, aside = side * around;
        float yaw = yaw(target.position());
        if ((ahead != 0 || aside != 0) && !steps(ahead, aside, yaw)) {
            side = -side;
            aside = 0;
            if (ahead != 0 && !steps(ahead, 0, yaw)) ahead = 0;
        }
        mob.steps().step(ahead, aside, back ? 1 : SIDE, yaw);
    }

    /** Whether there is room and ground for a step that way. */
    private boolean steps(double ahead, double aside, float yaw) {
        double r = Math.toRadians(yaw), x = -Math.sin(r) * ahead + Math.cos(r) * aside, z = Math.cos(r) * ahead + Math.sin(r) * aside, n = Math.hypot(x, z), far = 0.6 + mob.getBbWidth() * 0.3;
        if (n < 1e-3) return true;
        AABB there = mob.getBoundingBox().move(x / n * far, mob.maxUpStep() + 0.05, z / n * far);
        return mob.level().noCollision(mob, there) && !mob.level().noCollision(mob, there.move(0, -mob.maxUpStep() - 1.6, 0))
                && mob.level().getFluidState(BlockPos.containing(there.getCenter().x, mob.getY() - 0.5, there.getCenter().z)).isEmpty();
    }

    /** Whether it can walk there, or the next blocks of that, in a straight line. */
    private boolean straight(Vec3 there) {
        Vec3 way = there.subtract(mob.position()).multiply(1, 0, 1);
        double d = way.length(), up = mob.maxUpStep(), y = 0, deep = up + (there.y < mob.getY() - 1 ? 3 : 1.2);      // it jumps down to who is below it
        if (d < 1e-3) return true;
        for (double far = 0.7; far < Math.min(d, 7); far += 0.7) {
            AABB body = mob.getBoundingBox().deflate(0.02, 0, 0.02).move(way.x / d * far, y + up + 0.02, way.z / d * far);
            if (!mob.level().noCollision(mob, body)) return false;
            double down = 0;
            while (down < deep && mob.level().noCollision(mob, body.move(0, -down - 0.25, 0))) down += 0.25;
            if (down >= deep || !mob.level().getFluidState(BlockPos.containing(body.getCenter().x, body.minY - down - 0.3, body.getCenter().z)).isEmpty()) return false;
            y += up - down;
        }
        return Math.abs(there.y - mob.getY() - y) < 2.5 || d > 7;
    }

    /** After it, over land. When it hardly comes further in half a second it tries something else, and something more daring every time. */
    private void follow(LivingEntity target, Vec3 there, Style style) {
        if ((mob.tickCount + mob.getId()) % THINK == 0) direct = slow < 2 && mob.onGround() && straight(there);
        if (direct) {                                      // nothing in between: no steps from block to block, but straight at them
            mob.getNavigation().stop();
            mob.steps().step(1, 0, WALK, yaw(there));
            path = 0;
        } else if (mob.getNavigation().isDone() && mob.onGround() && slow < 2) {                                   // no way there, such as to something very far: straight on then
            float yaw = yaw(there);
            boolean free = steps(1, 0, yaw);
            mob.steps().step(free ? 1 : 0, 0, WALK, yaw);
        } else mob.steps().still();
        if ((mob.tickCount + mob.getId()) % PATH == 0) {
            Vec3 at = mob.position();
            boolean gets = at.subtract(mark).horizontalDistance() > 0.35 || Math.abs(at.y - mark.y) > 0.5 || !mob.onGround();
            slow = gets ? Math.max(0, slow - 1) : slow + 1;
            mark = at;
            if (slow >= 2 && slow % 2 == 0) hop(target);
        }
        if (direct) {
            cut = false;
            return;
        }
        if (--path > 0 && !(mob.getNavigation().isDone() && path < PATH - 4) && (aimed == null || aimed.distanceToSqr(there) < 9)) return;
        path = PATH * 2;
        aimed = there;
        Vec3 to = there;
        if (slow >= 3) {                                   // not straight at them: to a place beside them
            double a = mob.getRandom().nextDouble() * Math.PI * 2, r = 3 + mob.getBbWidth() * 2;
            to = there.add(Math.cos(a) * r, 0, Math.sin(a) * r);
        }
        Path way = mob.getNavigation().createPath(BlockPos.containing(to), 1);
        cut = way == null || !way.canReach();
        while (way != null && way.getNextNodeIndex() + 1 < way.getNodeCount()) {                             // a way begins where it stands: not back to that
            Vec3 at = mob.position(), one = way.getEntityPosAtNode(mob, way.getNextNodeIndex()), two = way.getEntityPosAtNode(mob, way.getNextNodeIndex() + 1);
            if (Math.abs(one.y - at.y) > 0.6 || Math.abs(two.y - at.y) > 0.6 || one.subtract(at).horizontalDistance() > 1 + mob.getBbWidth() / 2
                    || one.subtract(at).multiply(1, 0, 1).dot(two.subtract(one)) > 0) break;
            way.advance();
        }
        if (way != null) mob.getNavigation().moveTo(way, WALK);
        // At the end of a way that does not come there
        if (cut && mob.getNavigation().isDone() && mob.onGround() && ++hops % 2 == 0) hop(target);
    }

    /** A jump to the best place that its legs can reach: over a ledge, out of a hole, across a gap. */
    private void hop(LivingEntity target) {
        if (!mob.onGround()) return;
        Vec3 at = mob.position();
        boolean anywhere = slow >= 4;                      // nearer did not work: any other place then
        double best = at.distanceTo(target.position()) + (anywhere ? 4 : -0.7), high = Math.min(4, 1.3 + mob.getBbHeight() * 0.6);
        Vec3 spot = null;
        float yaw = yaw(target.position());
        for (int turn : new int[]{0, 25, -25, 55, -55, 85, -85}) {
            double r = Math.toRadians(yaw + (anywhere ? turn * 2 + mob.getRandom().nextInt(20) : turn));
            for (double far = 1.5 + mob.getBbWidth() * 0.5; far <= 3.5 + mob.getBbWidth(); far += 1) {
                double x = at.x - Math.sin(r) * far, z = at.z + Math.cos(r) * far;
                for (double y = Math.floor(at.y + high); y >= at.y - 5; y--) {
                    AABB body = mob.getBoundingBox().move(x - at.x, y - at.y + 0.02, z - at.z);
                    if (!mob.level().noCollision(mob, body)) break;
                    if (mob.level().noCollision(mob, body.move(0, -1, 0))) continue;
                    Vec3 there = new Vec3(x, y, z);
                    // The room above it: it goes up first
                    double d = there.distanceTo(target.position());
                    if (d < best && mob.level().noCollision(mob, mob.getBoundingBox().move(0, Math.max(0.6, y - at.y + 0.5), 0))) {
                        best = d;
                        spot = there;
                    }
                    break;
                }
            }
        }
        if (spot == null) return;
        Vec3 way = spot.subtract(at);
        int ticks = 11 + (int) (Math.max(0, way.y) * 3);
        double[] v = Cast.speeds(way.horizontalDistance(), way.y + 0.3, ticks, mob.getGravity());
        double flat = Math.max(1e-3, way.horizontalDistance());
        mob.getNavigation().stop();
        path = ticks;
        mob.setOnGround(false);
        mob.setDeltaMovement(way.x / flat * v[0], v[1], way.z / flat * v[0]);
        mob.needsSync = true;
    }
}
