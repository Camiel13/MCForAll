package mcforall.runtime;

import it.unimi.dsi.fastutil.ints.Int2ObjectOpenHashMap;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.level.Level;
import net.minecraft.world.phys.AABB;

import java.util.List;
import java.util.function.Predicate;

/** The body parts in one world, so that searches and hits find them. The world itself keeps them, see the mixins on Level and ServerLevel: only its own thread comes there. */
public final class Parts {
    /** What every {@link Level} is. */
    public interface World {
        /** Null while there are none. */
        Parts mcforall$parts();

        void mcforall$parts(Parts parts);
    }

    private final Int2ObjectOpenHashMap<BodyPart> all = new Int2ObjectOpenHashMap<>();
    private final Cells<BodyPart> cells = new Cells<>();

    private Parts() {}

    static void add(BodyPart p) {
        World world = (World) p.level();
        if (world.mcforall$parts() == null) world.mcforall$parts(new Parts());
        world.mcforall$parts().all.put(p.getId(), p);
        moved(p);
    }

    /** It is somewhere else, or as large as it was not before. */
    static void moved(BodyPart p) {
        Parts in = ((World) p.level()).mcforall$parts();
        if (in != null) in.cells.put(p, p.getX(), p.getZ(), p.getBbWidth() / 2);
    }

    static void remove(BodyPart p) {
        Parts in = ((World) p.level()).mcforall$parts();
        if (in == null) return;
        in.all.remove(p.getId(), p);
        in.cells.remove(p);
    }

    public static BodyPart get(Level level, int id) {
        Parts in = id < 0 ? ((World) level).mcforall$parts() : null;
        return in == null ? null : in.all.get(id);
    }

    public static void collect(Level level, Entity except, AABB box, Predicate<? super Entity> test, List<Entity> out) {
        Parts in = ((World) level).mcforall$parts();
        if (in == null || in.cells.size() == 0) return;
        in.cells.near(box.minX, box.minZ, box.maxX, box.maxZ, p -> {
            if (p.parent != except && p.getBoundingBox().intersects(box) && test.test(p)) out.add(p);
        });
    }
}
