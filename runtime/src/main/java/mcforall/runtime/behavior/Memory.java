package mcforall.runtime.behavior;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.function.Predicate;
import java.util.function.ToIntFunction;

/** Whole numbers that a creature remembers by name: of itself, and of every player ("player.visits"). They start at 0. */
public final class Memory {
    private static final Logger LOGGER = LoggerFactory.getLogger("mcforall");   // its own, so that it can be tested without the game
    private static final String OF_PLAYER = "player.";
    private static final int PLAYERS = 1000;               // the one that it met first is forgotten first
    private static final Map<String, List<Part>> KNOWN = new ConcurrentHashMap<>();

    private final Map<String, Integer> own = new TreeMap<>();
    private final Map<UUID, Map<String, Integer>> players = new LinkedHashMap<>();

    /** One part of a condition: a flag, or a number that is compared. {@code how}: "", or one of >= <= == != > <. */
    private record Part(String name, String how, int with, boolean not) {}

    /** Those of itself, by name. */
    public Map<String, Integer> own() {
        return Map.copyOf(own);
    }

    /** Whether a condition holds, such as "angry", "!angry", "fed>=3", or some of those with "&" in between. Null is always. */
    public boolean holds(String when, Predicate<String> flags, UUID player) {
        return holds(when, flags, name -> get(name, player));
    }

    /** The same with numbers from elsewhere. */
    public static boolean holds(String when, Predicate<String> flags, ToIntFunction<String> numbers) {
        if (when == null) return true;
        for (Part p : KNOWN.computeIfAbsent(when, Memory::parse)) {
            boolean yes = p.how.isEmpty() ? flags.test(p.name) : compare(numbers.applyAsInt(p.name), p.how, p.with);
            if (yes == p.not) return false;
        }
        return true;
    }

    private static List<Part> parse(String when) {
        return java.util.Arrays.stream(when.split("&")).map(String::trim).map(s -> {
            for (String how : new String[]{">=", "<=", "==", "!=", ">", "<"}) {
                int i = s.indexOf(how);
                if (i > 0) return new Part(s.substring(0, i).trim(), how, Integer.parseInt(s.substring(i + how.length()).trim()), false);
            }
            return s.startsWith("!") ? new Part(s.substring(1), "", 0, true) : new Part(s, "", 0, false);
        }).toList();
    }

    private static boolean compare(int a, String how, int b) {
        return switch (how) {
            case ">=" -> a >= b;
            case "<=" -> a <= b;
            case "==" -> a == b;
            case "!=" -> a != b;
            case ">" -> a > b;
            default -> a < b;
        };
    }

    /** What it remembers. A number of a player is 0 when there is no player. */
    public int get(String name, UUID player) {
        if (!name.startsWith(OF_PLAYER)) return own.getOrDefault(name, 0);
        Map<String, Integer> of = player == null ? null : players.get(player);
        return of == null ? 0 : of.getOrDefault(name.substring(OF_PLAYER.length()), 0);
    }

    public void set(String name, int value, UUID player) {
        if (!name.startsWith(OF_PLAYER)) {
            put(own, name, value);
        } else if (player != null) {
            Map<String, Integer> of = players.computeIfAbsent(player, u -> new TreeMap<>());
            put(of, name.substring(OF_PLAYER.length()), value);
            if (of.isEmpty()) players.remove(player);
            else if (players.size() > PLAYERS) players.remove(players.keySet().iterator().next());
        }
    }

    public void add(String name, int more, UUID player) {
        set(name, (int) Math.clamp((long) get(name, player) + more, -1_000_000_000L, 1_000_000_000L), player);
    }

    private static void put(Map<String, Integer> to, String name, int value) {
        if (value == 0) to.remove(name);
        else to.put(name, value);
    }

    /** Forget all other numbers. */
    public void only(Set<String> names) {
        own.keySet().retainAll(names);
        for (Map<String, Integer> of : players.values()) of.keySet().removeIf(n -> !names.contains(OF_PLAYER + n));
        players.values().removeIf(Map::isEmpty);
    }

    /** All of it as one line of text, empty when it remembers nothing. */
    public String write() {
        StringBuilder out = new StringBuilder(write(own));
        players.forEach((who, of) -> out.append(';').append(who).append(',').append(write(of)));
        return out.toString();
    }

    private static String write(Map<String, Integer> numbers) {
        return String.join(",", numbers.entrySet().stream().map(e -> e.getKey() + "=" + e.getValue()).toList());
    }

    public void read(String text) {
        own.clear();
        players.clear();
        String[] parts = text.split(";");
        for (int i = 0; i < parts.length; i++) {
            Map<String, Integer> to = own;
            for (String s : parts[i].split(",")) {
                int is = s.indexOf('=');
                try {
                    if (is > 0) put(to, s.substring(0, is), Integer.parseInt(s.substring(is + 1)));
                    else if (i > 0) to = players.computeIfAbsent(UUID.fromString(s), u -> new TreeMap<>());
                } catch (IllegalArgumentException e) {
                    LOGGER.warn("[MCForAll] Ignoring what a creature remembers: '{}'", s);
                }
            }
        }
    }
}
