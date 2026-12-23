package mcforall.runtime.fx;

import net.minecraft.world.entity.Entity;
import net.minecraft.world.level.BlockGetter;
import net.minecraft.world.phys.Vec3;

import java.util.ArrayList;
import java.util.List;
import java.util.function.Function;

/**
 * The places of an emitter with {@code spots}: marks beside each other on the ground, ahead of the effect. A mark is always as wide as it is high and never turns, because Bedrock can only cut
 * straight pieces out of a picture. So a long or a slanting shape on the ground is a number of round ones.
 */
public final class Spots {
    private static final double STEP = 1;                // blocks between two looks at how high the ground is

    private Spots() {}

    /** Which way ahead is over the ground: where the effect goes, else where who does it looks. */
    public static Vec3 ahead(Vec3 way, Entity source) {
        if (way.horizontalDistance() >= 0.3) return new Vec3(way.x, 0, way.z).normalize();
        return source == null ? new Vec3(0, 0, 1) : Vec3.directionFromRotation(0, source.getYRot());
    }

    /** Where the marks lie. The ground is followed from the effect to each of them, so on a slope they go along. */
    public static List<Vec3> of(BlockGetter level, EffectDefinition.Emitter e, Vec3 at, Vec3 ahead, float scale) {
        return of(e.more().spots(), at, ahead, scale, p -> {
            Surface ground = Surface.under(level, p, 0.1, true);
            return ground == null ? null : ground.floor();
        });
    }

    /** {@code floor}: how high the ground is under a place, or null when there is none. */
    static List<Vec3> of(float[] spots, Vec3 at, Vec3 ahead, float scale, Function<Vec3, Double> floor) {
        List<Vec3> out = new ArrayList<>(spots.length / 2);
        Vec3 right = new Vec3(-ahead.z, 0, ahead.x);
        for (int i = 0; i < spots.length; i += 2) {
            Vec3 way = ahead.scale(spots[i] * scale).add(right.scale(spots[i + 1] * scale));
            int steps = Math.max(1, (int) Math.ceil(way.length() / STEP));
            double y = at.y;
            for (int k = 0; k <= steps; k++) {
                Double here = floor.apply(new Vec3(at.x + way.x * k / steps, y, at.z + way.z * k / steps));
                if (here != null) y = here;
            }
            out.add(new Vec3(at.x + way.x, y, at.z + way.z));
        }
        return out;
    }
}
