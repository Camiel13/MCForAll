package mcforall.runtime.fx;

import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;
import org.joml.Quaterniond;
import org.joml.Vector3d;

import java.util.ArrayList;
import java.util.List;
import java.util.function.Function;

/**
 * One box or ball that falls, bounces, tumbles, rolls and comes to rest on blocks. Distances in blocks, times in seconds,
 * turns in radians. It knows nothing of entities: whoever has one gives it the solid boxes around it and puts it in the world.
 */
public final class RigidBody {
    private static final double MAX_SPEED = 60, MAX_SPIN = 40, STEP = 0.2, SOFT = 1.0, SLOP = 0.004;
    private static final int ROUNDS = 6, QUIET = 6, LEANING = 50;
    /** Water weighs this much in the numbers of {@link #density}. */
    private static final double WATER = 1.0;

    /** Half its size to every side; of a ball, the radius. */
    public final double hx, hy, hz;
    public final boolean ball;
    public final Vector3d at = new Vector3d(), velocity = new Vector3d(), spin = new Vector3d();
    public final Quaterniond turn = new Quaterniond();
    /** Share of the speed that a bounce leaves; how hard it slides; blocks per second per second; as water is 1; air that slows it, per second. */
    public double bounce = 0.2, friction = 0.6, gravity = 22, density = 2.5, drag = 0.08;

    private final double radius, inverseInertia;
    private int quiet, corners;
    private boolean asleep, touching;
    private double hit;
    private final Vector3d hitAt = new Vector3d();

    private RigidBody(double hx, double hy, double hz, boolean ball) {
        this.hx = hx;
        this.hy = hy;
        this.hz = hz;
        this.ball = ball;
        radius = ball ? hx : Math.sqrt(hx * hx + hy * hy + hz * hz);
        inverseInertia = 1 / (ball ? 0.4 * hx * hx : 2.0 / 9 * radius * radius);
    }

    public static RigidBody box(double width, double height, double depth) {
        return new RigidBody(Math.max(0.01, width / 2), Math.max(0.01, height / 2), Math.max(0.01, depth / 2), false);
    }

    public static RigidBody ball(double width) {
        double r = Math.max(0.01, width / 2);
        return new RigidBody(r, r, r, true);
    }

    /** How far it reaches from its middle, however it is turned. */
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

    public void wake() {
        asleep = false;
        quiet = 0;
    }

    /** A blow: a change of speed for something as heavy as stone. {@code from}: where it is hit, as seen from its middle, or null. */
    public void push(Vector3d change, Vector3d from) {
        double heavy = Math.max(0.2, density / 2.5);
        Vector3d v = new Vector3d(change).div(heavy);
        velocity.add(v);
        if (from != null) spin.add(new Vector3d(from).cross(v).mul(inverseInertia * 0.6));
        wake();
    }

    /** One tick of the game. {@code solid}: the boxes of all blocks that touch an area. */
    public void tick(double seconds, boolean inWater, Function<AABB, List<AABB>> solid) {
        hit = 0;
        if (asleep) return;
        guard();
        double g = inWater ? gravity * (1 - WATER / Math.max(0.05, density)) : gravity, air = drag + (inWater ? 2.5 : 0);
        double way = velocity.length() * seconds + g * seconds * seconds;
        int steps = Math.clamp((int) Math.ceil(Math.max(way, ball ? 0 : spin.length() * radius * seconds * 0.7) / Math.clamp(Math.min(hx, Math.min(hy, hz)) * 1.5, STEP / 3, STEP)), 2, 20);
        double reach = radius + way + 0.05, dt = seconds / steps, slow = Math.exp(-air * dt);
        List<AABB> boxes = solid.apply(new AABB(at.x - reach, at.y - reach, at.z - reach, at.x + reach, at.y + reach, at.z + reach));
        touching = false;
        for (int i = 0; i < steps; i++) {
            velocity.y -= g * dt;
            velocity.mul(slow);
            spin.mul(inWater ? slow : Math.exp(-0.05 * dt));
            at.fma(dt, velocity);
            rotate(dt);
            if (boxes.isEmpty()) continue;
            if (ball) roll(boxes, dt, g);
            else tumble(boxes, dt);
        }
        if (touching && !ball) free(boxes);
        boolean calm = touching && velocity.lengthSquared() < 0.05 && spin.lengthSquared() * radius * radius < 0.08;
        quiet = calm ? quiet + 1 : 0;
        // On fewer than three corners it is still about to fall over, unless it leans against something
        if (quiet >= (ball || corners >= 3 ? QUIET : LEANING) && !(inWater && density < WATER)) {
            asleep = true;
            velocity.zero();
            spin.zero();
        }
    }

    private void guard() {
        if (!velocity.isFinite()) velocity.zero();
        if (!spin.isFinite()) spin.zero();
        if (!turn.isFinite()) turn.identity();
        if (velocity.lengthSquared() > MAX_SPEED * MAX_SPEED) velocity.normalize(MAX_SPEED);
        if (spin.lengthSquared() > MAX_SPIN * MAX_SPIN) spin.normalize(MAX_SPIN);
    }

    private void rotate(double dt) {
        double fast = spin.length();
        if (fast < 1e-6) return;
        turn.premul(new Quaterniond().rotationAxis(fast * dt, spin.x / fast, spin.y / fast, spin.z / fast)).normalize();
    }

    /** What a bounce leaves at this speed: a hard blow loses more of it than a soft one, and a soft one does not bounce. */
    private double left(double speed) {
        if (speed < SOFT) return 0;
        return bounce * Math.min(1, Math.pow(6 / speed, 0.25)) * Math.min(1, (speed - SOFT) / SOFT);
    }

    private void felt(double speed, double x, double y, double z) {
        if (speed <= hit) return;
        hit = speed;
        hitAt.set(x, y, z);
    }

    // ---- balls ----

    private void roll(List<AABB> boxes, double dt, double g) {
        // The deepest first: once it is out of that one, the edges of the blocks next to it no longer count
        for (int round = 0; round < 3; round++) {
            double deepest = 0;
            Vector3d normal = null;
            for (AABB b : boxes) {
                double cx = Math.clamp(at.x, b.minX, b.maxX), cy = Math.clamp(at.y, b.minY, b.maxY), cz = Math.clamp(at.z, b.minZ, b.maxZ);
                Vector3d n = new Vector3d(at.x - cx, at.y - cy, at.z - cz);
                double far = n.length(), depth;
                if (far > 1e-9) {
                    depth = hx - far;
                    n.div(far);
                } else {
                    Contact c = out(at, b, boxes);
                    if (c == null) continue;
                    n = c.normal;
                    depth = c.depth + hx;
                }
                if (depth > deepest) {
                    deepest = depth;
                    normal = n;
                }
            }
            if (normal == null) return;
            touching = true;
            at.fma(deepest, normal);
            Vector3d r = new Vector3d(normal).mul(-hx);
            double into = -velocity.dot(normal);
            if (into <= 0) continue;
            felt(into, at.x + r.x, at.y + r.y, at.z + r.z);
            double push = (1 + left(into)) * into;
            velocity.fma(push, normal);
            Vector3d slide = new Vector3d(spin).cross(r).add(velocity);
            slide.fma(-slide.dot(normal), normal);
            double sliding = slide.length();
            if (sliding > 1e-9) {
                double grip = Math.min(friction * push, sliding / (1 + hx * hx * inverseInertia));
                slide.mul(-grip / sliding);
                velocity.add(slide);
                spin.add(new Vector3d(r).cross(slide).mul(inverseInertia));
            }
            if (normal.y > 0.5) {                     // no ball is perfectly round: rolling costs some speed too
                double brake = (0.04 + 0.16 * friction) * Math.max(0, g) * dt, v = velocity.length(), w = spin.length() * hx;
                if (v > 1e-9) velocity.mul(Math.max(0, 1 - brake / v));
                if (w > 1e-9) spin.mul(Math.max(0, 1 - brake / w));
            }
        }
    }

    // ---- boxes ----

    private static final class Contact {
        final Vector3d normal;
        final double depth;
        Vector3d r;
        double wanted, pushed;

        Contact(Vector3d normal, double depth) {
            this.normal = normal;
            this.depth = depth;
        }
    }

    private static final double[][] POINTS = points();

    /** The corners, and the middle of every face for blocks smaller than it is. */
    private static double[][] points() {
        List<double[]> out = new ArrayList<>();
        for (int x = -1; x <= 1; x += 2) for (int y = -1; y <= 1; y += 2) for (int z = -1; z <= 1; z += 2) out.add(new double[]{x, y, z});
        for (int k = 0; k < 3; k++) for (int s = -1; s <= 1; s += 2) {
            double[] p = new double[3];
            p[k] = s;
            out.add(p);
        }
        return out.toArray(double[][]::new);
    }

    private void tumble(List<AABB> boxes, double dt) {
        List<Contact> contacts = new ArrayList<>();
        Vector3d p = new Vector3d();
        for (double[] s : POINTS) {
            Vector3d r = turn.transform(new Vector3d(s[0] * hx, s[1] * hy, s[2] * hz));
            p.set(at).add(r);
            for (AABB b : boxes) {
                if (p.x <= b.minX || p.x >= b.maxX || p.y <= b.minY || p.y >= b.maxY || p.z <= b.minZ || p.z >= b.maxZ) continue;
                Contact c = out(p, b, boxes);
                if (c == null) continue;
                c.r = r;
                contacts.add(c);
                break;
            }
        }
        corners = contacts.size();
        if (contacts.isEmpty()) return;
        touching = true;
        for (Contact c : contacts) {
            double into = -speedAt(c.r).dot(c.normal);
            c.wanted = into > 0 ? left(into) * into : 0;
            felt(into, at.x + c.r.x, at.y + c.r.y, at.z + c.r.z);
        }
        for (int round = 0; round < ROUNDS; round++) {
            for (Contact c : contacts) {
                double push = (c.wanted - speedAt(c.r).dot(c.normal)) / weight(c.r, c.normal), before = c.pushed;
                c.pushed = Math.max(0, before + push);
                apply(c.r, new Vector3d(c.normal).mul(c.pushed - before));
                Vector3d slide = speedAt(c.r);
                slide.fma(-slide.dot(c.normal), c.normal);
                double sliding = slide.length();
                if (sliding < 1e-9 || c.pushed <= 0) continue;
                slide.div(sliding);
                double grip = Math.min(friction * c.pushed / ROUNDS * 2, sliding / weight(c.r, slide));
                apply(c.r, slide.mul(-grip));
            }
        }
        // Out of the block again, once for every side that it is in
        double px = 0, py = 0, pz = 0;
        for (Contact c : contacts) {
            double d = Math.max(0, c.depth - SLOP);
            if (Math.abs(c.normal.x * d) > Math.abs(px)) px = c.normal.x * d;
            if (Math.abs(c.normal.y * d) > Math.abs(py)) py = c.normal.y * d;
            if (Math.abs(c.normal.z * d) > Math.abs(pz)) pz = c.normal.z * d;
        }
        at.add(px * 0.7, py * 0.7, pz * 0.7);
        spin.mul(Math.exp(-(0.4 + 2.2 * friction) * dt));
    }

    /** What everybody sees is the end of a tick, and then nothing may still be in the ground. */
    private void free(List<AABB> boxes) {
        Vector3d p = new Vector3d(), r = new Vector3d();
        for (int round = 0; round < 3; round++) {
            Contact deepest = null;
            for (double[] s : POINTS) {
                p.set(at).add(turn.transform(r.set(s[0] * hx, s[1] * hy, s[2] * hz)));
                for (AABB b : boxes) {
                    if (p.x <= b.minX || p.x >= b.maxX || p.y <= b.minY || p.y >= b.maxY || p.z <= b.minZ || p.z >= b.maxZ) continue;
                    Contact c = out(p, b, boxes);
                    if (c != null && c.depth > SLOP * 2 && (deepest == null || c.depth > deepest.depth)) deepest = c;
                }
            }
            if (deepest == null) return;
            at.fma(deepest.depth - SLOP, deepest.normal);
        }
    }

    private Vector3d speedAt(Vector3d r) {
        return new Vector3d(spin).cross(r).add(velocity);
    }

    private double weight(Vector3d r, Vector3d way) {
        return 1 + new Vector3d(r).cross(way).lengthSquared() * inverseInertia;
    }

    private void apply(Vector3d r, Vector3d push) {
        velocity.add(push);
        spin.add(new Vector3d(r).cross(push).mul(inverseInertia));
    }

    /** The shortest way out of a box that does not lead into the box next to it. */
    private static Contact out(Vector3d p, AABB b, List<AABB> boxes) {
        double[] depth = {p.x - b.minX, b.maxX - p.x, p.y - b.minY, b.maxY - p.y, p.z - b.minZ, b.maxZ - p.z};
        int best = -1;
        for (int k = 0; k < 6; k++) {
            if (best >= 0 && depth[k] >= depth[best]) continue;
            double go = (depth[k] + 1e-3) * (k % 2 == 0 ? -1 : 1);
            double x = p.x + (k < 2 ? go : 0), y = p.y + (k == 2 || k == 3 ? go : 0), z = p.z + (k > 3 ? go : 0);
            boolean free = true;
            for (AABB o : boxes) {
                if (o != b && x > o.minX && x < o.maxX && y > o.minY && y < o.maxY && z > o.minZ && z < o.maxZ) {
                    free = false;
                    break;
                }
            }
            if (free) best = k;
        }
        if (best < 0) return null;
        double s = best % 2 == 0 ? -1 : 1;
        return new Contact(new Vector3d(best < 2 ? s : 0, best == 2 || best == 3 ? s : 0, best > 3 ? s : 0), depth[best]);
    }

    /** Two of them, each as round as it is wide: they push each other away. Returns whether they touched. */
    public static boolean collide(RigidBody a, RigidBody b) {
        double ra = Math.min(a.hx, Math.min(a.hy, a.hz)) * (a.ball ? 1 : 1.15), rb = Math.min(b.hx, Math.min(b.hy, b.hz)) * (b.ball ? 1 : 1.15);
        Vector3d n = new Vector3d(b.at).sub(a.at);
        double far = n.length();
        if (far >= ra + rb) return false;
        if (far < 1e-6) n.set(0, 1, 0);
        else n.div(far);
        double ma = a.mass(), mb = b.mass(), share = mb / (ma + mb), deep = ra + rb - far;
        double into = new Vector3d(a.velocity).sub(b.velocity).dot(n);
        if (into < 0.05 && deep < 0.01) return true;   // they lie against each other
        a.at.fma(-deep * share * 0.6, n);
        b.at.fma(deep * (1 - share) * 0.6, n);
        if (into > 0) {
            double push = (1 + Math.min(a.left(into), b.left(into))) * into;
            a.velocity.fma(-push * share, n);
            b.velocity.fma(push * (1 - share), n);
        }
        if (into > 0.3 || deep > 0.03) {
            a.wake();
            b.wake();
        }
        return true;
    }

    private double mass() {
        return Math.max(0.05, density) * hx * hy * hz * (ball ? 4.19 : 8);
    }
}
