package mcforall.runtime;

import mcforall.runtime.fx.RigidBody;
import net.minecraft.world.phys.AABB;
import org.joml.Vector3d;
import org.junit.jupiter.api.Test;

import java.util.ArrayList;
import java.util.List;
import java.util.Random;
import java.util.function.Function;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class RigidBodyTest {
    /** A flat floor of blocks with its top at 0, and a wall from x = 10. */
    private static final Function<AABB, List<AABB>> WORLD = area -> {
        List<AABB> out = new ArrayList<>();
        for (int x = (int) Math.floor(area.minX); x <= Math.floor(area.maxX); x++)
            for (int y = (int) Math.floor(area.minY); y <= Math.floor(area.maxY); y++)
                for (int z = (int) Math.floor(area.minZ); z <= Math.floor(area.maxZ); z++)
                    if (y < 0 || x >= 10) out.add(new AABB(x, y, z, x + 1, y + 1, z + 1));
        return out;
    };

    private static double highestAfterBounce(RigidBody b) {
        boolean hit = false;
        double top = 0;
        for (int i = 0; i < 200; i++) {
            b.tick(0.05, false, WORLD);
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
                b.tick(0.05, false, WORLD);
                assertTrue(b.at.y > 0 && b.at.x < 10, "inside a block: " + b.at);
            }
            assertTrue(b.asleep(), "still moving after 20 s: " + b.velocity + " " + b.spin);
            assertTrue(turned > 2, "it hardly turned: " + turned);
            double steepest = 0;
            for (Vector3d axis : List.of(new Vector3d(1, 0, 0), new Vector3d(0, 1, 0), new Vector3d(0, 0, 1))) {
                steepest = Math.max(steepest, Math.abs(b.turn.transform(new Vector3d(axis)).y));
            }
            assertTrue(steepest > 0.99, "it came to rest on an edge: " + steepest);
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
                b.tick(0.05, false, WORLD);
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
        for (int i = 0; i < 10; i++) b.tick(0.05, false, WORLD);
        assertEquals(b.velocity.z, b.spin.x * 0.3, 0.05); // its underside stands still
        double z = b.at.z;
        for (int i = 0; i < 400 && !b.asleep(); i++) b.tick(0.05, false, WORLD);
        assertTrue(b.asleep() && b.at.z > z + 0.5, "at " + b.at);
        assertEquals(0.3, b.at.y, 0.02);
    }

    @Test
    void wallsWaterAndBlows() {
        RigidBody b = RigidBody.box(0.4, 0.4, 0.4);
        b.at.set(8, 1, 0.5);
        b.velocity.set(55, 0, 0);
        for (int i = 0; i < 100; i++) b.tick(0.05, false, WORLD);
        assertTrue(b.at.x < 10 && b.at.x > 0, "went through the wall: " + b.at);

        RigidBody wood = RigidBody.box(0.5, 0.5, 0.5);
        wood.density = 0.6;
        wood.at.set(0, 5, 0);
        wood.tick(0.05, true, area -> List.of());
        assertTrue(wood.velocity.y > 0, "wood floats");

        RigidBody light = RigidBody.ball(0.5), heavy = RigidBody.ball(0.5);
        heavy.density = 7.5;
        light.push(new Vector3d(4, 0, 0), null);
        heavy.push(new Vector3d(4, 0, 0), null);
        assertEquals(3, light.velocity.x / heavy.velocity.x, 1e-6);
    }

    @Test
    void theyPushEachOther() {
        RigidBody a = RigidBody.ball(1), b = RigidBody.ball(1);
        a.at.set(0, 0.5, 0);
        b.at.set(0.8, 0.5, 0);
        a.velocity.set(4, 0, 0);
        assertTrue(RigidBody.collide(a, b));
        assertTrue(b.velocity.x > 1 && a.velocity.x < 3);
        a.at.set(-3, 0, 0);
        assertFalse(RigidBody.collide(a, b));
    }
}
