package mcforall.runtime.rig;

import net.minecraft.world.phys.Vec3;
import org.joml.Matrix4f;
import org.joml.Quaternionfc;
import org.joml.Vector3f;

import java.util.Arrays;

/**
 * Where every bone is at one moment. {@code values}: per bone rotation (degrees), position (pixels) and scale, as in the
 * clip files. {@code lights}: how strong every light glows.
 */
public final class Pose {
    public final Rig rig;
    public final float[] values;
    public final float[] lights;

    public Pose(Rig rig) {
        this.rig = rig;
        this.values = new float[rig.bones.size() * Rig.CHANNELS];
        this.lights = new float[rig.lights.size()];
        rest();
    }

    public Pose copy() {
        Pose p = new Pose(rig);
        copyTo(p);
        return p;
    }

    void copyTo(Pose p) {
        System.arraycopy(values, 0, p.values, 0, values.length);
        System.arraycopy(lights, 0, p.lights, 0, lights.length);
    }

    public void rest() {
        for (int i = 0; i < values.length; i++) values[i] = i % Rig.CHANNELS >= 6 ? 1f : 0f;
        Arrays.fill(lights, 1f);
    }

    /** Put a clip on top: every bone that it moves gets exactly the pose of this clip. */
    public void apply(Rig.Clip clip, float t) {
        for (int b = 0; b < clip.moves().length; b++) {
            if (!clip.moves()[b]) continue;
            for (int k = 0; k < Rig.CHANNELS; k++) values[b * Rig.CHANNELS + k] = k >= 6 ? 1f : 0f;
        }
        for (Rig.Track track : clip.tracks()) track.sample(t, values, track.bone() * Rig.CHANNELS + track.channel() * 3);
        for (Rig.Track track : clip.lights()) track.sample(t, lights, track.bone());
    }

    /** Turn a bone a little more, in degrees. */
    public void turn(int bone, float x, float y, float z) {
        values[bone * Rig.CHANNELS] += x;
        values[bone * Rig.CHANNELS + 1] += y;
        values[bone * Rig.CHANNELS + 2] += z;
    }

    /** The transform of a bone and everything above it, in model pixels. */
    public Matrix4f matrix(int bone) {
        int parent = rig.bones.get(bone).parent();
        return step(parent >= 0 ? matrix(parent) : new Matrix4f(), bone);
    }

    /** {@link #matrix} of every bone at once. */
    public Matrix4f[] matrices() {
        Matrix4f[] out = new Matrix4f[rig.bones.size()];
        for (int i = 0; i < out.length; i++) {
            int parent = rig.bones.get(i).parent();
            out[i] = step(parent >= 0 ? new Matrix4f(out[parent]) : new Matrix4f(), i);
        }
        return out;
    }

    private Matrix4f[] still;

    /** The same for a pose that does not change any more, such as a {@link #copy}: the layers of one picture share them. */
    public Matrix4f[] still() {
        return still != null ? still : (still = matrices());
    }

    private Matrix4f step(Matrix4f m, int bone) {
        Rig.Bone b = rig.bones.get(bone);
        int v = bone * Rig.CHANNELS;
        float rad = (float) (Math.PI / 180.0);
        return m.translate(values[v + 3] + b.px(), values[v + 4] + b.py(), values[v + 5] + b.pz())
                .rotateZ(-(b.rz() + values[v + 2]) * rad).rotateY((b.ry() + values[v + 1]) * rad).rotateX(-(b.rx() + values[v]) * rad)
                .scale(values[v + 6], values[v + 7], values[v + 8]).translate(-b.px(), -b.py(), -b.pz());
    }

    /** Place of a locator in blocks from the feet of the entity: x to its left, y up, z forward. Null when there is none. */
    public Vec3 locator(String name) {
        Rig.Locator l = rig.locators.get(name);
        return l == null ? null : point(l.bone(), l.x(), l.y(), l.z());
    }

    public Vec3 point(int bone, float x, float y, float z) {
        Vector3f p = matrix(bone).transformPosition(new Vector3f(x, y, z));
        return new Vec3(p.x / 16.0, p.y / 16.0, -p.z / 16.0);
    }

    /** The way a locator looks, as a direction in the same space as {@link #locator}. */
    public Vec3 direction(String name) {
        Rig.Locator l = rig.locators.get(name);
        if (l == null) return null;
        Vector3f d = matrix(l.bone()).transformDirection(new Vector3f(l.looks())).normalize();
        return new Vec3(d.x, d.y, -d.z);
    }

    /** Above this a turn is a quarter to the side, where the first and the last angle turn around the same line: only both together mean something. */
    private static final double SIDEWAYS = 0.999999;

    /**
     * A turn in the world, for an entity that looks at yaw 0, as the three angles that a bone around all others would have in
     * a clip file. For Bedrock, where only bones can turn.
     */
    public static float[] angles(Quaternionfc turn) {
        // Not getEulerAnglesZYX: JOML 1.10.5, which Minecraft 1.21.1 has, gives other angles
        double x = -turn.x(), y = -turn.y(), z = turn.z(), w = turn.w(), side = Math.clamp(-2 * (x * z - w * y), -1.0, 1.0);
        if (Math.abs(side) > SIDEWAYS) return new float[]{(float) -Math.toDegrees(2 * Math.atan2(x, w)), side > 0 ? 90 : -90, 0};
        return new float[]{(float) -Math.toDegrees(Math.atan2(y * z + w * x, 0.5 - x * x - y * y)), (float) Math.toDegrees(Math.asin(side)),
                (float) -Math.toDegrees(Math.atan2(x * y + w * z, 0.5 - y * y - z * z))};
    }

    /** From entity space to the world, for an entity whose body looks at {@code yaw} degrees. */
    public static Vec3 toWorld(Vec3 local, float yaw) {
        return local.yRot(-yaw * (float) (Math.PI / 180.0));
    }
}
