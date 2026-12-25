package mcforall.runtime.lab;

import mcforall.runtime.CarriedMob;
import mcforall.runtime.McForAll;
import mcforall.runtime.rig.Pose;
import mcforall.runtime.rig.Rig;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.util.Mth;
import net.minecraft.world.phys.Vec3;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Locale;

/**
 * For the test lab: writes for every picture that this client draws of one kind of creature where its body and the ends of its limbs are. That is what a player sees move. The server only
 * knows ticks, and cannot tell whether something jerks between them. It writes as long as there is a file with the name of that kind.
 */
public final class Frames {
    private static Path asked;
    private static String kind;
    private static StringBuilder lines = new StringBuilder();

    private Frames() {}

    /** Every tick of the client: is somebody asking? */
    public static void look(Path file) {
        asked = file;
        String now = null;
        try {
            if (Files.isRegularFile(file)) now = Files.readString(file).trim();
            if (!lines.isEmpty()) {
                Files.writeString(file.resolveSibling(file.getFileName() + ".jsonl"), lines, java.nio.file.StandardOpenOption.CREATE, java.nio.file.StandardOpenOption.APPEND);
                lines = new StringBuilder();
            }
        } catch (IOException e) {
            McForAll.LOGGER.warn("[MCForAll] lab frames: {}", e.toString());
        }
        kind = now;
    }

    public static void drawn(CarriedMob mob, float partialTick, Pose pose) {
        if (kind == null || asked == null || !kind.equals(BuiltInRegistries.ENTITY_TYPE.getKey(mob.getType()).toString())) return;
        Vec3 at = mob.getPosition(partialTick);
        float yaw = Mth.rotLerp(partialTick, mob.yBodyRotO, mob.yBodyRot);
        lines.append(String.format(Locale.ROOT, "[%d,%d,%.4f,%.4f,%.4f,%.4f,%.3f", mob.getId(), mob.tickCount, partialTick, at.x, at.y, at.z, yaw));
        java.util.List<Rig.Bone> bones = mob.definition().rig().bones;
        boolean[] carries = new boolean[bones.size()];
        for (Rig.Bone b : bones) if (b.parent() >= 0) carries[b.parent()] = true;
        for (int i = 0; i < carries.length; i++) {
            if (carries[i]) continue;
            Vec3 p = pose.point(i, bones.get(i).px() + 5, bones.get(i).py() + 6, bones.get(i).pz() + 7);   // beside its joint, so that a turn of that bone alone shows as well
            lines.append(String.format(Locale.ROOT, ",[%.4f,%.4f,%.4f]", p.x, p.y, p.z));
        }
        lines.append("]\n");
    }
}
