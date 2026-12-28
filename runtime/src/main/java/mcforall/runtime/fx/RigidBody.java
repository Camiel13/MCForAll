package mcforall.runtime.fx;

import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;
import org.joml.Matrix3d;
import org.joml.Quaterniond;
import org.joml.Vector3d;

import java.util.ArrayList;
import java.util.List;

/**
 * Something hard that falls, bounces, tumbles, rolls, hangs and comes to rest: one ball, one box, or some boxes that belong together. Distances in blocks,
 * times in seconds, turns in radians. It knows nothing of entities; {@link Solver} moves it.
 */
public final class RigidBody {
    static final double MAX_SPEED = 60, MAX_SPIN = 40;

    /** One of its boxes, straight in the axes of the body: the middle as seen from its center of mass, and half its size to every side. */
    public record Shape(double x, double y, double z, double hx, double hy, double hz) {}

    /** Where it hangs. {@code own}: the hook as seen from the center of mass. {@code at}: the place in the world. {@code axis}: the only line around which it turns, or null.
     *  {@code spring}: how many times per second it would swing back to how it was, 0 does not. {@code damping}: 0 swings on and on, 1 comes straight to rest. */
    public record Hook(Vector3d own, Vector3d at, Vector3d axis, double spring, double damping, Quaterniond rest) {}

    /** Half its size to every side, over all its boxes; of a ball, the radius. */
    public final double hx, hy, hz;
    public final boolean ball;
    public final List<Shape> shapes;
    /** The point from which its boxes were given, as seen from the center of mass. */
    public final Vector3d origin;
    /** Where its center of mass is. */
    public final Vector3d at = new Vector3d();
    public final Vector3d velocity = new Vector3d(), spin = new Vector3d();
    public final Quaterniond turn = new Quaterniond();
    /** Share of the speed that a bounce leaves; how hard it slides; blocks per second per second; as water is 1; air that slows it, per second. */
    public double bounce = 0.2, friction = 0.6, gravity = 22, density = 2.5, drag = 0.08;
    public Hook hook;

    final double radius, volume, thin;
    private final Matrix3d inertia;                      // the inverse, for a mass of 1, in its own axes
    // What the solver keeps
    final Matrix3d axes = new Matrix3d(), heavy = new Matrix3d();
    final Vector3d out = new Vector3d(), turnOut = new Vector3d(), hitAt = new Vector3d();
    List<Touch> touches = new ArrayList<>();
    List<RigidBody> pile = List.of();
    int quiet, points;
    boolean asleep, touching, floats, stands, pressed;       // pressed: something lies on it or against it
    int place;                                               // its number among those that the solver works out together
    double hit, light;

    private RigidBody(List<Shape> given, boolean ball) {
        this.ball = ball;
        double[] low = {1e9, 1e9, 1e9}, high = {-1e9, -1e9, -1e9};
        Vector3d center = new Vector3d();
        double all = 0;
        for (Shape s : given) {
            double v = 8 * s.hx * s.hy * s.hz;
            all += v;
            center.add(v * s.x, v * s.y, v * s.z);
            low = new double[]{Math.min(low[0], s.x - s.hx), Math.min(low[1], s.y - s.hy), Math.min(low[2], s.z - s.hz)};
            high = new double[]{Math.max(high[0], s.x + s.hx), Math.max(high[1], s.y + s.hy), Math.max(high[2], s.z + s.hz)};
        }
        center.div(all);
        hx = (high[0] - low[0]) / 2;
        hy = (high[1] - low[1]) / 2;
        hz = (high[2] - low[2]) / 2;
        origin = new Vector3d(center).negate();
        volume = ball ? 4.19 * hx * hx * hx : all;
        List<Shape> own = new ArrayList<>();
        Matrix3d m = new Matrix3d().zero();
        double far = 0, least = 1e9;
        for (Shape s : given) {
            Shape t = new Shape(s.x - center.x, s.y - center.y, s.z - center.z, s.hx, s.hy, s.hz);
            own.add(t);
            double part = 8 * s.hx * s.hy * s.hz / all, x = t.x * t.x + s.hx * s.hx / 3, y = t.y * t.y + s.hy * s.hy / 3, z = t.z * t.z + s.hz * s.hz / 3;
            m.m00 += part * (y + z);
            m.m11 += part * (x + z);
            m.m22 += part * (x + y);
            m.m01 -= part * t.x * t.y;
            m.m02 -= part * t.x * t.z;
            m.m12 -= part * t.y * t.z;
            far = Math.max(far, new Vector3d(Math.abs(t.x) + s.hx, Math.abs(t.y) + s.hy, Math.abs(t.z) + s.hz).length());
            least = Math.min(least, Math.min(s.hx, Math.min(s.hy, s.hz)));
        }
        shapes = List.copyOf(own);
        radius = ball ? hx : far;
        thin = least;
        if (ball) m.identity().scale(0.4 * hx * hx);
        double some = (m.m00 + m.m11 + m.m22) / 3 * 0.12;                 // a needle would spin wildly around its length
        m.m00 += some;
        m.m11 += some;
        m.m22 += some;
        m.m10 = m.m01;
        m.m20 = m.m02;
        m.m21 = m.m12;
        inertia = m.invert();
    }

    public static RigidBody box(double width, double height, double depth) {
        return new RigidBody(List.of(new Shape(0, 0, 0, half(width), half(height), half(depth))), false);
    }

    public static RigidBody ball(double width) {
        return new RigidBody(List.of(new Shape(0, 0, 0, half(width), half(width), half(width))), true);
    }

    /** Boxes that belong together, all seen from one point. */
    public static RigidBody of(List<Shape> shapes) {
        return new RigidBody(shapes, false);
    }

    private static double half(double size) {
        return Math.max(0.01, size / 2);
    }

    /** How far it reaches from its center of mass, however it is turned. */
    public double radius() {
        return radius;
    }

    /** It lies still, and takes no time until something wakes it. */
    public boolean asleep() {
        return asleep;
    }

    /** It touched something in the last tick. */
    public boolean touching() {
        return touching;
    }

    /** Blocks per second with which it hit something in the last tick, 0 for nothing; and where. */
    public double hit() {
        return hit;
    }

    public Vec3 hitAt() {
        return new Vec3(hitAt.x, hitAt.y, hitAt.z);
    }

    /** As heavy as this much water, in blocks. */
    public double mass() {
        return Math.max(0.05, density) * volume;
    }

    /** Where a point of it is in the world. {@code own}: as seen from its center of mass. */
    public Vector3d place(Vector3d own) {
        return turn.transform(own, new Vector3d()).add(at);
    }

    /** Put its origin somewhere. */
    public void put(double x, double y, double z) {
        at.set(x, y, z).sub(turn.transform(origin, new Vector3d()));
    }

    /** Whether it is in this box, or almost. */
    public boolean in(AABB box, double margin) {
        look();
        List<Touch> found = new ArrayList<>();
        Touch.blocks(found, this, List.of(box), margin);
        return !found.isEmpty();
    }

    /** It moves again, and so does everything that lay against it. */
    public void wake() {
        List<RigidBody> all = pile;
        pile = List.of();
        asleep = false;
        quiet = 0;
        for (RigidBody b : all) if (b != this && b.asleep) b.wake();
    }

    /** A blow: a change of speed for something as heavy as stone. {@code from}: where it is hit, as seen from its center of mass, or null. */
    public void push(Vector3d change, Vector3d from) {
        Vector3d v = new Vector3d(change).div(Math.max(0.2, density / 2.5));
        velocity.add(v);
        if (from != null) {
            look();
            spin.add(heavy.transform(new Vector3d(from).cross(v)).mul(0.6 / light));
        }
        wake();
    }

    /** A blow of which it would go this fast if it were hit in the middle. {@code from}: where it is hit, as seen from its center of mass. */
    public void strike(Vector3d change, Vector3d from) {
        look();
        velocity.add(change);
        spin.add(heavy.transform(new Vector3d(from).cross(change).div(light)));
        wake();
    }

    /** Where a line first meets it, as seen from its center of mass, or the place on that line that is nearest to it. */
    public Vector3d meets(Vector3d from, Vector3d way, double reach) {
        Vector3d o = turn.transformInverse(new Vector3d(from).sub(at)), d = turn.transformInverse(new Vector3d(way));
        double best = reach;
        for (Shape s : shapes) {
            if (ball) {
                double b = o.dot(d), c = o.lengthSquared() - hx * hx, q = b * b - c;
                if (q > 0) best = Math.min(best, Math.max(0, -b - Math.sqrt(q)));
                continue;
            }
            double in = 0, out = best;
            for (int k = 0; k < 3; k++) {
                double middle = k == 0 ? s.x : k == 1 ? s.y : s.z, half = k == 0 ? s.hx : k == 1 ? s.hy : s.hz, step = d.get(k), a = (middle - half - o.get(k)) / step, z = (middle + half - o.get(k)) / step;
                if (Math.abs(step) < 1e-9) {
                    if (Math.abs(o.get(k) - middle) > half) out = -1;
                    continue;
                }
                in = Math.max(in, Math.min(a, z));
                out = Math.min(out, Math.max(a, z));
            }
            if (in < out) best = Math.min(best, in);
        }
        if (best >= reach) best = Math.max(0, -o.dot(d));
        Vector3d r = d.mul(best).add(o);
        if (r.length() > radius) r.normalize(radius);
        return turn.transform(r);
    }

    /** Work out what depends on how it lies: {@code heavy} is how easily it turns around each axis of the world, {@code light} how easily it moves. */
    void look() {
        turn.get(axes);
        light = 1 / mass();
        axes.mul(inertia, heavy).mul(new Matrix3d(axes).transpose()).scale(light);
        if (hook == null || hook.axis() == null) return;
        Vector3d a = hook.axis();                          // around one line only: nothing turns it any other way
        double ease = 1 / new Matrix3d(heavy).invert().transform(new Vector3d(a)).dot(a);
        heavy.set(a.x * a.x, a.x * a.y, a.x * a.z, a.y * a.x, a.y * a.y, a.y * a.z, a.z * a.x, a.z * a.y, a.z * a.z).scale(ease);
    }

    void guard() {
        if (!at.isFinite() || !velocity.isFinite()) velocity.zero();
        if (!spin.isFinite()) spin.zero();
        if (!turn.isFinite()) turn.identity();
        if (velocity.lengthSquared() > MAX_SPEED * MAX_SPEED) velocity.normalize(MAX_SPEED);
        if (spin.lengthSquared() > MAX_SPIN * MAX_SPIN) spin.normalize(MAX_SPIN);
    }

    /** What a bounce leaves at this speed: a hard blow loses more of it than a soft one, and a soft one does not bounce. */
    static double left(double bounce, double speed) {
        if (speed < 1) return 0;
        return bounce * Math.min(1, Math.pow(6 / speed, 0.25)) * Math.min(1, speed - 1);
    }

    void felt(double speed, double x, double y, double z) {
        if (speed <= hit) return;
        hit = speed;
        hitAt.set(x, y, z);
    }

    /** One tick for this one alone. */
    public void tick(double seconds, Solver.World world) {
        Solver.tick(List.of(this), seconds, world);
    }
}
