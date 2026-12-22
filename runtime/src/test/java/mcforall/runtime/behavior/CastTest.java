package mcforall.runtime.behavior;

import mcforall.runtime.Deed;
import net.minecraft.world.phys.Vec3;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

/** Jumps and throws come down where they should, moved as the game moves things. */
class CastTest {
    @Test
    void aLeapEndsAtItsPlaceAndAtItsTime() {
        for (int ticks : new int[]{6, 12, 20, 30}) {
            for (double high : new double[]{-2, 0, 1.5}) {
                double[] v = Cast.speeds(7, high, ticks, 0.08);
                double x = 0, y = 0, vx = v[0], vy = v[1], top = 0;
                for (int i = 0; i < ticks; i++) {
                    x += vx;
                    y += vy;
                    vx *= 0.91;
                    vy = (vy - 0.08) * 0.98;
                    top = Math.max(top, y);
                }
                assertEquals(7, x, 1e-6);
                assertEquals(high, y, 1e-6);
                assertTrue(ticks < 20 || top > 1.5, "a long one goes high");
            }
        }
    }

    @Test
    void aThrowEndsAtItsPlace() {
        Vec3 from = new Vec3(1, 3, 2), to = new Vec3(9, 1, -7);
        for (double gravity : new double[]{0, 0.05}) {
            Vec3 v = Deed.arc(from, to, Vec3.ZERO, 0.9, gravity);
            double time = to.subtract(from).horizontalDistance() / v.horizontalDistance();
            Vec3 there = from.add(v.scale(time)).add(0, -gravity * time * time / 2, 0);
            assertEquals(0, there.distanceTo(to), 1e-6);
            assertEquals(0.9, v.length(), 1e-6);
        }
        assertTrue(Deed.arc(from, new Vec3(80, 1, 2), Vec3.ZERO, 0.9, 0.05).length() > 0.9, "out of reach it throws harder");
        Vec3 walks = Deed.arc(from, to, new Vec3(0.2, 0, 0), 0.9, 0.05);
        assertTrue(walks.x / Math.abs(walks.z) > 8.0 / 9, "ahead of who walks");
    }
}
