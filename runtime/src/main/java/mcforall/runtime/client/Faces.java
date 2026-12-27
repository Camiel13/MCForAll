package mcforall.runtime.client;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonParser;
import com.mojang.blaze3d.vertex.PoseStack;
import com.mojang.blaze3d.vertex.VertexConsumer;
import mcforall.runtime.EntityDefinition;
import mcforall.runtime.Live;
import mcforall.runtime.rig.Pose;
import net.fabricmc.loader.api.FabricLoader;
import net.minecraft.client.model.geom.ModelPart;
import org.joml.Matrix3f;
import org.joml.Matrix4f;
import org.joml.Vector3f;

import java.io.IOException;
import java.io.Reader;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * The faces of one model, as {@code mcfa build} wrote them in {@code mcforall/models}: they are drawn as they lie in the pose. It
 * is a cube of a vanilla model part, because that part of the game is the same in every version and does the rest.
 */
final class Faces extends ModelPart.Cube {
    /** Of a face: 4 corners, the normal, the texture rectangle. */
    private static final int SIZE = 4 * 3 + 3 + 4;

    static final float SOLID = 0.995f;                   // from here on it is drawn as what nobody sees through

    private final int[] bone;
    private final boolean[] flat;
    private final float[] numbers;
    private final boolean light;
    Pose pose;
    boolean[] hidden;

    private Faces(int[] bone, boolean[] flat, float[] numbers, boolean light) {
        super(0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, false, 64, 64, Set.of());
        this.bone = bone;
        this.flat = flat;
        this.numbers = numbers;
        this.light = light;
    }

    /** One for each variant. Null where nothing glows, when that is what was asked for. */
    static Faces[] all(EntityDefinition d, boolean light) {
        return d.variants().stream().map(v -> light && v.glowing().isEmpty() ? null : read(d, v, light)).toArray(Faces[]::new);
    }

    /** {@code light}: only the glowing bones, each as strong as its light is in the pose. */
    static Faces read(EntityDefinition d, EntityDefinition.Variant variant, boolean light) {
        String name = "mcforall/models/" + variant.file(d.id()) + ".json";
        Path file = FabricLoader.getInstance().getModContainer(d.id().getNamespace()).flatMap(m -> Live.find(m, name))
                .orElseThrow(() -> new IllegalStateException("[MCForAll] " + d.id() + ": " + name + " is missing, build the mod again"));
        try (Reader in = Files.newBufferedReader(file)) {
            List<JsonArray> faces = JsonParser.parseReader(in).getAsJsonObject().getAsJsonArray("faces").asList().stream()
                    .map(JsonElement::getAsJsonArray)
                    .filter(f -> !light || variant.glowing().contains(d.rig().bones.get(f.get(0).getAsInt()).name())).toList();
            int[] bone = new int[faces.size()];
            boolean[] flat = new boolean[faces.size()];
            float[] numbers = new float[faces.size() * SIZE];
            for (int i = 0; i < bone.length; i++) {
                JsonArray f = faces.get(i);
                bone[i] = f.get(0).getAsInt();
                flat[i] = f.get(1).getAsInt() != 0;
                for (int k = 0; k < SIZE; k++) numbers[i * SIZE + k] = f.get(k + 2).getAsFloat();
            }
            return new Faces(bone, flat, numbers, light);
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
        Matrix4f[] bones = pose.matrices();
        Matrix3f[] turns = new Matrix3f[bones.length];
        for (int i = 0; i < bones.length; i++) {
            boolean gone = hidden != null && hidden[i] || Math.abs(bones[i].determinant3x3()) < 1e-9f;
            bones[i] = gone ? null : model.mul(bones[i], new Matrix4f());
            if (!gone) turns[i] = bones[i].normal(new Matrix3f());
        }
        Vector3f p = new Vector3f(), normal = new Vector3f();
        for (int i = 0; i < bone.length; i++) {
            int b = bone[i], n = i * SIZE;
            Matrix4f m = bones[b];
            if (m == null) continue;
            int tint = whole;
            if (light) {
                int l = pose.rig.bones.get(b).light();
                float strength = (l < 0 ? 1f : pose.lights[l]) * seen;
                if (strength <= 0.01f) continue;
                tint = Light.color(strength);
            }
            turns[b].transform(normal.set(numbers[n + 12], numbers[n + 13], numbers[n + 14])).normalize();
            // Both sides of a box without thickness are in the same place: only the one that faces the eye counts
            if (flat[i] && m.transformPosition(p.set(numbers[n], numbers[n + 1], numbers[n + 2])).dot(normal) > 0) continue;
            for (int corner = 0; corner < 4; corner++) {
                int c = n + corner * 3;
                m.transformPosition(p.set(numbers[c], numbers[c + 1], numbers[c + 2]));
                out.addVertex(p.x, p.y, p.z, tint, numbers[n + (corner < 2 ? 15 : 17)], numbers[n + (corner == 0 || corner == 3 ? 16 : 18)],
                        overlay, lightCoords, normal.x, normal.y, normal.z);
            }
        }
    }
}
