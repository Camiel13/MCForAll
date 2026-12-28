package mcforall.runtime.fx;

import net.minecraft.world.phys.AABB;
import org.joml.Matrix3d;
import org.joml.Quaterniond;
import org.joml.Vector3d;

import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.IdentityHashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.function.Function;

/**
 * Moves bodies: one tick in small steps, in which everything that touches is worked out together, so that a stack stands. Bodies that cannot reach each other
 * in this tick are worked out apart, and what lies still sleeps until something wakes it, one pile at a time.
 */
public final class Solver {
    private static final double STEP = 0.12, SLOP = 0.004, WAKES = 0.6, CALM = 0.05, DRAG_WET = 2.5, RIGHTS = 45;
    private static final int LEAST = 6, MOST = 20, ROUNDS = 8, OUTS = 4, FIRM = 6, QUIET = 6, LEANING = 50;

    /** What is around the bodies. */
    public interface World {
        /** The boxes of all blocks that touch an area. */
        List<AABB> solid(AABB area);

        /** The water, or whatever else flows, between two heights, or null. */
        default Fluid fluid(double x, double low, double high, double z) {
            return null;
        }

        /** What lies under it. */
        default Ground ground(double x, double y, double z) {
            return Ground.PLAIN;
        }
    }

    /** {@code top}: how high it stands. {@code density}: as water is 1. The rest: how fast it streams. */
    public record Fluid(double top, double density, double streamX, double streamZ) {}

    /** {@code grip}: 1 is an ordinary block, 0 nothing holds on. {@code bounce}: at least this. */
    public record Ground(double grip, double bounce) {
        public static final Ground PLAIN = new Ground(1, 0);
    }

    /** What a body meets in one tick. */
    private record Around(List<AABB> blocks, Fluid fluid, Ground ground) {}

    private Solver() {}

    public static void tick(List<RigidBody> all, double seconds, World world) {
        for (RigidBody b : all) {
            b.hit = 0;
            b.guard();
        }
        for (RigidBody a : all) {                          // whoever comes with some speed wakes what it may hit
            if (a.asleep || a.velocity.lengthSquared() < WAKES * WAKES) continue;
            for (RigidBody b : all) if (b.asleep && near(a, b, seconds)) b.wake();
        }
        Map<RigidBody, List<RigidBody>> groups = new IdentityHashMap<>();
        List<List<RigidBody>> order = new ArrayList<>();
        List<RigidBody[]> pairs = new ArrayList<>();
        for (int i = 0; i < all.size(); i++) {
            RigidBody a = all.get(i);
            for (int k = 0; k < i; k++) {
                RigidBody b = all.get(k);
                if (a.asleep && b.asleep || !near(a, b, seconds)) continue;
                pairs.add(a.asleep ? new RigidBody[]{b, a} : new RigidBody[]{a, b});
                if (a.asleep || b.asleep) continue;
                List<RigidBody> ga = groups.get(a), gb = groups.get(b);
                if (ga == null) {
                    gb.add(a);
                    groups.put(a, gb);
                } else if (ga != gb) {
                    gb.addAll(ga);
                    for (RigidBody g : ga) groups.put(g, gb);
                    ga.clear();
                }
            }
            if (!a.asleep && groups.get(a) == null) {
                List<RigidBody> alone = new ArrayList<>(List.of(a));
                groups.put(a, alone);
                order.add(alone);
            }
        }
        Map<List<RigidBody>, List<RigidBody[]>> together = new IdentityHashMap<>();
        for (RigidBody[] p : pairs) together.computeIfAbsent(groups.get(p[0]), g -> new ArrayList<>()).add(p);
        for (List<RigidBody> group : order) {
            if (!group.isEmpty()) run(group, together.getOrDefault(group, List.of()), seconds, world);
        }
    }

    private static boolean near(RigidBody a, RigidBody b, double seconds) {
        double reach = a.radius + b.radius + 0.05 + (a.velocity.length() + b.velocity.length() + (a.gravity + b.gravity) * seconds) * seconds;
        return a.at.distanceSquared(b.at) < reach * reach;
    }

    private static void run(List<RigidBody> bodies, List<RigidBody[]> pairs, double seconds, World world) {
        int steps = LEAST;
        List<Around> around = new ArrayList<>();
        for (RigidBody b : bodies) {
            double way = b.velocity.length() * seconds + Math.abs(b.gravity) * seconds * seconds, reach = b.radius + way + 0.1;
            double most = Math.max(way, b.ball ? 0 : b.spin.length() * b.radius * seconds * 0.7);
            steps = Math.max(steps, (int) Math.ceil(most / Math.clamp(b.thin * 1.5, STEP / 3, STEP)));
            List<AABB> blocks = joined(world.solid(new AABB(b.at.x - reach, b.at.y - reach, b.at.z - reach, b.at.x + reach, b.at.y + reach, b.at.z + reach)));
            if (b.hook != null) blocks = blocks.stream().filter(box -> box.distanceToSqr(new net.minecraft.world.phys.Vec3(b.hook.at().x, b.hook.at().y, b.hook.at().z)) > 0.01).toList();
            around.add(new Around(blocks, world.fluid(b.at.x, b.at.y - b.radius, b.at.y + b.radius, b.at.z), world.ground(b.at.x, b.at.y - b.radius - 0.1, b.at.z)));
            b.touching = false;
            b.points = 0;
            b.place = around.size() - 1;
        }
        for (RigidBody[] p : pairs) p[1].look();
        steps = Math.min(steps, MOST);
        double dt = seconds / steps;
        List<Touch> touches = new ArrayList<>();
        double most = 0;                                    // what one point carries when all of them lie on it
        for (RigidBody b : bodies) most += 1.5 * b.mass() * Math.abs(b.gravity);
        for (int step = 0; step < steps; step++) {
            for (int i = 0; i < bodies.size(); i++) forces(bodies.get(i), around.get(i), dt);
            touches.clear();
            for (int i = 0; i < bodies.size(); i++) {
                RigidBody b = bodies.get(i);
                int from = touches.size();
                Touch.blocks(touches, b, around.get(i).blocks, margin(b, dt));
                b.points = touches.size() - from;
            }
            for (RigidBody[] p : pairs) Touch.bodies(touches, p[0], p[1], margin(p[0], dt) + margin(p[1], dt));
            for (Touch t : touches) begin(t, dt, around.get(t.a.place).ground);
            for (Touch t : touches) goOn(t, most * dt);
            for (int round = 0; round < ROUNDS; round++) {
                for (RigidBody b : bodies) if (b.hook != null) hold(b, false, dt);
                for (int i = touches.size() - 1; i >= 0; i--) slide(touches.get(i));
                for (int i = touches.size() - 1; i >= 0; i--) push(touches.get(i));      // the ground last: that gives way to nothing
            }
            firm(touches);
            for (int round = 0; round < OUTS; round++) {
                for (RigidBody b : bodies) if (b.hook != null) hold(b, true, dt);
                for (int i = touches.size() - 1; i >= 0; i--) out(touches.get(i), dt);
            }
            for (RigidBody b : bodies) {
                b.touches.clear();
                b.stands = b.pressed = false;
                b.at.fma(dt, b.velocity).fma(dt, b.out);
                turn(b, b.spin.x + b.turnOut.x, b.spin.y + b.turnOut.y, b.spin.z + b.turnOut.z, dt);
                b.out.zero();
                b.turnOut.zero();
            }
            for (Touch t : touches) {
                if (t.pushed <= 0) continue;
                t.a.touches.add(t);
                if (t.b != null) t.b.pressed = true;
            }
            for (RigidBody b : bodies) rub(b, dt);
        }
        rest(bodies, touches, around);
    }

    /**
     * Something heavy on something light: the rounds do not get that far, and it would press what is under it into the ground, which then throws it back. So last of all, from the
     * ground up, what stands on something that itself cannot go down takes that as it takes a block.
     */
    private static void firm(List<Touch> touches) {
        List<Touch> up = null;
        for (Touch t : touches) {
            if (t.b == null && t.ny > 0.6 && t.pushed > 0) t.a.stands = true;
            else if (t.b != null && Math.abs(t.ny) > 0.6 && t.pushed > 0) (up == null ? up = new ArrayList<>() : up).add(t);
        }
        if (up == null) return;
        up.sort(Comparator.comparingDouble(t -> t.a.at.y + t.ra.y));
        double[] given = new double[up.size()];
        for (int round = 0; round < FIRM; round++) for (int i = 0; i < given.length; i++) {
            Touch t = up.get(i);
            RigidBody below = t.ny > 0 ? t.b : t.a, above = t.ny > 0 ? t.a : t.b;
            if (!below.stands && !below.asleep || above.asleep) continue;
            above.stands = true;
            double lacks = t.wanted - along(t, t.nx, t.ny, t.nz), way = t.ny > 0 ? 1 : -1;
            Vector3d r = t.ny > 0 ? t.ra : t.rb;
            double had = given[i];
            given[i] = Math.max(0, had + lacks / ease(above, r, t.nx, t.ny, t.nz));
            if (given[i] != had) apply(above, r, t.nx * way, t.ny * way, t.nz * way, given[i] - had);
        }
    }

    private static double margin(RigidBody b, double dt) {
        return SLOP * 2 + (b.velocity.length() + (b.ball ? 0 : b.spin.length() * b.radius)) * dt;
    }

    /** Boxes that lie against each other as one: over a floor of blocks nothing has to stumble. */
    static List<AABB> joined(List<AABB> boxes) {
        if (boxes.size() < 2) return boxes;
        List<AABB> now = join(boxes, b -> b.minX, b -> b.maxX, b -> List.of(b.minY, b.maxY, b.minZ, b.maxZ), (a, b) -> new AABB(a.minX, a.minY, a.minZ, b.maxX, a.maxY, a.maxZ));
        now = join(now, b -> b.minZ, b -> b.maxZ, b -> List.of(b.minY, b.maxY, b.minX, b.maxX), (a, b) -> new AABB(a.minX, a.minY, a.minZ, a.maxX, a.maxY, b.maxZ));
        return join(now, b -> b.minY, b -> b.maxY, b -> List.of(b.minX, b.maxX, b.minZ, b.maxZ), (a, b) -> new AABB(a.minX, a.minY, a.minZ, a.maxX, b.maxY, a.maxZ));
    }

    private static List<AABB> join(List<AABB> boxes, Function<AABB, Double> low, Function<AABB, Double> high, Function<AABB, List<Double>> side, java.util.function.BinaryOperator<AABB> both) {
        Map<List<Double>, List<AABB>> rows = new LinkedHashMap<>();
        for (AABB b : boxes) rows.computeIfAbsent(side.apply(b), k -> new ArrayList<>()).add(b);
        List<AABB> out = new ArrayList<>();
        for (List<AABB> row : rows.values()) {
            row.sort(Comparator.comparing(low));
            AABB last = null;
            for (AABB b : row) {
                if (last != null && low.apply(b) <= high.apply(last) + 1e-6) last = high.apply(b) > high.apply(last) ? both.apply(last, b) : last;
                else {
                    if (last != null) out.add(last);
                    last = b;
                }
            }
            out.add(last);
        }
        return out;
    }

    // ---- what moves it ----

    private static void forces(RigidBody b, Around around, double dt) {
        b.look();
        b.velocity.y -= b.gravity * dt;
        b.floats = false;
        if (around.fluid != null) float_(b, around.fluid, dt);
        b.velocity.mul(Math.exp(-b.drag * dt));
        b.spin.mul(Math.exp(-0.05 * dt));
        RigidBody.Hook h = b.hook;
        if (h == null) return;
        if (h.spring() > 0) {                               // as if the step was already over, or a stiff one would shake itself to pieces
            Quaterniond off = new Quaterniond(b.turn).mul(new Quaterniond(h.rest()).conjugate());
            if (off.w < 0) off.set(-off.x, -off.y, -off.z, -off.w);
            double sin = Math.sqrt(off.x * off.x + off.y * off.y + off.z * off.z), angle = sin < 1e-9 ? 2 : 2 * Math.atan2(sin, off.w) / sin;
            double w = 2 * Math.PI * h.spring(), k = w * w, c = 2 * h.damping() * w;
            b.spin.fma(-dt * k * angle, new Vector3d(off.x, off.y, off.z)).mul(1 / (1 + dt * c + dt * dt * k));
            return;
        }
        double less = Math.exp(-3 * h.damping() * dt);
        b.spin.mul(less);
        b.velocity.mul(less);
    }

    /** Every corner that is under water is carried by it, so it turns until it floats well, bobs, and goes along with a stream. */
    private static void float_(RigidBody b, Fluid f, double dt) {
        double mass = b.mass(), all = 0;
        for (RigidBody.Shape s : b.shapes) {
            double part = b.volume / b.shapes.size(), soft = Math.max(0.05, Math.min(s.hx(), Math.min(s.hy(), s.hz())));
            if (b.shapes.size() > 1) part = 8 * s.hx() * s.hy() * s.hz();
            for (int k = 0; k < 8; k++) {
                Vector3d r = b.turn.transform(new Vector3d(s.x() + (k % 2 - 0.5) * s.hx(), s.y() + (k / 2 % 2 - 0.5) * s.hy(), s.z() + (k / 4 - 0.5) * s.hz()));
                double in = Math.clamp((f.top - b.at.y - r.y) / soft + 0.5, 0, 1);
                if (in == 0) continue;
                all += in / 8 / b.shapes.size();
                double lift = Math.min(f.density * part / 8, 3 * mass / 8) * in * b.gravity * dt;
                double slow = (1 - Math.exp(-DRAG_WET * dt)) * mass / 8 / b.shapes.size() * in;
                Vector3d v = speed(b, r).mul(-1).add(f.streamX, 0, f.streamZ).mul(slow).add(0, lift, 0);
                b.velocity.fma(b.light, v);
                b.spin.add(b.heavy.transform(new Vector3d(r).cross(v)));
            }
        }
        b.floats = all > 0.05 && b.density < f.density;
        if (!b.floats || b.ball) return;
        Vector3d best = null;                              // a cube would rather float on a corner, but nobody expects that of a crate
        for (Vector3d axis : new Vector3d[]{new Vector3d(1, 0, 0), new Vector3d(0, 1, 0), new Vector3d(0, 0, 1)}) {
            b.turn.transform(axis);
            if (best == null || Math.abs(axis.y) > Math.abs(best.y)) best = axis;
        }
        b.spin.fma(RIGHTS * Math.min(1, all) * dt * Math.signum(best.y), best.cross(0, 1, 0));
    }

    private static void turn(RigidBody b, double x, double y, double z, double dt) {
        double fast = Math.sqrt(x * x + y * y + z * z);
        if (fast < 1e-7) return;
        b.turn.premul(new Quaterniond().rotationAxis(fast * dt, x / fast, y / fast, z / fast)).normalize();
    }

    /** Rolling and turning on the ground costs some speed: nothing is perfectly round or hard. */
    private static void rub(RigidBody b, double dt) {
        if (b.touches.isEmpty() && !b.pressed) return;
        b.touching = true;
        if (!b.ball) {
            double edge = b.spin.length() * b.radius;          // what falls over does so freely; only the last wobbling dies out
            b.spin.mul(Math.exp(-(0.3 + 3.5 * b.friction / (1 + edge * edge * 2)) * dt));
            return;
        }
        double brake = (0.04 + 0.16 * b.friction) * Math.max(0, b.gravity) * dt, v = b.velocity.length(), w = b.spin.length() * b.hx;
        if (b.touches.stream().noneMatch(t -> t.ny > 0.5)) return;
        if (v > 1e-9) b.velocity.mul(Math.max(0, 1 - brake / v));
        if (w > 1e-9) b.spin.mul(Math.max(0, 1 - brake / w));
    }

    // ---- what stops it ----

    private static Vector3d speed(RigidBody b, Vector3d r) {
        return new Vector3d(b.spin.y * r.z - b.spin.z * r.y + b.velocity.x, b.spin.z * r.x - b.spin.x * r.z + b.velocity.y, b.spin.x * r.y - b.spin.y * r.x + b.velocity.z);
    }

    private static boolean moves(RigidBody b) {
        return b != null && !b.asleep;
    }

    /** How fast {@code a} goes along a line as seen from the other. */
    private static double along(Touch t, double x, double y, double z) {
        Vector3d v = speed(t.a, t.ra);
        double s = v.x * x + v.y * y + v.z * z;
        if (!moves(t.b)) return s;
        v = speed(t.b, t.rb);
        return s - v.x * x - v.y * y - v.z * z;
    }

    private static double ease(RigidBody b, Vector3d r, double x, double y, double z) {
        Vector3d c = new Vector3d(r.y * z - r.z * y, r.z * x - r.x * z, r.x * y - r.y * x);
        return b.light + b.heavy.transform(c, new Vector3d()).dot(c);
    }

    private static double mass(Touch t, double x, double y, double z) {
        return 1 / (ease(t.a, t.ra, x, y, z) + (moves(t.b) ? ease(t.b, t.rb, x, y, z) : 0));
    }

    private static void apply(RigidBody b, Vector3d r, double x, double y, double z, double p) {
        b.velocity.add(x * p * b.light, y * p * b.light, z * p * b.light);
        b.spin.add(b.heavy.transform(new Vector3d(r.y * z - r.z * y, r.z * x - r.x * z, r.x * y - r.y * x).mul(p)));
    }

    private static void apply(Touch t, double x, double y, double z, double p) {
        if (p == 0) return;
        apply(t.a, t.ra, x, y, z, p);
        if (moves(t.b)) apply(t.b, t.rb, x, y, z, -p);
    }

    private static void begin(Touch t, double dt, Ground ground) {
        if (Math.abs(t.nx) > 0.6) t.t.set(t.ny, -t.nx, 0).normalize();
        else t.t.set(0, t.nz, -t.ny).normalize();
        t.u.set(t.nx, t.ny, t.nz).cross(t.t);
        t.massN = mass(t, t.nx, t.ny, t.nz);
        t.massT = mass(t, t.t.x, t.t.y, t.t.z);
        t.massU = mass(t, t.u.x, t.u.y, t.u.z);
        t.dt = dt;
        double grip = t.b == null ? ground.grip : t.b.friction, bounce = t.b == null ? ground.bounce : t.b.bounce;
        t.grip = t.b == null ? t.a.friction * grip : Math.sqrt(t.a.friction * grip);
        double into = -along(t, t.nx, t.ny, t.nz);
        t.wanted = -Math.max(0, t.apart) / dt;
        if (into > 0 && t.apart < into * dt) {              // it gets there in this step
            double left = RigidBody.left(t.b == null ? Math.max(t.a.bounce, bounce) : Math.min(t.a.bounce, bounce), into);
            if (left > 0) t.wanted = left * into;
            t.a.felt(into, t.a.at.x + t.ra.x, t.a.at.y + t.ra.y, t.a.at.z + t.ra.z);
            if (t.b != null) t.b.felt(into, t.a.at.x + t.ra.x, t.a.at.y + t.ra.y, t.a.at.z + t.ra.z);
        }
    }

    /** Start with what held it in the step before, but not with the blow of a fall: that is over. */
    private static void goOn(Touch t, double most) {
        double near = 0.01 * t.a.radius * t.a.radius;
        Touch last = null;
        for (Touch o : t.a.touches) {
            double far = o.own.distanceSquared(t.own);
            if (o.b == t.b && far < near && o.nx * t.nx + o.ny * t.ny + o.nz * t.nz > 0.95) {
                near = far;
                last = o;
            }
        }
        if (last == null || t.wanted > 0) return;
        t.a.touches.remove(last);
        double part = t.dt / last.dt;                         // the steps of this tick may be longer or shorter
        if (last.pushed * part > most) part = most / last.pushed;
        t.pushed = last.pushed * part;
        Vector3d s = new Vector3d(last.t).mul(last.slidT).fma(last.slidU, last.u).mul(part);
        t.slidT = s.dot(t.t);
        t.slidU = s.dot(t.u);
        apply(t, t.nx, t.ny, t.nz, t.pushed);
        apply(t, t.t.x, t.t.y, t.t.z, t.slidT);
        apply(t, t.u.x, t.u.y, t.u.z, t.slidU);
    }

    private static void push(Touch t) {
        double before = t.pushed;
        t.pushed = Math.max(0, before + (t.wanted - along(t, t.nx, t.ny, t.nz)) * t.massN);
        apply(t, t.nx, t.ny, t.nz, t.pushed - before);
    }

    private static void slide(Touch t) {
        double most = t.grip * t.pushed, bt = t.slidT, bu = t.slidU;
        t.slidT -= along(t, t.t.x, t.t.y, t.t.z) * t.massT;
        t.slidU -= along(t, t.u.x, t.u.y, t.u.z) * t.massU;
        double l = Math.sqrt(t.slidT * t.slidT + t.slidU * t.slidU);
        if (l > most) {
            t.slidT *= most / Math.max(l, 1e-12);
            t.slidU *= most / Math.max(l, 1e-12);
        }
        apply(t, t.t.x, t.t.y, t.t.z, t.slidT - bt);
        apply(t, t.u.x, t.u.y, t.u.z, t.slidU - bu);
    }

    /** Out of each other, with a movement of its own that is forgotten afterwards: it adds no speed. */
    private static void out(Touch t, double dt) {
        if (t.apart > -SLOP) return;
        Vector3d n = new Vector3d(t.nx, t.ny, t.nz);
        double now = new Vector3d(t.a.turnOut).cross(t.ra).add(t.a.out).dot(n) - (moves(t.b) ? new Vector3d(t.b.turnOut).cross(t.rb).add(t.b.out).dot(n) : 0);
        double before = t.out;
        t.out = Math.max(0, before + (Math.min(0.25 * (-t.apart - SLOP) / dt, 4) - now) * t.massN);
        double p = t.out - before;
        t.a.out.fma(p * t.a.light, n);
        t.a.turnOut.add(t.a.heavy.transform(new Vector3d(t.ra).cross(n).mul(p)));
        if (!moves(t.b)) return;
        t.b.out.fma(-p * t.b.light, n);
        t.b.turnOut.add(t.b.heavy.transform(new Vector3d(t.rb).cross(n).mul(-p)));
    }

    /** The hook stays where it is, and it turns only around its axis if it has one. {@code place}: bring back what is off, else take away the speed. */
    private static void hold(RigidBody b, boolean place, double dt) {
        RigidBody.Hook h = b.hook;
        Vector3d r = b.turn.transform(h.own(), new Vector3d()), v = place ? b.out : b.velocity, w = place ? b.turnOut : b.spin;
        Vector3d wrong = new Vector3d(w).cross(r).add(v);
        if (place) wrong.fma(0.3 / dt, new Vector3d(b.at).add(r).sub(h.at()));
        Matrix3d x = new Matrix3d(0, r.z, -r.y, -r.z, 0, r.x, r.y, -r.x, 0);          // times a vector: r × it
        Matrix3d k = new Matrix3d(x).mul(b.heavy).mul(new Matrix3d(x).transpose());
        k.m00 += b.light;
        k.m11 += b.light;
        k.m22 += b.light;
        Vector3d p = k.invert().transform(wrong).negate();
        v.fma(b.light, p);
        w.add(b.heavy.transform(new Vector3d(r).cross(p)));
        if (h.axis() == null) return;
        w.set(new Vector3d(h.axis()).mul(w.dot(h.axis())));
        if (!place) return;                                 // it cannot lean any other way, but it may have been put down so
        Vector3d now = b.turn.transform(new Quaterniond(h.rest()).conjugate().transform(new Vector3d(h.axis())));
        w.fma(0.3 / dt, now.cross(h.axis()));
    }

    // ---- rest ----

    private static void rest(List<RigidBody> bodies, List<Touch> touches, List<Around> around) {
        Map<RigidBody, Set<RigidBody>> piles = new IdentityHashMap<>();
        for (int i = 0; i < bodies.size(); i++) {
            RigidBody b = bodies.get(i);
            Fluid f = around.get(i).fluid;
            boolean streams = b.floats && (f.streamX != 0 || f.streamZ != 0);
            double calm = b.hook != null || b.floats ? CALM / 20 : CALM;
            b.quiet = (b.touching || b.floats || b.hook != null) && !streams && b.velocity.lengthSquared() < calm && b.spin.lengthSquared() * b.radius * b.radius < calm * 1.6 ? b.quiet + 1 : 0;
            Set<RigidBody> own = Collections.newSetFromMap(new IdentityHashMap<>());
            own.add(b);
            piles.put(b, own);
        }
        for (Touch t : touches) {
            if (t.b == null || t.pushed <= 0) continue;
            t.a.points++;
            t.b.points++;
            Set<RigidBody> a = piles.get(t.a), b = piles.get(t.b);
            if (b == null) {                                // it lies on a pile that sleeps
                a.add(t.b);
                a.addAll(t.b.pile);
            } else if (a != b) {
                a.addAll(b);
                for (RigidBody m : b) if (piles.containsKey(m)) piles.put(m, a);
            }
        }
        Set<Set<RigidBody>> apart = Collections.newSetFromMap(new IdentityHashMap<>());
        apart.addAll(piles.values());
        for (Set<RigidBody> pile : apart) {
            // On fewer than three corners it is still about to fall over, unless it leans against something
            if (!pile.stream().allMatch(b -> b.asleep || b.quiet >= (b.ball || b.points >= 3 && !b.floats ? QUIET : LEANING))) continue;
            List<RigidBody> all = List.copyOf(pile);
            for (RigidBody b : all) {
                b.pile = all;
                if (b.asleep) continue;
                b.asleep = true;
                b.touches.clear();
                b.velocity.zero();
                b.spin.zero();
            }
        }
    }
}
