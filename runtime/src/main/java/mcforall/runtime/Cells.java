package mcforall.runtime;

import it.unimi.dsi.fastutil.longs.Long2ObjectOpenHashMap;
import net.minecraft.util.Mth;

import java.util.ArrayList;
import java.util.List;
import java.util.function.Consumer;

/**
 * Things in a world, sorted by the square of 4 by 4 blocks that their middle is in. Whoever looks for what is near one place then passes by the few that can be there, and not all of them: the game does that
 * dozens of times per tick for every creature.
 */
final class Cells<T extends Cells.Member> {
    private static final int SHIFT = 2;

    /** Something that can be in there. It remembers where it is. */
    abstract static class Place {
        private long cell;
        private int at = -1;                               // the number in the list of that square, or -1
    }

    interface Member {
        Place place();
    }

    private final Long2ObjectOpenHashMap<List<T>> cells = new Long2ObjectOpenHashMap<>();
    private double widest;                                 // half of the widest that was ever in there
    private int size;

    int size() {
        return size;
    }

    /** It is here now, or for the first time. {@code half}: half of how wide it is. */
    void put(T one, double x, double z, double half) {
        if (half > widest) widest = half;
        Place p = one.place();
        long cell = cell(Mth.floor(x) >> SHIFT, Mth.floor(z) >> SHIFT);
        if (p.at >= 0 && p.cell == cell) return;
        if (p.at >= 0) take(one);
        List<T> all = cells.computeIfAbsent(cell, c -> new ArrayList<>(4));
        p.cell = cell;
        p.at = all.size();
        all.add(one);
        size++;
    }

    void remove(T one) {
        if (one.place().at < 0) return;
        take(one);
        if (size == 0) widest = 0;
    }

    private void take(T one) {
        Place p = one.place();
        List<T> all = cells.get(p.cell);
        T last = all.removeLast();                         // that one comes in its place
        if (last != one) {
            all.set(p.at, last);
            last.place().at = p.at;
        }
        if (all.isEmpty()) cells.remove(p.cell);
        p.at = -1;
        size--;
    }

    /** Everything that can touch this rectangle, and some more that is close to it. */
    void near(double x0, double z0, double x1, double z1, Consumer<T> to) {
        if (size == 0) return;
        long fromX = Mth.lfloor(x0 - widest) >> SHIFT, toX = Mth.lfloor(x1 + widest) >> SHIFT, fromZ = Mth.lfloor(z0 - widest) >> SHIFT, toZ = Mth.lfloor(z1 + widest) >> SHIFT;
        if ((double) (toX - fromX + 1) * (toZ - fromZ + 1) >= cells.size()) {
            for (List<T> all : cells.values()) for (int i = 0; i < all.size(); i++) to.accept(all.get(i));
            return;
        }
        for (long x = fromX; x <= toX; x++) {
            for (long z = fromZ; z <= toZ; z++) {
                List<T> all = cells.get(cell((int) x, (int) z));
                if (all != null) for (int i = 0; i < all.size(); i++) to.accept(all.get(i));
            }
        }
    }

    private static long cell(int x, int z) {
        return (long) x << 32 | z & 0xffffffffL;
    }
}
