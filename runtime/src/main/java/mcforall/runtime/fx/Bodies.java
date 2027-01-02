package mcforall.runtime.fx;

import mcforall.runtime.lab.Guest;
import net.fabricmc.fabric.api.networking.v1.PlayerLookup;
import net.fabricmc.fabric.api.networking.v1.ServerPlayNetworking;
import net.minecraft.core.BlockPos;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.tags.FluidTags;
import net.minecraft.util.Mth;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.MoverType;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.material.FluidState;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.shapes.VoxelShape;
import net.minecraft.world.phys.Vec3;

import org.joml.Quaternionf;

import java.util.ArrayList;
import java.util.IdentityHashMap;
import java.util.Iterator;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.WeakHashMap;

/** Things that fall and bounce: the rules for all of them, and how many a world may have at once. */
public final class Bodies {
    /** Bodies per world, and pieces of rubble, which cost less. One more and the oldest goes. */
    public static final int MOST = 64, MOST_RUBBLE = 160;
    private static final int KNOCKS = 4;                 // sounds of rubble per tick
    private static final double REST = 0.06;             // blocks per tick: a slower bounce is none

    private static final Map<ServerLevel, List<Entity>> LIVE = new WeakHashMap<>(), PIECES = new WeakHashMap<>();
    private static final Map<ServerLevel, long[]> KNOCKED = new WeakHashMap<>();
    private static final Map<ServerLevel, Set<Mover>> MOVING = new WeakHashMap<>(), BEFORE = new WeakHashMap<>();
    private static final double STREAM = 2.2, LAVA = 3;     // blocks per second, and as heavy as so much water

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

    /** Something with a body, which joins in with the others in every tick that it is there. */
    public interface Mover {
        RigidBody rigid();

        /** All of them moved. */
        void moved(ServerLevel level);

        /** Whether it lay still before this tick as well. */
        boolean still();

        /** What players see of it. */
        Entity shown();
    }

    /** It moves at the end of this tick, together with whatever it touches. */
    public static void join(ServerLevel level, Mover m) {
        MOVING.computeIfAbsent(level, l -> new LinkedHashSet<>()).add(m);
    }

    static void tick(ServerLevel level) {
        List<Entity> live = LIVE.get(level);
        if (live != null && level.getGameTime() % 20 == 0) live.removeIf(Entity::isRemoved);
        Set<Mover> now = MOVING.remove(level), before = now == null ? BEFORE.remove(level) : BEFORE.put(level, now);
        if (before != null) for (Mover m : before) if (now == null || !now.contains(m)) m.rigid().wake();       // what lay on it falls
        if (now == null) return;
        Solver.tick(now.stream().map(Mover::rigid).toList(), 0.05, world(level));
        List<Mover> awake = now.stream().filter(m -> !m.rigid().asleep() || !m.still()).toList();
        now.forEach(m -> m.moved(level));
        tell(awake);
    }

    /** Where all that moved in this tick is now, to everybody who sees it. */
    private static void tell(List<Mover> moved) {
        Map<ServerPlayer, List<PlacesPayload.Place>> out = new IdentityHashMap<>();
        for (Mover m : moved) {
            Entity e = m.shown();
            if (e == null || e.isRemoved()) continue;
            PlacesPayload.Place place = new PlacesPayload.Place(e.getId(), e.position(), new Quaternionf(m.rigid().turn), m.rigid().asleep());
            for (ServerPlayer p : PlayerLookup.tracking(e)) out.computeIfAbsent(p, k -> new ArrayList<>()).add(place);
        }
        out.forEach((p, places) -> {
            if (Guest.hears(p, PlacesPayload.TYPE)) ServerPlayNetworking.send(p, new PlacesPayload(places));
        });
    }

    /** The blocks and the water of a world, for whatever moves in it. */
    public static Solver.World world(ServerLevel level) {
        return new Solver.World() {
            @Override
            public List<AABB> solid(AABB area) {
                List<AABB> out = new ArrayList<>();
                for (VoxelShape s : level.getBlockCollisions(null, area)) out.addAll(s.toAabbs());
                return out;
            }

            @Override
            public Solver.Fluid fluid(double x, double low, double high, double z) {
                Solver.Fluid found = null;
                for (int y = Mth.floor(low); y <= Mth.floor(high); y++) {
                    BlockPos pos = new BlockPos(Mth.floor(x), y, Mth.floor(z));
                    FluidState f = level.getFluidState(pos);
                    if (f.isEmpty()) {
                        if (found != null) return found;
                        continue;
                    }
                    Vec3 stream = f.getFlow(level, pos).scale(STREAM);
                    found = new Solver.Fluid(y + f.getHeight(level, pos), f.is(FluidTags.LAVA) ? LAVA : 1, stream.x, stream.z);
                }
                return found == null || found.top() < Mth.floor(high) + 0.95 ? found : new Solver.Fluid(1e6, found.density(), found.streamX(), found.streamZ());
            }

            @Override
            public Solver.Ground ground(double x, double y, double z) {
                BlockState s = level.getBlockState(BlockPos.containing(x, y, z));
                return s.isAir() ? Solver.Ground.PLAIN : new Solver.Ground(Math.clamp((1 - s.getBlock().getFriction()) / 0.4, 0.03, 1), s.is(Blocks.SLIME_BLOCK) ? 0.8 : 0);
            }
        };
    }

    /** Every piece of rubble that is still there. */
    static List<Rubble> pieces(ServerLevel level) {
        return PIECES.getOrDefault(level, List.of()).stream().filter(e -> !e.isRemoved()).map(Rubble.class::cast).toList();
    }

    /** Whether one more piece or body may be heard in this tick. */
    public static boolean mayKnock(ServerLevel level) {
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
