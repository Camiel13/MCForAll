package mcforall.runtime.fx;

import net.minecraft.core.BlockPos;
import net.minecraft.world.level.BlockGetter;
import net.minecraft.world.level.block.SnowLayerBlock;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.material.FluidState;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.PriorityQueue;
import java.util.TreeSet;

/**
 * The ground that a picture lies on: the tops of the blocks around a place, and the sides between a higher and a lower one. The picture falls on it from straight above, so each point shows
 * the part of the picture that is over it, and a side shows that of its edge all the way down. What is higher or lower than the middle gets less of it, see {@link #share}.
 *
 * <p>From the middle outwards, every piece of ground is the one that is reached from the piece beside it: up when there is a block in the way, and else down until there is one. So a roof, or a
 * cave under the ground, stays clean.
 */
public final class Surface {
    private static final double CLIMBS = 1.5, EDGE = 1e-4, FAR = 24, DEEPEST = 4;
    private static final int CUTS = 6;
    private static final double HOLE = 4, WIDEST = 12;                     // blocks down to the floor from where there is a hole; the furthest edge that it looks for
    private static final double TOUCHES = 1, SOONER = 0.1;                 // blocks to a wall that is hit, and how much further the floor may be and still be chosen

    /** What a block looks like, for a picture that lies on it. */
    public interface World {
        void blocks(int x, int y, int z, List<AABB> into);
    }

    /**
     * One rectangle. {@code axis}: 1 is a top, and 0 and 2 are sides that look along x or z. {@code way}: 1 or -1, to which side of that axis it looks. {@code edge}: how high the ground is from which
     * the picture comes to a side: above it when it goes down there, and else below it.
     */
    public record Face(int axis, int way, AABB box, double edge) {
        /** Where on its own axis a stain has what is on this side at {@code y}: it runs on over the edge, as far as it would have gone on the ground. {@code middle}: where the middle of the stain is on that axis. */
        public double runs(double y, double middle) {
            double at = axis == 0 ? box.minX : box.minZ;
            return at + (at >= middle ? 1 : -1) * Math.abs(y - edge);
        }

        /** How far it is from this place, over the ground. */
        double far(double x, double z) {
            return Math.hypot(Math.max(0, Math.max(box.minX - x, x - box.maxX)), Math.max(0, Math.max(box.minZ - z, z - box.maxZ)));
        }
    }

    /** A piece of a column of blocks where everything is equally high, with what is solid there, from low to high. */
    private static final class Cell {
        final double x0, z0, x1, z1, far;
        final List<double[]> solid = new ArrayList<>();
        double top = Double.NaN;                             // an infinite one is a hole or a wall that goes further than the picture

        Cell(double x0, double z0, double x1, double z1, Vec3 middle) {
            this.x0 = x0;
            this.z0 = z0;
            this.x1 = x1;
            this.z1 = z1;
            this.far = Math.max(Math.max(x0 - middle.x, middle.x - x1), Math.max(z0 - middle.z, middle.z - z1));       // a picture is a square
        }

        /** The ground here for who comes from ground that is so high. */
        double from(double high) {
            double below = Double.NEGATIVE_INFINITY;
            for (double[] s : solid) {
                if (s[0] <= high + EDGE && s[1] > high + EDGE) return s[1];
                if (s[1] <= high + EDGE) below = s[1];
            }
            return below;
        }
    }

    private final World world;
    private final Vec3 middle;
    private final double reach, deep;
    private final Map<Long, List<Cell>> columns = new HashMap<>();
    private final List<Face> faces = new ArrayList<>();
    private Frame frame = Frame.FLOOR;
    private double floor, over, lowest, highest;
    private boolean level = true;

    private Surface(World world, Vec3 middle, double reach) {
        this.world = world;
        this.middle = middle;
        this.reach = Math.min(FAR, Math.max(0.05, reach));
        this.deep = Math.min(DEEPEST, 1 + this.reach / 2);
        this.lowest = middle.y - CLIMBS - Math.min(16, this.reach);
        this.highest = middle.y + CLIMBS;
    }

    /** The ground under {@code middle}, as far as {@code reach} blocks around it, or null when there is none. */
    public static Surface under(World world, Vec3 middle, double reach) {
        Surface s = new Surface(world, middle, reach);
        return s.found() ? s : null;
    }

    /** {@code water}: whether it can lie on water, as a ring does and soot does not. */
    public static Surface under(BlockGetter level, Vec3 middle, double reach, boolean water) {
        BlockPos.MutableBlockPos at = new BlockPos.MutableBlockPos();
        // Somebody who stands in the water has it around the feet; for what happens further down, the bottom is the ground
        boolean dives = !level.getFluidState(at.set(middle.x, middle.y, middle.z)).isEmpty() && !level.getFluidState(at.set(middle.x, middle.y + 0.6, middle.z)).isEmpty();
        boolean[] wet = {false};
        Surface ground = under((x, y, z, into) -> {
            BlockState block = level.getBlockState(at.set(x, y, z));
            if (block.isAir()) return;
            // How it looks, not how it feels: a fence is no higher than it looks, and grass is no ground
            boolean carries = !block.getCollisionShape(level, at).isEmpty() || block.getBlock() instanceof SnowLayerBlock;
            if (carries) block.getShape(level, at).forAllBoxes((x0, y0, z0, x1, y1, z1) -> into.add(new AABB(x + x0, y + y0, z + z0, x + x1, y + y1, z + z1)));
            FluidState fluid = dives ? null : block.getFluidState();
            if (fluid == null || fluid.isEmpty()) return;
            into.add(new AABB(x, y, z, x + 1, y + fluid.getHeight(level, at), z + 1));
            wet[0] = true;
        }, middle, reach);
        if (water || !wet[0] || ground == null) return ground;
        return level.getFluidState(at.set(middle.x, ground.floor - 0.05, middle.z)).isEmpty() ? ground : null;
    }

    /** As {@link #under}, but on what is nearest: the floor, a wall or a ceiling. All places of what comes out are in its {@link #frame}. */
    public static Surface near(BlockGetter level, Vec3 middle, double reach, boolean water) {
        BlockPos.MutableBlockPos at = new BlockPos.MutableBlockPos();
        World solid = (x, y, z, into) -> level.getBlockState(at.set(x, y, z)).getCollisionShape(level, at)
                .forAllBoxes((x0, y0, z0, x1, y1, z1) -> into.add(new AABB(x + x0, y + y0, z + z0, x + x1, y + y1, z + z1)));
        Frame side = nearest(solid, middle);
        return side.floor() ? under(level, middle, reach, water) : on(solid, side, middle, reach);
    }

    /** What lies nearest to this place. */
    public static Frame nearest(World world, Vec3 middle) {
        List<AABB> around = new ArrayList<>();
        int bx = (int) Math.floor(middle.x), by = (int) Math.floor(middle.y), bz = (int) Math.floor(middle.z);
        for (int x = bx - 1; x <= bx + 1; x++) for (int y = by - 2; y <= by + 1; y++) for (int z = bz - 1; z <= bz + 1; z++) world.blocks(x, y, z, around);
        Frame best = Frame.FLOOR;
        double least = Double.POSITIVE_INFINITY;
        for (Frame f : Frame.ALL) {
            Vec3 here = f.in(middle);
            for (AABB box : around) {
                AABB b = f.in(box);
                double far = here.y - b.maxY;
                if (here.x < b.minX || here.x > b.maxX || here.z < b.minZ || here.z > b.maxZ || far < -0.05 || far > (f.floor() ? CLIMBS : TOUCHES)) continue;
                double counts = f.floor() ? far - SOONER : far;
                if (counts < least) {
                    least = counts;
                    best = f;
                }
            }
        }
        return best;
    }

    /** On this side of the blocks. {@code middle} is in the world. */
    public static Surface on(World world, Frame side, Vec3 middle, double reach) {
        List<AABB> one = new ArrayList<>();
        Surface s = new Surface((x, y, z, into) -> {
            Vec3 c = side.out(x + 0.5, y + 0.5, z + 0.5);
            one.clear();
            world.blocks((int) Math.floor(c.x), (int) Math.floor(c.y), (int) Math.floor(c.z), one);
            for (AABB b : one) into.add(side.in(b));
        }, side.in(middle), reach);
        s.frame = side;
        return s.found() ? s : null;
    }

    /** The space that its faces are in. */
    public Frame frame() {
        return frame;
    }

    /** How high the ground in the middle is. */
    public double floor() {
        return floor;
    }

    /** Whether one flat picture does, as on a floor. */
    public boolean level() {
        return level && over <= 0;
    }

    /** At most {@code most} of the rectangles, for who draws them {@code lift} blocks before the blocks: a top goes on as far over its edge, or a line stays open between it and the side. */
    public List<Face> closed(double lift, int most) {
        List<Face> out = new ArrayList<>();
        for (Face f : faces.subList(0, Math.min(most, faces.size()))) {
            AABB b = f.box;
            double[] more = new double[4];
            if (f.axis == 1) for (Face side : faces) {
                AABB s = side.box;
                if (side.axis == 1 || Math.abs(s.maxY - b.maxY) > EDGE) continue;
                boolean x = side.axis == 0;
                if (x ? Math.min(s.maxZ, b.maxZ) - Math.max(s.minZ, b.minZ) < EDGE : Math.min(s.maxX, b.maxX) - Math.max(s.minX, b.minX) < EDGE) continue;
                double at = x ? s.minX : s.minZ, edge = x ? side.way > 0 ? b.maxX : b.minX : side.way > 0 ? b.maxZ : b.minZ;
                if (Math.abs(at - edge) < EDGE) more[(x ? 0 : 2) + (side.way > 0 ? 1 : 0)] = lift;
            }
            else b = new AABB(b.minX, b.minY, b.minZ, b.maxX, b.maxY + lift, b.maxZ);
            out.add(new Face(f.axis, f.way, new AABB(b.minX - more[0], b.minY, b.minZ - more[2], b.maxX + more[1], b.maxY, b.maxZ + more[3]), f.edge));
        }
        return out;
    }

    /** All of it, what is nearest to the middle first. */
    public List<Face> faces() {
        return faces;
    }

    /** How much of a picture is left on something as high as {@code y}, from 0 to 1. {@code half}: half as wide as that picture is now. A blast high above the ground leaves less, or nothing. */
    public double share(double y, double half) {
        double above = over <= 0 ? 1 : Math.max(0, 1 - over / Math.max(half, 1e-3));
        return above * Math.max(0, 1 - Math.abs(y - floor) / deep);
    }

    private boolean found() {
        Cell first = null;
        for (Cell c : column((int) Math.floor(middle.x), (int) Math.floor(middle.z))) {
            if (middle.x >= c.x0 - 1e-9 && middle.x <= c.x1 && middle.z >= c.z0 - 1e-9 && middle.z <= c.z1) first = c;
        }
        if (first == null) return false;
        floor = first.from(middle.y + EDGE * 2);
        if (floor == Double.POSITIVE_INFINITY || floor - middle.y > CLIMBS) return false;
        if (middle.y - floor > HOLE) {
            Cell edge = edge();
            if (edge != null) {
                first = edge;
                floor = edge.from(middle.y + EDGE * 2);
            }
        }
        if (Double.isInfinite(floor)) return false;
        over = middle.y - floor - CLIMBS;
        if (over >= reach) return false;
        first.top = floor;
        lowest = floor - deep;
        highest = floor + deep;
        spread(first);
        return true;
    }

    /** The nearest ground beside a hole or a bridge, as high as what lies over it: that goes on from there. */
    private Cell edge() {
        int x = (int) Math.floor(middle.x), z = (int) Math.floor(middle.z);
        for (int r = 1; r <= Math.min(reach, WIDEST); r++) {
            for (int a = -r; a <= r; a++) for (int b = -r; b <= r; b += Math.abs(a) == r ? 1 : 2 * r) {
                for (Cell c : column(x + a, z + b)) {
                    double top = c.from(middle.y + EDGE * 2);
                    if (c.far <= reach && !Double.isInfinite(top) && Math.abs(middle.y - top) <= CLIMBS) return c;
                }
            }
        }
        return null;
    }

    /** From cell to cell, the nearest first. */
    private void spread(Cell first) {
        PriorityQueue<Cell> next = new PriorityQueue<>(Comparator.comparingDouble((Cell c) -> c.far).thenComparingDouble(c -> c.x0).thenComparingDouble(c -> c.z0));
        ArrayDeque<Cell> ground = new ArrayDeque<>();
        next.add(first);
        while (!next.isEmpty()) {
            Cell c = next.poll();
            ground.add(c);
            beside(c, (n, axis, way, low, high) -> {
                if (!Double.isNaN(n.top) || n.far > reach) return;
                n.top = n.from(c.top);
                if (n.top > floor + deep) n.top = Double.POSITIVE_INFINITY;
                else if (n.top < floor - deep) n.top = Double.NEGATIVE_INFINITY;
                else next.add(n);
            });
        }
        List<AABB> tops = new ArrayList<>();
        Map<List<Object>, List<AABB>> sides = new HashMap<>();
        for (Cell c : ground) {
            tops.add(new AABB(c.x0, c.top, c.z0, c.x1, c.top, c.z1));
            if (Math.abs(c.top - floor) > EDGE) level = false;
            beside(c, (n, axis, way, low, high) -> {
                if (Double.isNaN(n.top) || Math.abs(n.top - c.top) <= EDGE) return;
                level = false;
                if (n.top > c.top && !Double.isInfinite(n.top)) return;          // it draws this side itself, when it is its turn
                boolean wall = n.top > c.top;
                Cell higher = wall ? n : c;
                double from = Math.max(floor - deep, wall ? c.top : n.top), to = Math.min(floor + deep, higher.top);
                double at = axis == 0 ? way > 0 ? c.x1 : c.x0 : way > 0 ? c.z1 : c.z0, center = axis == 0 ? middle.x : middle.z;
                boolean down = (at >= center) == ((wall ? -way : way) > 0);         // it looks away from the middle: the picture comes over its top
                double edge = wall || !down ? Math.min(c.top, n.top) : c.top;
                for (double[] s : higher.solid) {
                    for (boolean above : new boolean[]{false, true}) {           // in two when the middle is halfway: it fades from there, up and down
                        double y0 = Math.max(Math.max(s[0], from), above ? floor : -1e9), y1 = Math.min(Math.min(s[1], to), above ? 1e9 : floor);
                        if (y1 - y0 < EDGE) continue;
                        sides.computeIfAbsent(List.of(axis, wall ? -way : way, at, y0, y1, edge), k -> new ArrayList<>())
                                .add(axis == 0 ? new AABB(at, y0, low, at, y1, high) : new AABB(low, y0, at, high, y1, at));
                    }
                }
            });
        }
        for (AABB b : joined(joined(tops, 0), 2)) faces.add(new Face(1, 1, b, b.maxY));
        sides.forEach((key, all) -> {
            int axis = (Integer) key.get(0);
            for (AABB b : joined(all, 2 - axis)) faces.add(new Face(axis, (Integer) key.get(1), b, (Double) key.get(5)));
        });
        faces.sort(Comparator.comparingDouble((Face f) -> f.far(middle.x, middle.z)).thenComparingInt(Face::axis).thenComparingInt(Face::way)
                .thenComparingDouble(f -> f.box.minX).thenComparingDouble(f -> f.box.minZ).thenComparingDouble(f -> f.box.minY));
    }

    private interface Beside {
        /** A cell on the {@code way} side along this axis, and from where to where they touch. */
        void cell(Cell next, int axis, int way, double low, double high);
    }

    private void beside(Cell c, Beside out) {
        int bx = (int) Math.floor((c.x0 + c.x1) / 2), bz = (int) Math.floor((c.z0 + c.z1) / 2);
        for (int axis = 0; axis <= 2; axis += 2) for (int way = -1; way <= 1; way += 2) {
            double at = axis == 0 ? way > 0 ? c.x1 : c.x0 : way > 0 ? c.z1 : c.z0;
            boolean out2 = Math.abs(at - Math.rint(at)) < 1e-9;
            for (Cell n : column(bx + (out2 && axis == 0 ? way : 0), bz + (out2 && axis == 2 ? way : 0))) {
                double touches = axis == 0 ? way > 0 ? n.x0 : n.x1 : way > 0 ? n.z0 : n.z1;
                if (n == c || Math.abs(touches - at) > 1e-9) continue;
                double low = axis == 0 ? Math.max(c.z0, n.z0) : Math.max(c.x0, n.x0), high = axis == 0 ? Math.min(c.z1, n.z1) : Math.min(c.x1, n.x1);
                if (high - low > 1e-9) out.cell(n, axis, way, low, high);
            }
        }
    }

    /** The cells of one column of blocks: one for a whole block, more for stairs, a fence or a flower pot. */
    private List<Cell> column(int bx, int bz) {
        return columns.computeIfAbsent((long) bx << 32 ^ bz & 0xffffffffL, k -> {
            List<AABB> boxes = new ArrayList<>();
            for (int y = (int) Math.floor(lowest) - 1; y <= (int) Math.floor(highest) + 1; y++) world.blocks(bx, y, bz, boxes);
            double[] xs = cuts(boxes, bx, true), zs = cuts(boxes, bz, false);
            List<Cell> out = new ArrayList<>();
            for (int i = 0; i + 1 < xs.length; i++) for (int j = 0; j + 1 < zs.length; j++) {
                Cell c = new Cell(xs[i], zs[j], xs[i + 1], zs[j + 1], middle);
                double x = (c.x0 + c.x1) / 2, z = (c.z0 + c.z1) / 2;
                boxes.stream().filter(b -> b.minX < x && b.maxX > x && b.minZ < z && b.maxZ > z).sorted(Comparator.comparingDouble(b -> b.minY)).forEach(b -> {
                    double[] last = c.solid.isEmpty() ? null : c.solid.getLast();
                    if (last != null && b.minY <= last[1] + EDGE) last[1] = Math.max(last[1], b.maxY);
                    else c.solid.add(new double[]{b.minY, b.maxY});
                });
                out.add(c);
            }
            return out;
        });
    }

    private static double[] cuts(List<AABB> boxes, int from, boolean x) {
        TreeSet<Double> at = new TreeSet<>();
        for (AABB b : boxes) for (double v : x ? new double[]{b.minX, b.maxX} : new double[]{b.minZ, b.maxZ}) {
            double rounded = Math.rint(v * 32) / 32;
            if (rounded > from && rounded < from + 1) at.add(rounded);
        }
        while (at.size() > CUTS) at.pollLast();                  // something very fine: roughly is enough
        at.add((double) from);
        at.add(from + 1.0);
        return at.stream().mapToDouble(Double::doubleValue).toArray();
    }

    /** Rectangles that lie against each other along an axis, and are equally wide and high, as one. */
    private static List<AABB> joined(List<AABB> all, int axis) {
        Map<List<Double>, List<AABB>> rows = new java.util.LinkedHashMap<>();
        for (AABB b : all) rows.computeIfAbsent(axis == 0 ? List.of(b.minY, b.maxY, b.minZ, b.maxZ) : List.of(b.minY, b.maxY, b.minX, b.maxX), k -> new ArrayList<>()).add(b);
        List<AABB> out = new ArrayList<>();
        for (List<AABB> row : rows.values()) {
            row.sort(Comparator.comparingDouble(b -> axis == 0 ? b.minX : b.minZ));
            AABB last = null;
            for (AABB b : row) {
                if (last != null && Math.abs(axis == 0 ? last.maxX - b.minX : last.maxZ - b.minZ) < 1e-9) last = last.minmax(b);
                else {
                    if (last != null) out.add(last);
                    last = b;
                }
            }
            if (last != null) out.add(last);
        }
        return out;
    }
}
