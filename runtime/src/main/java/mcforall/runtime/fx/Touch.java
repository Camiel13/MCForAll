package mcforall.runtime.fx;

import net.minecraft.world.phys.AABB;
import org.joml.Matrix3d;
import org.joml.Vector3d;

import java.util.List;

/** One point where a body touches a block or another body, or is about to; and how to find those points. */
final class Touch {
    private static final double IN = 0.02;               // how far beside a face to look for the next block
    private static final double FLAT = 0.002, EDGE = 0.01; // faces before edges, and those of a block before those of a body
    private static final double[] STRAIGHT = {1, 0, 0, 0, 1, 0, 0, 0, 1};

    /** {@code b}: the other body, or null for a block. */
    final RigidBody a, b;
    /** From the other to {@code a}. */
    final double nx, ny, nz;
    /** Less than 0: they are in each other. */
    final double apart;
    final Vector3d ra, rb = new Vector3d(), own = new Vector3d(), t = new Vector3d(), u = new Vector3d();
    double dt, wanted, grip, pushed, slidT, slidU, out, massN, massT, massU;

    private Touch(RigidBody a, RigidBody b, double nx, double ny, double nz, double x, double y, double z, double apart) {
        this.a = a;
        this.b = b;
        this.nx = nx;
        this.ny = ny;
        this.nz = nz;
        this.apart = apart;
        ra = new Vector3d(x, y, z).sub(a.at);
        a.turn.transformInverse(ra, own);
        if (b != null) rb.set(x, y, z).sub(b.at);
    }

    /** All points where {@code a} is nearer to these blocks than {@code margin}. */
    static void blocks(List<Touch> out, RigidBody a, List<AABB> around, double margin) {
        double[] middle = new double[3], half = new double[3], at = new double[3], size = new double[3], axes = axes(a);
        for (RigidBody.Shape s : a.shapes) {
            place(a, s, at, size);
            double rx = reach(axes, size, 0) + margin, ry = reach(axes, size, 1) + margin, rz = reach(axes, size, 2) + margin;
            for (AABB box : around) {
                if (at[0] + rx < box.minX || at[0] - rx > box.maxX || at[1] + ry < box.minY || at[1] - ry > box.maxY || at[2] + rz < box.minZ || at[2] - rz > box.maxZ) continue;
                if (a.ball) {
                    ball(out, a, box, around, margin);
                    continue;
                }
                middle[0] = (box.minX + box.maxX) / 2;
                middle[1] = (box.minY + box.maxY) / 2;
                middle[2] = (box.minZ + box.maxZ) / 2;
                half[0] = (box.maxX - box.minX) / 2;
                half[1] = (box.maxY - box.minY) / 2;
                half[2] = (box.maxZ - box.minZ) / 2;
                boxes(out, a, at, size, axes, null, middle, half, STRAIGHT, margin, box, around);
            }
        }
    }

    /** All points where two bodies are nearer to each other than {@code margin}. */
    static void bodies(List<Touch> out, RigidBody a, RigidBody b, double margin) {
        if (a.ball && b.ball) {
            Vector3d n = new Vector3d(a.at).sub(b.at);
            double far = n.length();
            if (far - a.hx - b.hx > margin) return;
            if (far < 1e-6) n.set(0, 1, 0);
            else n.div(far);
            out.add(new Touch(a, b, n.x, n.y, n.z, b.at.x + n.x * b.hx, b.at.y + n.y * b.hx, b.at.z + n.z * b.hx, far - a.hx - b.hx));
            return;
        }
        if (a.ball || b.ball) {
            RigidBody ball = a.ball ? a : b, box = a.ball ? b : a;
            for (RigidBody.Shape s : box.shapes) ball(out, ball, box, s, margin, a == ball);
            return;
        }
        double[] ca = new double[3], ha = new double[3], cb = new double[3], hb = new double[3], xa = axes(a), xb = axes(b);
        for (RigidBody.Shape s : a.shapes) {
            place(a, s, ca, ha);
            for (RigidBody.Shape t : b.shapes) {
                place(b, t, cb, hb);
                boxes(out, a, ca, ha, xa, b, cb, hb, xb, margin, null, List.of());
            }
        }
    }

    /** The rows are the axes of the world, the columns those of the body. */
    private static double[] axes(RigidBody b) {
        Matrix3d m = b.axes;
        return new double[]{m.m00, m.m10, m.m20, m.m01, m.m11, m.m21, m.m02, m.m12, m.m22};
    }

    private static void place(RigidBody b, RigidBody.Shape s, double[] at, double[] half) {
        Matrix3d m = b.axes;
        at[0] = b.at.x + m.m00 * s.x() + m.m10 * s.y() + m.m20 * s.z();
        at[1] = b.at.y + m.m01 * s.x() + m.m11 * s.y() + m.m21 * s.z();
        at[2] = b.at.z + m.m02 * s.x() + m.m12 * s.y() + m.m22 * s.z();
        half[0] = s.hx();
        half[1] = s.hy();
        half[2] = s.hz();
    }

    private static double reach(double[] m, double[] half, int k) {
        return Math.abs(m[3 * k]) * half[0] + Math.abs(m[3 * k + 1]) * half[1] + Math.abs(m[3 * k + 2]) * half[2];
    }

    // ---- balls ----

    private static void ball(List<Touch> out, RigidBody a, AABB b, List<AABB> around, double margin) {
        double x = a.at.x, y = a.at.y, z = a.at.z, r = a.hx;
        double cx = Math.clamp(x, b.minX, b.maxX), cy = Math.clamp(y, b.minY, b.maxY), cz = Math.clamp(z, b.minZ, b.maxZ);
        double nx = x - cx, ny = y - cy, nz = z - cz;
        if (nx * nx + ny * ny + nz * nz < 1e-12) {        // its middle is in the block: the shortest way out that leads into the open
            double[] deep = {x - b.minX, b.maxX - x, y - b.minY, b.maxY - y, z - b.minZ, b.maxZ - z};
            int best = -1;
            for (int k = 0; k < 6; k++) if ((best < 0 || deep[k] < deep[best]) && !covered(b, around, a, side(k, 0), side(k, 1), side(k, 2))) best = k;
            if (best < 0) best = 3;
            out.add(new Touch(a, null, side(best, 0), side(best, 1), side(best, 2), x, y, z, -deep[best] - r));
            return;
        }
        // An edge between two blocks that lie against each other is none
        if (nx != 0 && (ny != 0 || nz != 0) && covered(b, around, a, Math.signum(nx), 0, 0)) nx = 0;
        if (nz != 0 && (ny != 0 || nx != 0) && covered(b, around, a, 0, 0, Math.signum(nz))) nz = 0;
        if (ny != 0 && (nx != 0 || nz != 0) && covered(b, around, a, 0, Math.signum(ny), 0)) ny = 0;
        double far = Math.sqrt(nx * nx + ny * ny + nz * nz);
        if (far < 1e-9 || far - r > margin) return;
        out.add(new Touch(a, null, nx / far, ny / far, nz / far, x - nx, y - ny, z - nz, far - r));
    }

    private static double side(int k, int axis) {
        return k / 2 != axis ? 0 : k % 2 == 0 ? -1 : 1;
    }

    /** {@code first}: whether the ball is the one that the touch is about. */
    private static void ball(List<Touch> out, RigidBody a, RigidBody b, RigidBody.Shape s, double margin, boolean first) {
        Vector3d p = b.turn.transformInverse(new Vector3d(a.at).sub(b.at)).sub(s.x(), s.y(), s.z());
        Vector3d c = new Vector3d(Math.clamp(p.x, -s.hx(), s.hx()), Math.clamp(p.y, -s.hy(), s.hy()), Math.clamp(p.z, -s.hz(), s.hz()));
        Vector3d n = new Vector3d(p).sub(c);
        double far = n.length(), apart = far - a.hx;
        if (apart > margin) return;
        if (far < 1e-6) {
            double dx = s.hx() - Math.abs(p.x), dy = s.hy() - Math.abs(p.y), dz = s.hz() - Math.abs(p.z), least = Math.min(dx, Math.min(dy, dz));
            if (least == dx) n.set(p.x < 0 ? -1 : 1, 0, 0);
            else if (least == dy) n.set(0, p.y < 0 ? -1 : 1, 0);
            else n.set(0, 0, p.z < 0 ? -1 : 1);
            apart = -least - a.hx;
        } else n.div(far);
        b.turn.transform(n);
        b.turn.transform(c.add(s.x(), s.y(), s.z())).add(b.at);
        out.add(first ? new Touch(a, b, n.x, n.y, n.z, c.x, c.y, c.z, apart) : new Touch(b, a, -n.x, -n.y, -n.z, c.x, c.y, c.z, apart));
    }

    // ---- boxes ----

    /** Whether the way out of a block in this direction leads into the next one. Looked at from the point of the block that is nearest to the body. */
    private static boolean covered(AABB b, List<AABB> around, RigidBody a, double nx, double ny, double nz) {
        if (around.size() < 2) return false;
        double x = inside(a.at.x, b.minX, b.maxX), y = inside(a.at.y, b.minY, b.maxY), z = inside(a.at.z, b.minZ, b.maxZ), go = 1e9;
        if (Math.abs(nx) > 1e-3) go = Math.min(go, ((nx > 0 ? b.maxX : b.minX) - x) / nx);
        if (Math.abs(ny) > 1e-3) go = Math.min(go, ((ny > 0 ? b.maxY : b.minY) - y) / ny);
        if (Math.abs(nz) > 1e-3) go = Math.min(go, ((nz > 0 ? b.maxZ : b.minZ) - z) / nz);
        go += IN;
        x += nx * go;
        y += ny * go;
        z += nz * go;
        for (AABB o : around) if (o != b && x > o.minX && x < o.maxX && y > o.minY && y < o.maxY && z > o.minZ && z < o.maxZ) return true;
        return false;
    }

    private static double inside(double v, double low, double high) {
        double in = Math.min(IN, (high - low) / 2);
        return Math.clamp(v, low + in, high - in);
    }

    /** Two boxes: the axis along which they are furthest apart, and there the corners of the one face within the other. {@code block}: what the second one is, if it is one. */
    private static void boxes(List<Touch> out, RigidBody a, double[] ca, double[] ha, double[] ma, RigidBody b, double[] cb, double[] hb, double[] mb, double margin,
                              AABB block, List<AABB> around) {
        double dx = cb[0] - ca[0], dy = cb[1] - ca[1], dz = cb[2] - ca[2];
        double[] c = new double[9], abs = new double[9], ta = new double[3], tb = new double[3];
        for (int i = 0; i < 3; i++) {
            ta[i] = dx * ma[i] + dy * ma[3 + i] + dz * ma[6 + i];
            tb[i] = dx * mb[i] + dy * mb[3 + i] + dz * mb[6 + i];
            for (int j = 0; j < 3; j++) {
                c[3 * i + j] = ma[i] * mb[j] + ma[3 + i] * mb[3 + j] + ma[6 + i] * mb[6 + j];
                abs[3 * i + j] = Math.abs(c[3 * i + j]) + 1e-9;
            }
        }
        double best = -1e9, bx = 0, by = 1, bz = 0;
        int kind = -1, which = 0, other = 0;                // 0: a face of a, 1: a face of b, 2: two edges
        for (int j = 0; j < 3; j++) {
            double s = Math.abs(tb[j]) - hb[j] - abs[j] * ha[0] - abs[3 + j] * ha[1] - abs[6 + j] * ha[2];
            if (s > margin) return;
            double way = tb[j] < 0 ? 1 : -1;
            if (s <= best || block != null && covered(block, around, a, mb[j] * way, mb[3 + j] * way, mb[6 + j] * way)) continue;
            best = s;
            kind = 1;
            which = j;
            bx = mb[j] * way;
            by = mb[3 + j] * way;
            bz = mb[6 + j] * way;
        }
        for (int i = 0; i < 3; i++) {
            double s = Math.abs(ta[i]) - ha[i] - abs[3 * i] * hb[0] - abs[3 * i + 1] * hb[1] - abs[3 * i + 2] * hb[2];
            if (s > margin) return;
            double way = ta[i] < 0 ? 1 : -1;
            if (s <= best + (kind == 1 ? FLAT : 0) || block != null && covered(block, around, a, ma[i] * way, ma[3 + i] * way, ma[6 + i] * way)) continue;
            best = s;
            kind = 0;
            which = i;
            bx = ma[i] * way;
            by = ma[3 + i] * way;
            bz = ma[6 + i] * way;
        }
        for (int i = 0; i < 3; i++) for (int j = 0; j < 3; j++) {
            int i1 = (i + 1) % 3, i2 = (i + 2) % 3, j1 = (j + 1) % 3, j2 = (j + 2) % 3;
            double l = Math.sqrt(c[3 * i1 + j] * c[3 * i1 + j] + c[3 * i2 + j] * c[3 * i2 + j]);
            if (l < 0.05) continue;
            double t = ta[i2] * c[3 * i1 + j] - ta[i1] * c[3 * i2 + j];
            double s = (Math.abs(t) - ha[i1] * abs[3 * i2 + j] - ha[i2] * abs[3 * i1 + j] - hb[j1] * abs[3 * i + j2] - hb[j2] * abs[3 * i + j1]) / l;
            if (s > margin) return;
            if (s <= best + (kind == 2 ? 0 : EDGE)) continue;
            double way = (t < 0 ? 1 : -1) / l;
            double x = (ma[3 + i] * mb[6 + j] - ma[6 + i] * mb[3 + j]) * way, y = (ma[6 + i] * mb[j] - ma[i] * mb[6 + j]) * way, z = (ma[i] * mb[3 + j] - ma[3 + i] * mb[j]) * way;
            if (block != null && covered(block, around, a, x, y, z)) continue;
            best = s;
            kind = 2;
            which = i;
            other = j;
            bx = x;
            by = y;
            bz = z;
        }
        if (kind < 0) {                                    // in the middle of many blocks: up is where the open is
            out.add(new Touch(a, b, 0, 1, 0, a.at.x, a.at.y, a.at.z, -0.5));
        } else if (kind == 2) {
            edges(out, a, ca, ha, ma, b, cb, hb, mb, which, other, bx, by, bz, best);
        } else if (kind == 1) {
            faces(out, a, b, cb, hb, mb, which, bx, by, bz, ca, ha, ma, false, margin);
        } else {
            faces(out, a, b, ca, ha, ma, which, -bx, -by, -bz, cb, hb, mb, true, margin);
        }
    }

    /** The corners of the face of the second box that lies against this one, cut off where this face ends. {@code n}: the way out of the first box. */
    private static void faces(List<Touch> out, RigidBody a, RigidBody b, double[] c, double[] h, double[] m, int i, double nx, double ny, double nz,
                              double[] c2, double[] h2, double[] m2, boolean ofA, double margin) {
        int i1 = (i + 1) % 3, i2 = (i + 2) % 3, k = 0;
        double most = 0;
        for (int j = 0; j < 3; j++) {
            double d = nx * m2[j] + ny * m2[3 + j] + nz * m2[6 + j];
            if (Math.abs(d) > Math.abs(most)) {
                most = d;
                k = j;
            }
        }
        int k1 = (k + 1) % 3, k2 = (k + 2) % 3;
        double way = most > 0 ? -h2[k] : h2[k];
        double[] p = new double[48], q = new double[48];     // x and y on the face, z above it; at most 8 corners and a few to spare
        int n = 4;
        for (int v = 0; v < 4; v++) {
            double s1 = v == 0 || v == 3 ? -h2[k1] : h2[k1], s2 = v < 2 ? -h2[k2] : h2[k2];
            double x = c2[0] + m2[k] * way + m2[k1] * s1 + m2[k2] * s2 - c[0], y = c2[1] + m2[3 + k] * way + m2[3 + k1] * s1 + m2[3 + k2] * s2 - c[1],
                    z = c2[2] + m2[6 + k] * way + m2[6 + k1] * s1 + m2[6 + k2] * s2 - c[2];
            p[3 * v] = x * m[i1] + y * m[3 + i1] + z * m[6 + i1];
            p[3 * v + 1] = x * m[i2] + y * m[3 + i2] + z * m[6 + i2];
            p[3 * v + 2] = x * nx + y * ny + z * nz - h[i];
        }
        for (int cut = 0; cut < 4 && n > 0; cut++) {
            int axis = cut / 2, count = 0;
            double sign = cut % 2 == 0 ? 1 : -1, limit = axis == 0 ? h[i1] : h[i2];
            for (int v = 0; v < n; v++) {
                int w = (v + 1) % n;
                double dv = limit - sign * p[3 * v + axis], dw = limit - sign * p[3 * w + axis];
                if (dv >= 0) {
                    System.arraycopy(p, 3 * v, q, 3 * count, 3);
                    count++;
                }
                if (dv >= 0 != dw >= 0) {
                    double part = dv / (dv - dw);
                    for (int e = 0; e < 3; e++) q[3 * count + e] = p[3 * v + e] + (p[3 * w + e] - p[3 * v + e]) * part;
                    count++;
                }
            }
            double[] swap = p;
            p = q;
            q = swap;
            n = count;
        }
        double side = ofA ? -1 : 1;
        for (int v = 0; v < n; v++) {
            double apart = p[3 * v + 2];
            if (apart > margin) continue;
            double up = h[i] + apart / 2, x = p[3 * v], y = p[3 * v + 1];
            out.add(new Touch(a, b, nx * side, ny * side, nz * side, c[0] + m[i1] * x + m[i2] * y + nx * up, c[1] + m[3 + i1] * x + m[3 + i2] * y + ny * up,
                    c[2] + m[6 + i1] * x + m[6 + i2] * y + nz * up, apart));
        }
    }

    private static void edges(List<Touch> out, RigidBody a, double[] ca, double[] ha, double[] ma, RigidBody b, double[] cb, double[] hb, double[] mb, int i, int j,
                              double nx, double ny, double nz, double apart) {
        Vector3d pa = new Vector3d(ca[0], ca[1], ca[2]), pb = new Vector3d(cb[0], cb[1], cb[2]);
        for (int k = 0; k < 3; k++) {
            if (k != i) {
                double s = nx * ma[k] + ny * ma[3 + k] + nz * ma[6 + k] > 0 ? -ha[k] : ha[k];
                pa.add(ma[k] * s, ma[3 + k] * s, ma[6 + k] * s);
            }
            if (k != j) {
                double s = nx * mb[k] + ny * mb[3 + k] + nz * mb[6 + k] > 0 ? hb[k] : -hb[k];
                pb.add(mb[k] * s, mb[3 + k] * s, mb[6 + k] * s);
            }
        }
        Vector3d da = new Vector3d(ma[i], ma[3 + i], ma[6 + i]), db = new Vector3d(mb[j], mb[3 + j], mb[6 + j]), r = new Vector3d(pb).sub(pa);
        double d = da.dot(db), f = 1 - d * d, s = Math.clamp((r.dot(da) - d * r.dot(db)) / f, -ha[i], ha[i]), t = Math.clamp((d * r.dot(da) - r.dot(db)) / f, -hb[j], hb[j]);
        pa.fma(s, da);
        pb.fma(t, db);
        out.add(new Touch(a, b, nx, ny, nz, (pa.x + pb.x) / 2, (pa.y + pb.y) / 2, (pa.z + pb.z) / 2, apart));
    }
}
