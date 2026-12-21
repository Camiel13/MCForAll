package mcforall.runtime;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import mcforall.runtime.rig.Animator;
import mcforall.runtime.rig.Pose;
import mcforall.runtime.rig.Rig;
import net.minecraft.world.phys.Vec3;
import org.junit.jupiter.api.Test;

import java.io.InputStreamReader;
import java.util.Objects;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

/** The cases come from tests/test_pose_cases.py: the preview and the game have to pose exactly the same. */
class PoseTest {
    private static final JsonObject CASES = JsonParser.parseReader(new InputStreamReader(
            Objects.requireNonNull(PoseTest.class.getResourceAsStream("/pose_cases.json")))).getAsJsonObject();
    private final Rig rig = Rig.parse(CASES.getAsJsonObject("rig"));

    @Test
    void posesLikeThePreview() {
        for (JsonElement e : CASES.getAsJsonArray("cases")) {
            JsonObject c = e.getAsJsonObject();
            Pose pose = new Pose(rig);
            pose.apply(rig.clips.getFirst(), rig.clips.getFirst().time(c.get("t").getAsDouble()));
            Vec3 tip = pose.locator("tip");
            assertEquals(c.getAsJsonArray("tip").get(0).getAsDouble(), tip.x, 1e-3);
            assertEquals(c.getAsJsonArray("tip").get(1).getAsDouble(), tip.y, 1e-3);
            assertEquals(c.getAsJsonArray("tip").get(2).getAsDouble(), tip.z, 1e-3);
            assertEquals(c.get("light").getAsDouble(), pose.lights[0], 1e-3);
        }
    }

    /** Bedrock turns a whole creature with a bone; that has to come out as the same turn as in the world. */
    @Test
    void aFreeTurnIsTheSameAsABone() {
        String one = "{\"bones\": [[\"all\", -1, [0, 0, 0], [0, 0, 0], null]], \"locators\": {\"tip\": [\"all\", [3, 5, -7]]}, \"clips\": []}";
        Rig all = Rig.parse(JsonParser.parseString(one).getAsJsonObject());
        java.util.Random random = new java.util.Random(1);
        Vec3 rest = new Pose(all).locator("tip");
        for (int i = 0; i < 200; i++) {
            org.joml.Quaternionf turn = new org.joml.Quaternionf().rotationXYZ(random.nextFloat() * 6, random.nextFloat() * 6, random.nextFloat() * 6);
            Pose pose = new Pose(all);
            float[] a = Pose.angles(turn);
            pose.turn(0, a[0], a[1], a[2]);
            org.joml.Vector3f wanted = turn.transform(new org.joml.Vector3f((float) rest.x, (float) rest.y, (float) rest.z));
            Vec3 got = pose.locator("tip");
            assertEquals(0, got.distanceTo(new Vec3(wanted.x, wanted.y, wanted.z)), 1e-3);
        }
    }

    @Test
    void neverJumpsBetweenClips() {
        Animator a = new Animator(rig, Animator.Look.NONE);
        ClipState playing = new ClipState(0, -1, 0, -1f), nothing = new ClipState(-1, -1, 0, -1f);
        Vec3 before = a.update(playing, 0, 0, 0, 0).locator("tip");
        double most = 0;
        for (int i = 1; i < 120; i++) {
            ClipState s = i / 13 % 2 == 0 ? playing : nothing; // also interrupts a fade halfway
            Vec3 now = a.update(s, i / 60.0, 0, 0, 0).locator("tip");
            most = Math.max(most, now.distanceTo(before));
            before = now;
        }
        assertTrue(most < 0.12, "largest step " + most);
    }

    @Test
    void looksWithoutLosingTheClip() {
        Animator a = new Animator(rig, new Animator.Look(new int[]{0}, new float[]{1f}, 60, 30));
        ClipState s = new ClipState(-1, -1, 0, -1f);
        a.update(s, 0, 0, 0, 0);
        for (int i = 1; i < 60; i++) a.update(s, i / 20.0, 0, 90, 10);
        assertEquals(60, a.pose().values[1], 0.1);
        assertEquals(10, a.pose().values[0], 0.1);
    }

    @Test
    void worldAxes() {
        Vec3 west = Pose.toWorld(new Vec3(0, 1, 2), 90); // an entity that looks west has its front at -X
        assertEquals(-2, west.x, 1e-6);
        assertEquals(0, west.z, 1e-6);
    }
}
