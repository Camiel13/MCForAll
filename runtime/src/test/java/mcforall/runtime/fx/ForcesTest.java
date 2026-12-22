package mcforall.runtime.fx;

import net.minecraft.world.phys.Vec3;
import org.junit.jupiter.api.Test;

import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

class ForcesTest {
    private static final Stage.Spot MIDDLE = new Stage.Spot(Vec3.ZERO, new Vec3(0, 0, 1));

    private static Part.Force force(String way, float seconds) {
        return new Part.Force(0, way, 10, 20, seconds, 0, List.of("players"));
    }

    /** How fast something on a floor goes after a second. {@code ground}: what the floor leaves of its speed in each tick. */
    private static double after(Part.Force f, double ground) {
        Vec3 at = new Vec3(2, 0, 0), went = Vec3.ZERO;
        for (int tick = 0; tick < 20; tick++) {
            Vec3 v = went.scale(ground);
            went = v.add(Forces.more(f, MIDDLE, at, v, went, 20, 0.2));
            at = at.add(went.scale(0.05));
        }
        return went.length() / (1 - at.lengthSqr() / 400);       // less towards the edge
    }

    @Test
    void theGroundDoesNotEatTheSpeedThatWasAsked() {
        assertEquals(10, after(force("away", 5), 0.98), 0.7);
        assertEquals(10, after(force("away", 5), 0.546), 0.7);
    }

    @Test
    void nothingGetsFasterThanAsked() {
        Vec3 fast = new Vec3(30, 0, 0), at = new Vec3(2, 0, 0);
        assertEquals(Vec3.ZERO, Forces.more(force("away", 5), MIDDLE, at, fast, fast, 20, 0.2));
        assertTrue(Forces.more(force("away", 0), MIDDLE, at, Vec3.ZERO, fast, 20, 1).length() <= 10);
    }
}
