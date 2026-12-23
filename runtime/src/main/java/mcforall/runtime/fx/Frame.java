package mcforall.runtime.fx;

import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;

import java.util.List;

/**
 * Which way "up" is for a picture that lies on something: away from the floor, a wall or a ceiling. In the space of a frame the thing that it lies on is always a floor, so whoever lays a picture only
 * has to know floors. {@code nx, ny, nz}: away from the surface, one of the six directions of blocks. The top of a picture on a wall is up, and on a floor or a ceiling it is north.
 */
public record Frame(int nx, int ny, int nz) {
    public static final Frame FLOOR = new Frame(0, 1, 0);
    static final List<Frame> ALL = List.of(FLOOR, new Frame(1, 0, 0), new Frame(-1, 0, 0), new Frame(0, 0, 1), new Frame(0, 0, -1), new Frame(0, -1, 0));

    public boolean floor() {
        return ny == 1;
    }

    /** From here to the world. The third axis is down on a wall, and south else; the first one is square to both. */
    public Vec3 out(double x, double y, double z) {
        return ny != 0 ? new Vec3(ny * x, ny * y, z) : new Vec3(nz * x + nx * y, -z, -nx * x + nz * y);
    }

    /** From the world to here. */
    public Vec3 in(Vec3 v) {
        return ny != 0 ? new Vec3(ny * v.x, ny * v.y, v.z) : new Vec3(nz * v.x - nx * v.z, nx * v.x + nz * v.z, -v.y);
    }

    public AABB out(AABB b) {
        return new AABB(out(b.minX, b.minY, b.minZ), out(b.maxX, b.maxY, b.maxZ));
    }

    AABB in(AABB b) {
        return new AABB(in(b.getMinPosition()), in(b.getMaxPosition()));
    }

    /** The axis of the world, 0 to 2, that an axis of this frame lies along. */
    public int axis(int own) {
        Vec3 v = own == 0 ? out(1, 0, 0) : own == 1 ? out(0, 1, 0) : out(0, 0, 1);
        return v.x != 0 ? 0 : v.y != 0 ? 1 : 2;
    }
}
