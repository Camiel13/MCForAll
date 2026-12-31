package mcforall.runtime.client;

import com.google.gson.JsonArray;
import com.google.gson.JsonParser;
//? if >=1.21.3
import com.mojang.blaze3d.ProjectionType;
//? end
import com.mojang.blaze3d.systems.RenderSystem;
import com.mojang.blaze3d.vertex.PoseStack;
import com.mojang.blaze3d.vertex.VertexConsumer;
import mcforall.runtime.CarriedMob;
import mcforall.runtime.EntityDefinition;
import mcforall.runtime.Live;
import mcforall.runtime.rig.Pose;
import net.fabricmc.loader.api.FabricLoader;
import net.minecraft.client.Minecraft;
import net.minecraft.client.model.geom.ModelPart;
import net.minecraft.world.phys.Vec3;
import org.joml.Matrix3f;
import org.joml.Matrix4f;
import org.joml.Vector3f;

import java.io.IOException;
import java.io.Reader;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Map;
import java.util.Set;
import java.util.function.IntPredicate;
import java.util.stream.IntStream;

/**
 * The faces of one model, as {@code mcfa build} wrote them in {@code mcforall/models}: they are drawn as they lie in the pose. It
 * is a cube of a vanilla model part, because that part of the game is the same in every version and does the rest.
 */
final class Faces extends ModelPart.Cube {
    /** Of a face: 4 corners, the normal, the texture rectangle. */
    private static final int SIZE = 4 * 3 + 3 + 4;

    static final float SOLID = 0.995f;                   // from here on it is drawn as what nobody sees through

    // What a face is: the two sides of a box without thickness lie in the same place, so only the one that faces the eye counts. The back of a closed box is behind its front, so nobody misses it
    // from outside. FIRST is the first side of the next closed box
    private static final int SKIN = 1, CLOSED = 2, FIRST = 3;
    private static final float CLEAR = 0.25f;            // blocks that the eye has to be away from a side to be sure on which side it is: it sways a little to and fro when a player walks, and sees nothing that is very near

    private final int[] bone, kind;
    private final float[] numbers;
    private final boolean light;
    Pose pose;
    boolean[] hidden;
    CarriedMob.Cut cut;

    private Faces(int[] bone, int[] kind, float[] numbers, boolean light) {
        super(0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, false, 64, 64, Set.of());
        this.bone = bone;
        this.kind = kind;
        this.numbers = numbers;
        this.light = light;
    }

    /** One for each variant. */
    static Faces[] all(EntityDefinition d) {
        return d.variants().stream().map(v -> read(d, v)).toArray(Faces[]::new);
    }

    /** Only the glowing bones of each, as strong as their light is in the pose. Null where nothing glows. */
    static Faces[] lights(EntityDefinition d, Faces[] all) {
        Faces[] out = new Faces[all.length];
        for (int i = 0; i < out.length; i++) {
            Set<String> glowing = d.variants().get(i).glowing();
            if (!glowing.isEmpty()) out[i] = all[i].only(b -> glowing.contains(d.rig().bones.get(b).name()));
        }
        return out;
    }

    private Faces only(IntPredicate bones) {
        int[] those = IntStream.range(0, bone.length).filter(i -> bones.test(bone[i])).toArray();
        float[] n = new float[those.length * SIZE];
        for (int i = 0; i < those.length; i++) System.arraycopy(numbers, those[i] * SIZE, n, i * SIZE, SIZE);
        return new Faces(IntStream.of(those).map(i -> bone[i]).toArray(), IntStream.of(those).map(i -> kind[i]).toArray(), n, true);
    }

    private static Faces read(EntityDefinition d, EntityDefinition.Variant variant) {
        String name = "mcforall/models/" + variant.file(d.id()) + ".json";
        Path file = FabricLoader.getInstance().getModContainer(d.id().getNamespace()).flatMap(m -> Live.find(m, name))
                .orElseThrow(() -> new IllegalStateException("[MCForAll] " + d.id() + ": " + name + " is missing, build the mod again"));
        try (Reader in = Files.newBufferedReader(file)) {
            JsonArray faces = JsonParser.parseReader(in).getAsJsonObject().getAsJsonArray("faces");
            int[] bone = new int[faces.size()], kind = new int[faces.size()];
            float[] numbers = new float[faces.size() * SIZE];
            for (int i = 0; i < bone.length; i++) {
                JsonArray f = faces.get(i).getAsJsonArray();
                bone[i] = f.get(0).getAsInt();
                kind[i] = f.get(1).getAsInt();
                for (int k = 0; k < SIZE; k++) numbers[i * SIZE + k] = f.get(k + 2).getAsFloat();
            }
            return new Faces(bone, kind, numbers, false);
        } catch (IOException e) {
            throw new IllegalStateException("[MCForAll] cannot read the model of " + d.id(), e);
        }
    }

    /** All of them as one part. Only the one that has a pose is drawn. */
    static ModelPart part(Faces[] all) {
        return new ModelPart(java.util.Arrays.stream(all).filter(java.util.Objects::nonNull).map(f -> (ModelPart.Cube) f).toList(), Map.of());
    }

    @Override
    public void compile(PoseStack.Pose at, VertexConsumer out, int lightCoords, int overlay, int color) {
        float seen = pose == null ? 0 : pose.rig.seen(pose);
        if (seen <= 0.01f) return;
        int whole = seen >= SOLID ? color : Math.round((color >>> 24) * seen) << 24 | color & 0xFFFFFF;
        // Vanilla models hang upside down from 1.5 blocks above the feet, files stand on the ground
        Matrix4f model = new Matrix4f(at.pose()).translate(0, 1.5f, 0).scale(1 / 16f, -1 / 16f, 1 / 16f);
        Matrix4f[] bones = pose.still();
        float[] plane = cut == null ? null : plane(cut);
        boolean closed = plane == null && seen >= SOLID && color >>> 24 == 255 && fromAnEye();
        Matrix4f m = new Matrix4f(), back = new Matrix4f();
        Matrix3f turn = new Matrix3f();
        Vector3f p = new Vector3f(), normal = new Vector3f(), eye = new Vector3f();
        int now = -1, tint = whole;
        float clear = 0;
        boolean gone = true, outside = false;
        for (int i = 0; i < bone.length; i++) {
            int n = i * SIZE;
            if (bone[i] != now) {                         // those of one bone come after each other
                now = bone[i];
                gone = hidden != null && hidden[now] || Math.abs(bones[now].determinant3x3()) < 1e-9f;
                if (!gone && light) {
                    int l = pose.rig.bones.get(now).light();
                    float strength = (l < 0 ? 1f : pose.lights[l]) * seen;
                    gone = strength <= 0.01f;
                    tint = Light.color(strength);
                }
                if (!gone) {
                    model.mul(bones[now], m).normal(turn);
                    m.invertAffine(back).getTranslation(eye);             // where the eye is among the numbers of this bone
                    clear = CLEAR / (float) Math.sqrt(Math.min(m.getColumn(0, p).lengthSquared(), Math.min(m.getColumn(1, p).lengthSquared(), m.getColumn(2, p).lengthSquared())));
                }
            }
            if (gone) continue;
            if (kind[i] == SKIN) {
                if (before(i, eye) < 0) continue;
            } else if (kind[i] != 0 && closed) {
                if (kind[i] == FIRST) outside = outside(i, eye, clear);
                if (outside && before(i, eye) < -clear) continue;
            }
            turn.transform(normal.set(numbers[n + 12], numbers[n + 13], numbers[n + 14])).normalize();
            if (plane != null) {
                before(n, m, plane, out, tint, overlay, lightCoords, normal);
                continue;
            }
            for (int corner = 0; corner < 4; corner++) {
                int c = n + corner * 3;
                m.transformPosition(p.set(numbers[c], numbers[c + 1], numbers[c + 2]));
                out.addVertex(p.x, p.y, p.z, tint, numbers[n + (corner < 2 ? 15 : 17)], numbers[n + (corner == 0 || corner == 3 ? 16 : 18)],
                        overlay, lightCoords, normal.x, normal.y, normal.z);
            }
        }
    }

    /** A gate as this part is drawn: from the eye, along the axes of the world. */
    private static float[] plane(CarriedMob.Cut cut) {
        Vec3 eye = Minecraft.getInstance().gameRenderer.mainCamera().position(), at = cut.at().subtract(eye);
        return new float[]{(float) cut.way().x, (float) cut.way().y, (float) cut.way().z, (float) at.dot(cut.way())};
    }

    /** One face, or what is left of it before a gate: a corner past it makes way for the two places where its sides cross the gate. */
    private void before(int n, Matrix4f m, float[] plane, VertexConsumer out, int tint, int overlay, int lightCoords, Vector3f normal) {
        float[][] corners = new float[4][];
        Vector3f p = new Vector3f();
        for (int i = 0; i < 4; i++) {
            m.transformPosition(p.set(numbers[n + i * 3], numbers[n + i * 3 + 1], numbers[n + i * 3 + 2]));
            corners[i] = new float[]{p.x, p.y, p.z, numbers[n + (i < 2 ? 15 : 17)], numbers[n + (i == 0 || i == 3 ? 16 : 18)], p.x * plane[0] + p.y * plane[1] + p.z * plane[2] - plane[3]};
        }
        float[][] left = new float[6][];
        int many = 0;
        for (int i = 0; i < 4; i++) {
            float[] a = corners[i], b = corners[(i + 1) % 4];
            if (a[5] <= 0) left[many++] = a;
            if (a[5] <= 0 == b[5] <= 0) continue;
            float u = a[5] / (a[5] - b[5]);
            float[] c = left[many++] = new float[6];
            for (int k = 0; k < 5; k++) c[k] = a[k] + (b[k] - a[k]) * u;
        }
        for (int first = 1; first + 1 < many; first += 2) {                // in fours, the last of them twice when there are three
            for (float[] c : new float[][]{left[0], left[first], left[first + 1], left[Math.min(first + 2, many - 1)]}) {
                out.addVertex(c[0], c[1], c[2], tint, c[3], c[4], overlay, lightCoords, normal.x, normal.y, normal.z);
            }
        }
    }

    /** How far the eye is before this face, and below 0 when it sees the back. */
    private float before(int face, Vector3f eye) {
        int n = face * SIZE;
        return (eye.x - numbers[n]) * numbers[n + 12] + (eye.y - numbers[n + 1]) * numbers[n + 13] + (eye.z - numbers[n + 2]) * numbers[n + 14];
    }

    /** Whether the eye is outside the closed box that begins with this face. From inside there are only backs to see, and then they count. */
    private boolean outside(int first, Vector3f eye, float clear) {
        for (int i = first; i < kind.length && (i == first || kind[i] == CLOSED); i++) {
            if (before(i, eye) > clear) return true;
        }
        return false;
    }

    /** Whether it is seen from the origin, as in the world. Not in a screen, where nothing gets smaller further away, and not for the shadows of a shader pack. */
    private static boolean fromAnEye() {
        //? if >=1.21.3
        return RenderSystem.getProjectionType() == ProjectionType.PERSPECTIVE && !ShaderPack.used();
        //? else
        //~ return RenderSystem.getVertexSorting() == com.mojang.blaze3d.vertex.VertexSorting.DISTANCE_TO_ORIGIN && !ShaderPack.used();
        //? end
    }
}
