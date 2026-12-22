package mcforall.runtime;

import mcforall.runtime.fx.Surface;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;
import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.function.Predicate;

import static org.junit.jupiter.api.Assertions.*;

class SurfaceTest {
    private static final Vec3 MIDDLE = new Vec3(0.5, 0.1, 0.5);

    /** A floor at 0 with these blocks on it, each from corner to corner. */
    private static Surface.World with(AABB... more) {
        return holes((x, z) -> false, more);
    }

    private interface Hole {
        boolean at(int x, int z);
    }

    private static Surface.World holes(Hole hole, AABB... more) {
        return (x, y, z, into) -> {
            if (y < 0 && !(hole.at(x, z) && y >= -2)) into.add(new AABB(x, y, z, x + 1, y + 1, z + 1));
            for (AABB b : more) if (Math.floor(b.minX) == x && Math.floor(b.minY) == y && Math.floor(b.minZ) == z) into.add(b);
        };
    }

    private static List<Surface.Face> of(Surface s, Predicate<Surface.Face> which) {
        return s.faces().stream().filter(which).toList();
    }

    @Test
    void onAFloorOnePictureDoes() {
        Surface s = Surface.under(with(), MIDDLE, 3);
        assertTrue(s.level());
        assertEquals(0, s.floor());
        assertEquals(1, s.faces().size(), "one rectangle for all of it");
        assertEquals(1, s.share(0, 3));
    }

    @Test
    void itGoesUpAndDownTheSides() {
        Surface s = Surface.under(with(new AABB(2, 0, 0, 3, 1, 1)), MIDDLE, 3);
        assertFalse(s.level());
        List<Surface.Face> up = of(s, f -> f.axis() == 1 && f.box().minY == 1);
        assertEquals(new AABB(2, 1, 0, 3, 1, 1), up.getFirst().box());
        assertEquals(1, up.size());
        List<Surface.Face> near = of(s, f -> f.axis() == 0 && f.way() == -1), beside = of(s, f -> f.axis() == 2);
        assertEquals(new AABB(2, 0, 0, 2, 1, 1), near.getFirst().box());
        assertEquals(2, beside.size(), "the two sides of the block");
        assertTrue(s.share(1, 3) > 0.4 && s.share(1, 3) < 1);
        assertEquals(1, s.share(0, 3));
        double floor = of(s, f -> f.axis() == 1 && f.box().minY == 0).stream().mapToDouble(f -> f.box().getXsize() * f.box().getZsize()).sum();
        assertTrue(floor > 28 && floor < 49, "no floor under the block: " + floor);
    }

    @Test
    void noLineStaysOpenAlongAnEdge() {
        Surface s = Surface.under(with(new AABB(2, 0, 0, 3, 1, 1)), MIDDLE, 3);
        List<Surface.Face> closed = s.closed(0.03, 60);
        assertEquals(s.faces().size(), closed.size());
        AABB top = closed.stream().filter(f -> f.axis() == 1 && f.box().minY == 1).findFirst().orElseThrow().box();
        assertEquals(new AABB(1.97, 1, -0.03, 3.03, 1, 1.03), top, "further on every side where it goes down");
        assertTrue(closed.stream().filter(f -> f.axis() != 1).allMatch(f -> f.box().maxY == 1.03 && f.box().minY == 0), "and the sides come up to it");
        for (int i = 0; i < closed.size(); i++) {
            AABB was = s.faces().get(i).box(), now = closed.get(i).box();
            if (was.minY == 0 && was.maxY == 0) assertEquals(was, now, "the floor below stays as it is");
        }
        assertEquals(2, s.closed(0.03, 2).size());
    }

    @Test
    void itGoesOverAnEdge() {
        Surface s = Surface.under(holes((x, z) -> x >= 1), MIDDLE, 3);
        List<Surface.Face> side = of(s, f -> f.axis() == 0);
        assertEquals(1, side.size());
        assertEquals(1, side.getFirst().way());
        assertEquals(1, side.getFirst().box().minX);
        assertEquals(-2, side.getFirst().box().minY);
        assertTrue(s.faces().stream().noneMatch(f -> f.axis() == 1 && f.box().minX >= 1 && f.box().minY > -1.9), "nothing over the hole");
        assertEquals(1, of(s, f -> f.axis() == 1 && f.box().minY == -2).size());
    }

    @Test
    void roofsStayClean() {
        Surface s = Surface.under(with(new AABB(1, 2, 0, 2, 3, 1), new AABB(0, 3, 0, 1, 4, 1)), MIDDLE, 3);
        assertTrue(s.level(), () -> s.faces().toString());
    }

    @Test
    void aWallTakesItUpToWhereItFades() {
        AABB[] wall = new AABB[6 * 9];
        for (int i = 0; i < wall.length; i++) wall[i] = new AABB(2, i / 9, i % 9 - 4, 3, i / 9 + 1, i % 9 - 3);
        Surface s = Surface.under(with(wall), MIDDLE, 3);
        assertTrue(of(s, f -> f.axis() == 1 && f.box().minY > 0).isEmpty(), "its top is too high");
        assertTrue(of(s, f -> f.axis() == 0).stream().allMatch(f -> f.way() == -1 && f.box().minX == 2));
        double top = s.faces().stream().mapToDouble(f -> f.box().maxY).max().orElseThrow();
        assertEquals(2.5, top, 1e-6);
        assertEquals(0, s.share(top, 3), 1e-6);
        assertTrue(of(s, f -> f.box().minX > 2.5).isEmpty(), "nothing behind the wall");
    }

    @Test
    void stairsAndSlabsAreAsHighAsTheyLook() {
        Surface s = Surface.under(with(new AABB(1, 0, 0, 2, 0.5, 1), new AABB(1.5, 0.5, 0, 2, 1, 1)), MIDDLE, 2);
        assertEquals(new AABB(1, 0.5, 0, 1.5, 0.5, 1), of(s, f -> f.axis() == 1 && f.box().minY == 0.5).getFirst().box());
        assertEquals(new AABB(1.5, 1, 0, 2, 1, 1), of(s, f -> f.axis() == 1 && f.box().minY == 1).getFirst().box());
        assertEquals(List.of(1.0, 1.5), of(s, f -> f.axis() == 0 && f.way() == -1).stream().map(f -> f.box().minX).toList());
    }

    @Test
    void highInTheAirThereIsLessOfItAndThenNothing() {
        Surface s = Surface.under(with(), new Vec3(0.5, 1.4, 0.5), 3);
        assertTrue(s.level() && s.share(0, 3) == 1, "somebody's middle is above the ground");
        s = Surface.under(with(), new Vec3(0.5, 3, 0.5), 3);
        assertFalse(s.level());
        assertEquals(0.5, s.share(0, 3), 1e-6);
        assertEquals(0, s.share(0, 1.4), 1e-6, "a ring that has only begun does not reach the ground");
        assertNull(Surface.under(with(), new Vec3(0.5, 4.6, 0.5), 3));
        assertNull(Surface.under((x, y, z, into) -> into.add(new AABB(x, y, z, x + 1, y + 1, z + 1)), MIDDLE, 3), "deep in the ground");
    }

    @Test
    void theOrderIsTheSameEveryTime() {
        Surface.World hills = (x, y, z, into) -> { if (y < Math.floorMod(x * 7 + z * 13, 3) - 1) into.add(new AABB(x, y, z, x + 1, y + 1, z + 1)); };
        assertEquals(Surface.under(hills, MIDDLE, 4).faces(), Surface.under(hills, MIDDLE, 4).faces());
        long begin = System.nanoTime();
        for (int i = 0; i < 200; i++) Surface.under(hills, MIDDLE, 4);
        assertTrue((System.nanoTime() - begin) / 200 < 5_000_000, "it takes " + (System.nanoTime() - begin) / 200 + " ns");
    }
}
