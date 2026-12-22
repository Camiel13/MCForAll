package mcforall.runtime;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import mcforall.runtime.fx.CameraPath;
import mcforall.runtime.fx.Part;
import net.minecraft.world.phys.Vec3;
import org.junit.jupiter.api.Test;

import java.io.InputStreamReader;
import java.util.Map;
import java.util.Objects;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

class CameraPathTest {
    private static final CameraPath.Pose EYES = new CameraPath.Pose(new Vec3(0, 65, 0), 170, 10);
    private static final Part.Camera FILM = (Part.Camera) Part.parse(JsonParser.parseString("""
            {"kind": "camera", "start": 0.5, "back": 1, "around": "effect", "follow": false, "radius": 32, "shots": [
             {"at": [-5, 2, 0], "look": [0, 1, 0], "seconds": 1, "ease": "in_out_sine", "hold": 0.5}, {"at": [0, 1, 4], "look": [0, 1, 0], "seconds": 2, "ease": "linear", "hold": 0}]}""").getAsJsonObject());

    /** The cases come from tests/test_pose_cases.py. */
    @Test
    void easesLikePython() {
        JsonObject cases = JsonParser.parseReader(new InputStreamReader(Objects.requireNonNull(CameraPathTest.class.getResourceAsStream("/ease_cases.json")))).getAsJsonObject();
        for (Map.Entry<String, JsonElement> e : cases.entrySet()) {
            JsonArray values = e.getValue().getAsJsonArray();
            for (int i = 0; i < values.size(); i++) assertEquals(values.get(i).getAsFloat(), CameraPath.ease(e.getKey(), i / 8f), 2e-4, e.getKey() + " at " + i);
        }
    }

    private static CameraPath.Pose at(float t) {
        return CameraPath.at(FILM, t, new Vec3(100, 64, 100), 0, 1, EYES, EYES, null, null);
    }

    /** With yaw 0 ahead is south, so to the right is west. */
    @Test
    void standsWhereTheShotsSay() {
        assertEquals(0, at(0).at().distanceTo(EYES.at()), 1e-6);
        assertEquals(0, at(1.2f).at().distanceTo(new Vec3(100, 66, 95)), 1e-6);
        assertEquals(0, at(1.2f).yaw(), 1e-4);
        assertTrue(at(1.2f).pitch() > 5);
        assertEquals(0, at(3.499f).at().distanceTo(new Vec3(96, 65, 100)), 0.01);
        assertEquals(-90, at(3.499f).yaw(), 0.1);
        assertNull(at(4.5f));
    }

    @Test
    void neverJumps() {
        CameraPath.Pose last = at(0);
        for (float t = 0; t < 4.5f; t += 0.01f) {
            CameraPath.Pose now = at(t);
            assertTrue(now.at().distanceTo(last.at()) < 3 && Math.abs(net.minecraft.util.Mth.wrapDegrees(now.yaw() - last.yaw())) < 5, "at " + t);
            last = now;
        }
        assertEquals(0, last.at().distanceTo(EYES.at()), 0.1);
    }

    /** From one side of a thing to the other: around it, and it stays in view. */
    @Test
    void goesAroundWhatItLooksAt() {
        Vec3 thing = new Vec3(0, 65, 0);
        CameraPath.Pose front = CameraPath.Pose.toward(new Vec3(1, 66, 6), thing), behind = CameraPath.Pose.toward(new Vec3(0, 67, -5), thing);
        for (float u = 0; u <= 1; u += 0.1f) {
            CameraPath.Pose p = front.to(behind, u);
            assertTrue(p.at().distanceTo(thing) > 4.9, "comes too near at " + u);
            assertEquals(0, p.ahead(p.at().distanceTo(thing)).distanceTo(thing), 0.05, "looks past it at " + u);
        }
        assertTrue(front.bends(behind));
        CameraPath.Pose eyes = new CameraPath.Pose(front.at(), front.yaw(), front.pitch());
        assertTrue(behind.to(eyes, 0.5f).at().distanceTo(thing) > 4.9);
    }

    @Test
    void onlyTurnsWhereItStands() {
        CameraPath.Pose left = CameraPath.Pose.toward(new Vec3(0, 65, 0), new Vec3(10, 65, 0)), right = CameraPath.Pose.toward(new Vec3(0, 65, 0), new Vec3(0, 65, 10));
        assertEquals(0, left.to(right, 0.5f).at().distanceTo(left.at()), 1e-6);
        assertEquals(-45, left.to(right, 0.5f).yaw(), 1e-3);
    }
}
