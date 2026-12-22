package mcforall.runtime;

import mcforall.runtime.fx.RigidBody;
import mcforall.runtime.fx.Solver;
import net.minecraft.world.phys.AABB;
import org.joml.Vector3d;
import org.junit.jupiter.api.Test;

import java.util.ArrayList;
import java.util.List;
import java.util.Random;
import java.util.Arrays;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class RigidBodyTest {
    /** A flat floor of blocks with its top at 0, and a wall from x = 10. */
    private static final Solver.World WORLD = area -> {
        List<AABB> out = new ArrayList<>();
        for (int x = (int) Math.floor(area.minX); x <= Math.floor(area.maxX); x++)
            for (int y = (int) Math.floor(area.minY); y <= Math.floor(area.maxY); y++)
                for (int z = (int) Math.floor(area.minZ); z <= Math.floor(area.maxZ); z++)
                    if (y < 0 || x >= 10) out.add(new AABB(x, y, z, x + 1, y + 1, z + 1));
        return out;
    };

    /** Water up to height 0, with nothing under it. */
    private static final Solver.World POOL = new Solver.World() {
        @Override
        public List<AABB> solid(AABB area) {
            return List.of();
        }

        @Override
        public Solver.Fluid fluid(double x, double low, double high, double z) {
            return low < 0 ? new Solver.Fluid(0, 1, 0, 0) : null;
        }
    };

    /** 1 when one of its sides lies flat. */
    private static double steepest(RigidBody b) {
        double most = 0;
        for (Vector3d axis : List.of(new Vector3d(1, 0, 0), new Vector3d(0, 1, 0), new Vector3d(0, 0, 1))) most = Math.max(most, Math.abs(b.turn.transform(new Vector3d(axis)).y));
        return most;
    }

    private static void ticks(int n, RigidBody... bodies) {
        for (int i = 0; i < n; i++) Solver.tick(Arrays.asList(bodies), 0.05, WORLD);
    }

    private static double highestAfterBounce(RigidBody b) {
        boolean hit = false;
        double top = 0;
        for (int i = 0; i < 200; i++) {
            b.tick(0.05, WORLD);
            hit |= b.touching();
            if (hit) top = Math.max(top, b.at.y);
        }
        return top;
    }

    @Test
    void bounceIsWhatYouAskFor() {
        double last = -1;
        for (double bounce : new double[]{0, 0.2, 0.5, 0.85}) {
            RigidBody b = RigidBody.ball(0.5);
            b.at.set(0.5, 5, 0.5);
            b.bounce = bounce;
            double top = highestAfterBounce(b) - 0.25;
            assertTrue(top > last, "a higher bounce goes higher: " + bounce + " gave " + top);
            last = top;
            if (bounce == 0) assertTrue(top < 0.05, "it bounced " + top);
        }
        assertTrue(last < 4.75, "it never comes higher than it was");
    }

    @Test
    void whatStandsCloseTogetherStaysUp() {
        for (double gap : new double[]{0.002, 0.01, 0.04, 0.1}) {
            for (double drop : new double[]{0, 0.01, 0.2}) {
                RigidBody[] slabs = new RigidBody[4];
                for (int i = 0; i < slabs.length; i++) {
                    slabs[i] = RigidBody.box(0.75, 1.5, 0.2);
                    slabs[i].at.set(0.5, 0.75 + drop, 0.5 + i * (0.2 + gap));
                }
                ticks(100, slabs);
                for (RigidBody b : slabs) assertEquals(1, b.turn.transform(new Vector3d(0, 1, 0)).y, 0.001, "gap " + gap + ", dropped " + drop);
            }
        }
    }

    @Test
    void boxesTumbleAndComeToRestFlat() {
        Random random = new Random(4);
        for (int i = 0; i < 40; i++) {
            RigidBody b = RigidBody.box(0.2 + 0.6 * random.nextDouble(), 0.2 + 0.6 * random.nextDouble(), 0.2 + 0.6 * random.nextDouble());
            b.at.set(random.nextDouble() - 60, 2, random.nextDouble());   // far from the wall, or some lean against it
            b.velocity.set(random.nextGaussian() * 6, 8, random.nextGaussian() * 6);
            b.spin.set(random.nextGaussian() * 8, random.nextGaussian() * 8, random.nextGaussian() * 8);
            b.turn.rotationXYZ(random.nextDouble() * 6, random.nextDouble() * 6, random.nextDouble() * 6);
            double turned = 0;
            for (int t = 0; t < 400 && !b.asleep(); t++) {
                turned += b.spin.length() * 0.05;
                b.tick(0.05, WORLD);
                assertTrue(b.at.y > 0 && b.at.x < 10, "inside a block: " + b.at);
            }
            assertTrue(b.asleep(), "still moving after 20 s: " + b.velocity + " " + b.spin);
            assertTrue(turned > 2, "it hardly turned: " + turned);
            assertTrue(steepest(b) > 0.99, "it came to rest on an edge: " + steepest(b));
        }
    }

    @Test
    void nothingEndsATickInTheGround() {
        Random random = new Random(9);
        for (int i = 0; i < 60; i++) {
            RigidBody b = RigidBody.box(0.08 + 0.5 * random.nextDouble(), 0.08 + 0.5 * random.nextDouble(), 0.08 + 0.5 * random.nextDouble());
            b.at.set(-60, 3, 0);
            b.velocity.set(random.nextGaussian() * 8, -15, random.nextGaussian() * 8);
            b.spin.set(random.nextGaussian() * 10, random.nextGaussian() * 10, random.nextGaussian() * 10);
            for (int t = 0; t < 100 && !b.asleep(); t++) {
                b.tick(0.05, WORLD);
                Vector3d r = new Vector3d();
                double low = 1;
                for (int k = 0; k < 8; k++) low = Math.min(low, b.turn.transform(r.set(k % 2 * 2 - 1, k / 2 % 2 * 2 - 1, k / 4 * 2 - 1).mul(b.hx, b.hy, b.hz)).y);
                assertTrue(b.at.y + low > -0.03, "a corner is at " + (b.at.y + low));
            }
        }
    }

    @Test
    void ballsRollWithoutSlippingAndStop() {
        RigidBody b = RigidBody.ball(0.6);
        b.at.set(0.5, 0.3, 0.5);
        b.velocity.set(0, 0, 5);
        for (int i = 0; i < 10; i++) b.tick(0.05, WORLD);
        assertEquals(b.velocity.z, b.spin.x * 0.3, 0.05); // its underside stands still
        double z = b.at.z;
        for (int i = 0; i < 400 && !b.asleep(); i++) b.tick(0.05, WORLD);
        assertTrue(b.asleep() && b.at.z > z + 0.5, "at " + b.at);
        assertEquals(0.3, b.at.y, 0.02);
    }

    @Test
    void wallsWaterAndBlows() {
        RigidBody b = RigidBody.box(0.4, 0.4, 0.4);
        b.at.set(8, 1, 0.5);
        b.velocity.set(55, 0, 0);
        for (int i = 0; i < 100; i++) b.tick(0.05, WORLD);
        assertTrue(b.at.x < 10 && b.at.x > 0, "went through the wall: " + b.at);

        RigidBody wood = RigidBody.box(0.5, 0.5, 0.5);
        wood.density = 0.6;
        wood.at.set(0, -3, 0);
        wood.turn.rotationXYZ(0.6, 0, 0.4);
        for (int i = 0; i < 300; i++) wood.tick(0.05, POOL);
        assertTrue(wood.at.y > -0.25 && wood.at.y < 0.1, "wood floats: " + wood.at);
        assertTrue(steepest(wood) > 0.98, "and lies flat on the water: " + steepest(wood));

        RigidBody light = RigidBody.ball(0.5), heavy = RigidBody.ball(0.5);
        heavy.density = 7.5;
        light.push(new Vector3d(4, 0, 0), null);
        heavy.push(new Vector3d(4, 0, 0), null);
        assertEquals(3, light.velocity.x / heavy.velocity.x, 1e-6);
    }

    @Test
    void theyPushEachOther() {
        RigidBody a = RigidBody.ball(1), b = RigidBody.ball(1);
        a.at.set(-20, 0.5, 0);
        b.at.set(-18.8, 0.5, 0);
        ticks(12, b);
        assertTrue(b.asleep());
        a.velocity.set(6, 0, 0);
        ticks(6, a, b);
        assertTrue(b.velocity.x > 1 && a.velocity.x < 3 && !b.asleep(), a.velocity + " " + b.velocity);
        assertTrue(b.at.distance(a.at) > 0.99);
    }

    @Test
    void aStackStandsAndSleeps() {
        RigidBody[] stack = new RigidBody[8];
        for (int i = 0; i < stack.length; i++) {
            stack[i] = RigidBody.box(0.8, 0.8, 0.8);
            stack[i].at.set(-20 + 0.03 * (i % 3), 0.41 + 0.81 * i, 0.02 * (i % 2));
            stack[i].turn.rotationY(0.1 * i);
        }
        ticks(40, stack);
        for (int i = 0; i < stack.length; i++) {
            assertTrue(stack[i].asleep(), "still awake: " + i + " " + stack[i].velocity + stack[i].spin);
            assertEquals(0.4 + 0.8 * i, stack[i].at.y, 0.05);
            assertEquals(-20, stack[i].at.x, 0.12);
        }
        stack[0].wake();
        assertFalse(stack[7].asleep(), "what lies on it wakes too");
        ticks(100, stack);
        assertEquals(0.4 + 0.8 * 7, stack[7].at.y, 0.06);
        // Take the lowest away and the rest comes down
        stack[0].wake();
        ticks(60, Arrays.copyOfRange(stack, 1, 8));
        assertTrue(stack[1].at.y < 0.5 && stack[7].at.y < 0.4 + 0.8 * 6 + 0.1, "at " + stack[1].at.y);
    }

    @Test
    void aHeavyBallKnocksAWallOver() {
        List<RigidBody> all = new ArrayList<>();
        for (int y = 0; y < 4; y++) for (int z = 0; z < 5; z++) {
            RigidBody b = RigidBody.box(0.6, 0.6, 0.6);
            b.density = 0.65;
            b.at.set(-20, 0.3 + 0.6 * y, 0.61 * z);
            all.add(b);
        }
        for (int i = 0; i < 60; i++) Solver.tick(all, 0.05, WORLD);
        assertTrue(all.stream().allMatch(RigidBody::asleep), "a wall stands: " + all.stream().filter(b -> !b.asleep()).map(b -> b.at + " " + b.velocity + " " + b.spin).toList());
        RigidBody ball = RigidBody.ball(1);
        ball.density = 7;
        ball.at.set(-26, 1, 1.2);
        ball.velocity.set(16, 3, 0);
        all.add(ball);
        long before = System.nanoTime();
        for (int i = 0; i < 200; i++) Solver.tick(all, 0.05, WORLD);
        double ms = (System.nanoTime() - before) / 200e6;
        assertTrue(all.stream().filter(b -> b.at.x > -19).count() > 5, "it hardly moved");
        for (RigidBody b : all) assertTrue(b.at.y > 0.2 && b.at.y < 3.2 && b.velocity.length() < 1, "at " + b.at + " " + b.velocity);
        for (RigidBody a : all) for (RigidBody b : all) assertTrue(a == b || a.at.distance(b.at) > 0.5, "in each other");
        System.out.println("PHYSICS a wall of 20 that falls: " + ms + " ms a tick");
    }

    /** Thirty times as heavy as what it lands on: that may not be pressed into the ground, nor throw it off again. */
    @Test
    void somethingLightCarriesSomethingHeavy() {
        for (double off : new double[]{0, 0.05, 0.15}) {
            RigidBody crate = RigidBody.box(0.75, 0.75, 0.75), block = RigidBody.box(1, 1, 1);
            crate.density = 0.6;
            block.density = 7.8;
            crate.at.set(0.5, 0.375, 0.5);
            block.at.set(0.5 + off, 2.5, 0.5);
            for (int t = 0; t < 100; t++) {
                ticks(1, crate, block);
                assertTrue(crate.at.y > 0.36 && crate.at.y < 0.42, "the crate is at " + crate.at.y + " after " + t + " ticks");
            }
            assertTrue(block.asleep() && crate.asleep(), "they never lie still");
            assertEquals(1.25, block.at.y, 0.02);
        }
    }

    @Test
    void aBlowCountsWhereItLandsAndByWeight() {
        RigidBody crate = RigidBody.box(0.8, 0.8, 0.8);
        crate.at.set(0.5, 0.4, 0.5);
        Vector3d eye = new Vector3d(-2, 0.7, 0.5), way = new Vector3d(1, 0, 0), at = crate.meets(eye, way, 5);
        assertEquals(-0.4, at.x, 1e-6);
        assertEquals(0.3, at.y, 1e-6);
        crate.strike(new Vector3d(2, 0, 0), at);
        assertEquals(2, crate.velocity.x, 1e-6);
        assertTrue(crate.spin.z < -0.5, "hit high it tips over: " + crate.spin);
        crate.at.set(0.5, 0.4, 5);
        assertTrue(crate.meets(eye, way, 5).length() <= crate.radius() + 1e-9, "a line that misses it still ends at it");
        RigidBody ball = RigidBody.ball(1);
        ball.at.set(3, 0.7, 0.5);
        assertEquals(-0.5, ball.meets(eye, way, 8).x, 1e-6);
    }

    @Test
    void aTableStandsOnItsLegsAndAHammerFallsOnItsHead() {
        RigidBody table = RigidBody.of(List.of(new RigidBody.Shape(0, 0.35, 0, 0.5, 0.05, 0.5), new RigidBody.Shape(0.4, 0, 0.4, 0.05, 0.3, 0.05), new RigidBody.Shape(-0.4, 0, 0.4, 0.05, 0.3, 0.05),
                new RigidBody.Shape(0.4, 0, -0.4, 0.05, 0.3, 0.05), new RigidBody.Shape(-0.4, 0, -0.4, 0.05, 0.3, 0.05)));
        table.put(-20, 0.6, 0);
        RigidBody box = RigidBody.box(0.3, 0.3, 0.3);
        box.at.set(-20.3, 1.2, 0.3);
        ticks(100, table, box);
        assertTrue(table.asleep() && box.asleep());
        assertEquals(0.3, table.place(table.origin).y, 0.03);
        assertEquals(0.85, box.at.y, 0.03);
        // Its weight is in its head, so that is what it swings around
        RigidBody hammer = RigidBody.of(List.of(new RigidBody.Shape(0, 0, 0, 0.04, 0.5, 0.04), new RigidBody.Shape(0, 0.5, 0, 0.25, 0.12, 0.12)));
        assertTrue(hammer.origin.y < -0.3, "" + hammer.origin);
    }

    @Test
    void whatHangsSwingsAndStays() {
        RigidBody lamp = RigidBody.box(0.4, 0.4, 0.4);
        Vector3d hook = new Vector3d(0, 1.5, 0), place = new Vector3d(-20, 5, 0);
        lamp.at.set(-20, 3.5, 0);
        lamp.hook = new RigidBody.Hook(hook, place, null, 0, 0.1, new org.joml.Quaterniond());
        lamp.push(new Vector3d(5, 0, 0), null);
        double most = 0;
        for (int i = 0; i < 400; i++) {
            ticks(1, lamp);
            most = Math.max(most, lamp.at.x + 20);
            assertTrue(lamp.place(hook).distance(place) < 0.05, "the hook moved " + lamp.place(hook).distance(place));
        }
        assertTrue(most > 0.6 && most < 1.5, "it swung " + most);
        for (int i = 0; i < 1200 && !lamp.asleep(); i++) ticks(1, lamp);
        assertTrue(lamp.asleep() && Math.abs(lamp.at.x + 20) < 0.05, "it hangs at " + lamp.at + lamp.velocity + lamp.spin + lamp.turn);
        // A door: only around one line, and it closes by itself
        RigidBody door = RigidBody.box(1, 2, 0.1);
        door.at.set(-20, 1.1, 0);
        door.hook = new RigidBody.Hook(new Vector3d(-0.5, 0, 0), new Vector3d(-20.5, 1.1, 0), new Vector3d(0, 1, 0), 0.5, 0.5, new org.joml.Quaterniond());
        door.push(new Vector3d(0, 0, 4), new Vector3d(0.4, 0, 0));
        double open = 0;
        for (int i = 0; i < 300; i++) {
            ticks(1, door);
            open = Math.max(open, Math.abs(door.at.z));
            assertTrue(Math.abs(door.turn.x) < 0.01 && Math.abs(door.turn.z) < 0.01, "it leans over " + door.turn);
            assertEquals(1.1, door.at.y, 0.02);
        }
        assertTrue(open > 0.2 && Math.abs(door.at.z) < 0.02, "it opened " + open + " and is at " + door.at.z);
    }

    @Test
    void aFloorOfBlocksIsFlat() {
        RigidBody ball = RigidBody.ball(0.5), sled = RigidBody.box(0.8, 0.3, 0.8);
        ball.at.set(-40, 0.25, 0.5);
        ball.velocity.set(9, 0, 0);
        sled.at.set(-40, 0.15, 3);
        sled.friction = 0.02;
        sled.velocity.set(9, 0, 0.4);
        for (int i = 0; i < 40; i++) {
            ticks(1, ball, sled);
            assertTrue(ball.at.y < 0.28 && sled.at.y < 0.18, "it stumbled: " + ball.at.y + " " + sled.at.y);
        }
        assertTrue(sled.at.x > -26 && sled.velocity.x > 6);
    }

    @Test
    void manyAtOnceAreNoTrouble() {
        Random random = new Random(3);
        List<RigidBody> all = new ArrayList<>();
        for (int i = 0; i < 100; i++) {
            RigidBody b = i % 3 == 0 ? RigidBody.ball(0.5) : RigidBody.box(0.3 + 0.4 * random.nextDouble(), 0.3 + 0.4 * random.nextDouble(), 0.3 + 0.4 * random.nextDouble());
            b.at.set(-20 + random.nextGaussian(), 1 + 0.4 * i, random.nextGaussian());
            all.add(b);
        }
        long worst = 0;
        for (int i = 0; i < 400; i++) {
            long before = System.nanoTime();
            Solver.tick(all, 0.05, WORLD);
            if (i > 40) worst = Math.max(worst, System.nanoTime() - before);
        }
        System.out.println("PHYSICS a heap of 100: at worst " + worst / 1e6 + " ms a tick, asleep " + all.stream().filter(RigidBody::asleep).count());
        for (RigidBody b : all) assertTrue(b.at.y > 0.1 && b.at.isFinite() && b.at.distance(-20, 0, 0) < 40, "at " + b.at);
    }
}
