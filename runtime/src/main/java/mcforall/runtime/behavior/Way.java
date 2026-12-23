package mcforall.runtime.behavior;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.PriorityQueue;

/** Finds a way through open cells, in every direction. For what swims: the game itself only finds ways for creatures of its own size and speed. */
final class Way {
    /** Whether it fits in this cell. */
    interface Open {
        boolean at(int x, int y, int z);
    }

    record Cell(int x, int y, int z) {
        double to(Cell o) {
            int dx = x - o.x, dy = y - o.y, dz = z - o.z;
            return Math.sqrt(dx * dx + dy * dy + dz * dz);
        }
    }

    private record Seen(Cell cell, Cell from, double cost, double guess, int order) {}

    private Way() {}

    /**
     * The cells from the one after {@code from} up to {@code to}, or up to the nearest one that can be reached. {@code level}: only sideways. It looks at no more than
     * {@code most} cells. Empty when it is already as near as it can come.
     */
    static List<Cell> find(Cell from, Cell to, Open open, boolean level, int most) {
        PriorityQueue<Seen> next = new PriorityQueue<>((a, b) -> a.guess != b.guess ? Double.compare(a.guess, b.guess) : Integer.compare(b.order, a.order));
        Map<Cell, Seen> done = new HashMap<>();
        Map<Cell, Boolean> known = new HashMap<>();
        Map<Cell, Double> best = new HashMap<>();
        int order = 0;
        next.add(new Seen(from, null, 0, from.to(to), order++));
        best.put(from, 0.0);
        Cell nearest = from;
        while (!next.isEmpty() && done.size() < most) {
            Seen s = next.poll();
            if (done.containsKey(s.cell)) continue;
            done.put(s.cell, s);
            if (s.cell.to(to) < nearest.to(to)) nearest = s.cell;
            if (s.cell.equals(to)) break;
            for (int dx = -1; dx <= 1; dx++) for (int dy = level ? 0 : -1; dy <= (level ? 0 : 1); dy++) for (int dz = -1; dz <= 1; dz++) {
                if (dx == 0 && dy == 0 && dz == 0) continue;
                Cell c = new Cell(s.cell.x + dx, s.cell.y + dy, s.cell.z + dz);
                double cost = s.cost + s.cell.to(c);
                if (done.containsKey(c) || cost >= best.getOrDefault(c, Double.MAX_VALUE) || !free(known, open, c)) continue;
                // Not through the corner between two blocks
                if (dx != 0 && !free(known, open, new Cell(s.cell.x + dx, s.cell.y, s.cell.z)) || dy != 0 && !free(known, open, new Cell(s.cell.x, s.cell.y + dy, s.cell.z))
                        || dz != 0 && !free(known, open, new Cell(s.cell.x, s.cell.y, s.cell.z + dz))) continue;
                best.put(c, cost);
                next.add(new Seen(c, s.cell, cost, cost + c.to(to), order++));
            }
        }
        Deque<Cell> way = new ArrayDeque<>();
        for (Cell c = nearest; c != null && !c.equals(from); c = done.get(c).from) way.addFirst(c);
        return new ArrayList<>(way);
    }

    private static boolean free(Map<Cell, Boolean> known, Open open, Cell c) {
        return known.computeIfAbsent(c, k -> open.at(k.x, k.y, k.z));
    }
}
