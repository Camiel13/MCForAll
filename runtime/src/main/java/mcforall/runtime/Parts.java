package mcforall.runtime;

import it.unimi.dsi.fastutil.ints.Int2ObjectOpenHashMap;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.level.Level;
import net.minecraft.world.phys.AABB;

import java.util.List;
import java.util.Map;
import java.util.WeakHashMap;
import java.util.function.Predicate;

/** The body parts in each world, so that searches and hits find them (see the mixins on Level and ServerLevel). */
public final class Parts {
    private static final Map<Level, Int2ObjectOpenHashMap<BodyPart>> ALL = new WeakHashMap<>();

    private Parts() {}

    static synchronized void add(BodyPart p) {
        ALL.computeIfAbsent(p.level(), l -> new Int2ObjectOpenHashMap<>()).put(p.getId(), p);
    }

    static synchronized void remove(BodyPart p) {
        Int2ObjectOpenHashMap<BodyPart> m = ALL.get(p.level());
        if (m != null) m.remove(p.getId());
    }

    public static synchronized BodyPart get(Level level, int id) {
        Int2ObjectOpenHashMap<BodyPart> m = id < 0 ? ALL.get(level) : null;
        return m == null ? null : m.get(id);
    }

    public static synchronized void collect(Level level, Entity except, AABB box, Predicate<? super Entity> test, List<Entity> out) {
        Int2ObjectOpenHashMap<BodyPart> m = ALL.get(level);
        if (m == null || m.isEmpty()) return;
        for (BodyPart p : m.values()) {
            if (p.parent != except && p.getBoundingBox().intersects(box) && test.test(p)) out.add(p);
        }
    }
}
