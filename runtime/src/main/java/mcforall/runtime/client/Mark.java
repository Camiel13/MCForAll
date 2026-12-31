package mcforall.runtime.client;

import mcforall.runtime.fx.Frame;
import mcforall.runtime.fx.Surface;
import net.minecraft.world.level.BlockGetter;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;

/** A picture that lies on the ground, such as a burnt spot or a sign: cut into the tops and the sides of the blocks under it, see {@link Surface}. */
final class Mark {
    private static final int PART = 6;                    // x, y, z, u, v and how much of the picture is left there
    private static final double NEARER = 0.9975;         // as much smaller, seen from the eye: before the block so that they do not flicker, and still exactly over its edges
    private static final double ROUND = Math.sqrt(2);
    private static final int AGAIN = 10, FEW = 6;         // ticks, and the blocks around it up to where it looks again that often

    private final boolean any;                           // on whatever is nearest, not only the ground
    private final boolean runs;                          // a stain: it goes on over an edge, and does not show what is at the edge all the way down
    private Surface ground;
    private Vec3 looked;
    private int age;

    Mark(boolean any, boolean runs) {
        this.any = any;
        this.runs = runs;
    }

    interface Out {
        /** {@code corners}: x, y, z, u, v and how much is left, of four corners one after the other. */
        void quad(float[] corners);
    }

    /** Once per tick: what is under it now? Blocks come and go, and it may move. */
    void look(BlockGetter level, Vec3 at, double half, boolean water) {
        int wait = half <= FEW ? AGAIN : AGAIN * 5;
        if (looked != null && age++ % wait != 0 && looked.distanceToSqr(at) < 1e-6) return;
        looked = at;
        ground = any ? Surface.near(level, at, half * ROUND, water) : Surface.under(level, at, half * ROUND, water);
    }

    /** Draws it around {@code at} as seen from the eye. {@code half}: half as wide as it is now. {@code roll}: how far it is turned, against the clock as seen from above. */
    void draw(Vec3 from, Vec3 at, double half, double roll, Out to) {
        if (ground == null || half < 1e-3) return;
        Frame frame = ground.frame();
        Vec3 eye = frame.in(from), middle = frame.in(at);
        double x = middle.x, z = middle.z;
        Out out = frame.floor() ? to : corners -> {
            for (int i = 0; i < corners.length; i += PART) {
                Vec3 v = frame.out(corners[i], corners[i + 1], corners[i + 2]);
                corners[i] = (float) v.x;
                corners[i + 1] = (float) v.y;
                corners[i + 2] = (float) v.z;
            }
            to.quad(corners);
        };
        double cos = Math.cos(roll), sin = Math.sin(roll);
        if (ground.level()) {
            float[] all = new float[4 * PART];
            for (int i = 0; i < 4; i++) {
                double a = i < 2 ? half : -half, b = i == 1 || i == 2 ? half : -half;
                put(all, i, x + a * cos - b * sin - eye.x, ground.floor() - eye.y, z - a * sin - b * cos - eye.z, i < 2 ? 1 : 0, b > 0 ? 0 : 1, 1);
            }
            out.quad(all);
            return;
        }
        for (Surface.Face f : ground.faces()) {
            AABB b = f.box();
            float[] shape = new float[4 * PART];
            for (int i = 0; i < 4; i++) {
                boolean first = i == 0 || i == 3, low = i < 2;
                double px = f.axis() == 0 || first ? b.minX : b.maxX, py = f.axis() == 1 || low ? b.minY : b.maxY,
                        pz = f.axis() == 0 ? first ? b.minZ : b.maxZ : f.axis() == 2 || low ? b.minZ : b.maxZ;
                double dx = (runs && f.axis() == 0 ? f.runs(py, x) : px) - x, dy = z - (runs && f.axis() == 2 ? f.runs(py, z) : pz), right = (dx * cos + dy * sin) / half, up = (dy * cos - dx * sin) / half;
                put(shape, i, px - eye.x, py - eye.y, pz - eye.z,
                        (right + 1) / 2, (1 - up) / 2, ground.share(py, half));
            }
            for (int edge = 0; edge < 4 && shape != null; edge++) shape = cut(shape, edge);
            if (shape == null) continue;
            int n = shape.length / PART;
            for (int i = 1; i + 1 < n; i += 2) {
                float[] quad = new float[4 * PART];
                int[] corners = {0, i, i + 1, Math.min(i + 2, n - 1)};
                for (int k = 0; k < 4; k++) System.arraycopy(shape, corners[k] * PART, quad, k * PART, PART);
                out.quad(quad);
            }
        }
    }

    private static void put(float[] to, int corner, double x, double y, double z, double u, double v, double share) {
        int i = corner * PART;
        to[i] = (float) (x * NEARER);
        to[i + 1] = (float) (y * NEARER);
        to[i + 2] = (float) (z * NEARER);
        to[i + 3] = (float) u;
        to[i + 4] = (float) v;
        to[i + 5] = (float) share;
    }

    /** What is left of a shape on the inside of one edge of the picture, or null when that is nothing. */
    static float[] cut(float[] shape, int edge) {
        int n = shape.length / PART, k = 3 + edge / 2, many = 0;
        float[] out = new float[(n + 1) * PART];
        for (int i = 0; i < n; i++) {
            int a = i * PART, b = (i + 1) % n * PART;
            float in = edge % 2 == 0 ? shape[a + k] : 1 - shape[a + k], next = edge % 2 == 0 ? shape[b + k] : 1 - shape[b + k];
            if (in >= 0) System.arraycopy(shape, a, out, many++ * PART, PART);
            if (in > 0 && next < 0 || in < 0 && next > 0) {
                float part = in / (in - next);
                for (int j = 0; j < PART; j++) out[many * PART + j] = shape[a + j] + (shape[b + j] - shape[a + j]) * part;
                many++;
            }
        }
        return many < 3 ? null : java.util.Arrays.copyOf(out, many * PART);
    }
}
