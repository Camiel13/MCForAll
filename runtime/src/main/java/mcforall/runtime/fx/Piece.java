package mcforall.runtime.fx;

import net.minecraft.world.phys.Vec3;

import java.util.ArrayList;
import java.util.List;

/** One piece of a line of an effect, in the world: its middle, the way it goes and its length in blocks. */
public record Piece(Vec3 at, Vec3 way, float length) {
    /**
     * {@code seed}: which of its lines. {@code forward}: the way of the effect, which a line only follows when it was made to. {@code reach}: how far it then goes, or 0 for as
     * far as it was drawn. It gets longer and not thicker.
     */
    public static List<Piece> of(EffectDefinition.Emitter e, int seed, Vec3 at, Vec3 forward, float scale, float reach) {
        float[] line = e.paths()[Math.floorMod(seed, e.paths().length)];
        List<Piece> out = new ArrayList<>(line.length / EffectDefinition.PIECE);
        float along = e.more().along();
        double longer = along > 0 && reach > 0 ? reach / along : 1;
        Vec3 side = side(forward), up = forward.cross(side);
        for (int i = 0; i < line.length; i += EffectDefinition.PIECE) {
            Vec3 place = new Vec3(line[i], line[i + 1], line[i + 2]), way = new Vec3(line[i + 3], line[i + 4], line[i + 5]);
            float length = scale * line[i + 6];
            if (along > 0) {
                place = side.scale(place.x).add(up.scale(place.y)).add(forward.scale(place.z * longer));
                way = side.scale(way.x).add(up.scale(way.y)).add(forward.scale(way.z * longer));
                length *= (float) way.length();
                way = way.normalize();
            }
            out.add(new Piece(at.add(place.scale(scale)), way, length));
        }
        return out;
    }

    /** To the left of somebody who looks that way. */
    public static Vec3 side(Vec3 forward) {
        Vec3 side = new Vec3(0, 1, 0).cross(forward);
        return side.lengthSqr() < 1e-6 ? new Vec3(1, 0, 0) : side.normalize();
    }
}
