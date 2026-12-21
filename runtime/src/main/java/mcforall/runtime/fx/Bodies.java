package mcforall.runtime.fx;

import mcforall.runtime.CarriedMob;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.MoverType;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.shapes.VoxelShape;
import net.minecraft.world.phys.Vec3;

import java.util.ArrayList;
import java.util.Iterator;
import java.util.List;
import java.util.Map;
import java.util.WeakHashMap;

/** Things that fall and bounce: the rules for all of them, and how many a world may have at once. */
public final class Bodies {
    /** Bodies per world, and pieces of rubble, which cost less. One more and the oldest goes. */
    public static final int MOST = 64, MOST_RUBBLE = 160;
    private static final int KNOCKS = 4;                 // sounds of rubble per tick
    private static final double REST = 0.06;             // blocks per tick: a slower bounce is none

    private static final Map<ServerLevel, List<Entity>> LIVE = new WeakHashMap<>(), PIECES = new WeakHashMap<>();
    private static final Map<ServerLevel, long[]> KNOCKED = new WeakHashMap<>();

    /** What one step did. {@code speed}: blocks per tick with which it hit something, 0 when it hit nothing. */
    public record Step(double speed, boolean ground) {}

    private Bodies() {}

    /** Count this one, and take the oldest away when there are too many. */
    public static void add(ServerLevel level, Entity body) {
        boolean piece = body instanceof Rubble;
        List<Entity> live = (piece ? PIECES : LIVE).computeIfAbsent(level, l -> new ArrayList<>());
        if (live.contains(body)) return;
        live.removeIf(Entity::isRemoved);
        while (live.size() >= (piece ? MOST_RUBBLE : MOST)) live.removeFirst().discard();
        live.add(body);
    }

    static void tick(ServerLevel level) {
        List<Entity> live = LIVE.get(level);
        if (live == null || live.isEmpty()) return;
        if (level.getGameTime() % 20 == 0) live.removeIf(Entity::isRemoved);
        // Those with a body of their own push each other
        List<RigidBody> free = new ArrayList<>();
        for (Entity e : live) if (e.isAlive() && e instanceof CarriedMob m && m.body() != null && m.body().rigid() != null) free.add(m.body().rigid());
        for (int i = 0; i < free.size(); i++) for (int k = i + 1; k < free.size(); k++) RigidBody.collide(free.get(i), free.get(k));
    }

    /** The solid boxes of the blocks in an area. */
    public static List<AABB> solid(ServerLevel level, Entity e, AABB area) {
        List<AABB> out = new ArrayList<>();
        for (VoxelShape s : level.getBlockCollisions(e, area)) out.addAll(s.toAabbs());
        return out;
    }

    /** Whether one more piece may be heard in this tick. */
    static boolean mayKnock(ServerLevel level) {
        long[] k = KNOCKED.computeIfAbsent(level, l -> new long[2]);
        if (k[0] != level.getGameTime()) {
            k[0] = level.getGameTime();
            k[1] = 0;
        }
        return ++k[1] <= KNOCKS;
    }

    public static int count(ServerLevel level) {
        return count(LIVE.get(level));
    }

    public static int rubble(ServerLevel level) {
        return count(PIECES.get(level));
    }

    private static int count(List<Entity> live) {
        if (live == null) return 0;
        int n = 0;
        for (Iterator<Entity> i = live.iterator(); i.hasNext(); ) if (!i.next().isRemoved()) n++;
        return n;
    }

    /**
     * One tick: gravity, moving, and bouncing off whatever is in the way. {@code gravity}: blocks per tick per tick.
     * {@code bounce}: share of the speed that is left. {@code friction}: 0 slides on, 1 stops at the first touch.
     */
    public static Step step(Entity e, double gravity, double bounce, double friction, double drag) {
        Vec3 v = e.getDeltaMovement().add(0, -gravity, 0), from = e.position();
        e.move(MoverType.SELF, v);
        Vec3 done = e.position().subtract(from);
        boolean x = Math.abs(done.x - v.x) > 1e-5, y = Math.abs(done.y - v.y) > 1e-5, z = Math.abs(done.z - v.z) > 1e-5;
        boolean ground = y && v.y < 0;
        double hit = Math.sqrt((x ? v.x * v.x : 0) + (y ? v.y * v.y : 0) + (z ? v.z * v.z : 0));
        double vx = x ? -v.x * bounce : v.x, vy = y ? -v.y * bounce : v.y, vz = z ? -v.z * bounce : v.z;
        if (ground) {
            if (vy < Math.max(REST, gravity * 2)) vy = 0;
            double slow = Math.pow(1 - friction, vy > 0 ? 0.5 : 0.2);
            vx *= slow;
            vz *= slow;
            if (vy == 0 && vx * vx + vz * vz < 2.5e-5) vx = vz = 0;
        }
        e.setDeltaMovement(new Vec3(vx, vy, vz).scale(drag));
        return new Step(hit, ground);
    }
}
