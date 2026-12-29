package mcforall.runtime.behavior;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import net.minecraft.world.phys.Vec3;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.List;
import java.util.Map;
import java.util.Objects;

/**
 * Runs what somebody wrote for a creature in Python, see {@code mcforall/behavior/program.py}: a small machine with a stack, that can stop anywhere and go on later. Values are numbers (always
 * {@link Double}), texts, {@link Boolean}, null, places ({@link Vec3}), lists, and whatever the {@link World} gives. It counts as Python does.
 */
public final class Script {
    private static final int MOST = 50_000;                // steps in one go: more is a loop without an end
    private static final int DEEP = 32;                    // functions inside each other
    private static final int LONG = 4096;                  // things in a list
    private static final Object UNSET = new Object();

    /** What it can ask and do of what is outside. */
    public interface World {
        Object me();

        Object get(Object of, String name);

        Object call(String name, Object[] with);

        void act(int which, Object who);

        void enemy(Object who);
    }

    /** Something went wrong in what somebody wrote. */
    public static final class Mistake extends RuntimeException {
        public Mistake(String cause) {
            super(cause, null, false, false);
        }
    }

    private enum Op { CONST, LOAD, STORE, RECALL, KEEP, ENEMY, ME, GET, ITEM, LIST, APPEND, EXTEND, UNPACK, TEXT, BINARY, COMPARE, NOT, MINUS, JUMP, UNLESS, AND, OR, ITER, NEXT, POP, DUP, CALL, PLAIN, DO, ACT, WAIT, RETURN }

    /** {@code a}, {@code b}: numbers with the step; {@code what}: a value or a name. */
    private record Step(Op op, int a, int b, Object what) {}

    private record Function(String name, String file, int slots, Step[] code, int[] lines) {}

    private static final class Frame {
        final Function f;
        final Object[] slots;
        final Deque<Object> stack = new ArrayDeque<>();
        int at;

        Frame(Function f) {
            this.f = f;
            slots = new Object[f.slots];
            java.util.Arrays.fill(slots, UNSET);
        }
    }

    private static final class Going {
        final List<?> all;
        int next;

        Going(List<?> all) {
            this.all = all;
        }
    }

    // A deque holds no null
    private static final Object NONE = new Object();

    private final Function[] functions;
    private final Map<String, Object> memory;
    private final World world;
    private final Deque<Frame> frames = new ArrayDeque<>();

    public Script(JsonArray functions, Map<String, Object> memory, World world) {
        this.functions = new Function[functions.size()];
        for (int i = 0; i < functions.size(); i++) this.functions[i] = read(functions.get(i).getAsJsonObject());
        this.memory = memory;
        this.world = world;
    }

    private static Function read(JsonObject o) {
        JsonArray code = o.getAsJsonArray("code"), lines = o.getAsJsonArray("lines");
        Step[] steps = new Step[code.size()];
        int[] at = new int[steps.length];
        for (int i = 0; i < steps.length; i++) {
            JsonArray s = code.get(i).getAsJsonArray();
            Op op = Op.valueOf(s.get(0).getAsString().toUpperCase(java.util.Locale.ROOT));
            Object what = null;
            int a = 0, b = 0;
            if (op == Op.CONST) what = value(s.get(1));
            else for (int k = 1; k < s.size(); k++) {
                if (s.get(k).getAsJsonPrimitive().isString()) what = s.get(k).getAsString().intern();
                else if (k == 1) a = s.get(k).getAsInt();
                else b = s.get(k).getAsInt();
            }
            if (op == Op.DO || op == Op.PLAIN) a = b;
            steps[i] = new Step(op, a, b, what);
            at[i] = lines.get(i).getAsInt();
        }
        return new Function(o.get("name").getAsString(), o.get("file").getAsString(), o.get("slots").getAsInt(), steps, at);
    }

    /** A value of Python as it is in JSON. */
    public static Object value(JsonElement e) {
        if (e == null || e.isJsonNull()) return null;
        if (e.isJsonArray()) {
            List<Object> out = new ArrayList<>();
            for (JsonElement x : e.getAsJsonArray()) out.add(value(x));
            return out;
        }
        if (e.isJsonObject()) return null;
        if (e.getAsJsonPrimitive().isBoolean()) return e.getAsBoolean();
        return e.getAsJsonPrimitive().isNumber() ? (Object) e.getAsDouble() : e.getAsString();
    }

    /** Forget where it was: it begins again. */
    public void restart() {
        frames.clear();
    }

    /** Whether it is waiting somewhere in the middle. */
    public boolean waiting() {
        return !frames.isEmpty();
    }

    /** Where it is, for whoever has to look at it: "content/wolf.py line 12". */
    public String where() {
        Frame f = frames.peek();
        return f == null ? "" : f.f.file + " line " + f.f.lines[Math.clamp(f.at - 1, 0, f.f.lines.length - 1)];
    }

    /** Goes on until it waits or ends. Returns the seconds to wait, or -1 when it came to its end. A {@link Mistake} leaves it where it went wrong; then {@link #restart}. */
    public double run() {
        if (frames.isEmpty()) {
            Frame f = new Frame(functions[0]);
            f.slots[0] = world.me();
            frames.push(f);
        }
        for (int steps = 0; ; steps++) {
            if (steps > MOST) throw new Mistake("it never comes to an end: a loop needs a yield in it, or a moment to stop");
            Frame f = frames.peek();
            Step s = f.f.code[f.at++];
            switch (s.op) {
                case CONST -> push(f, s.what);
                case LOAD -> {
                    Object v = f.slots[s.a];
                    if (v == UNSET) throw new Mistake("a name is used here before it has a value");
                    push(f, v);
                }
                case STORE -> f.slots[s.a] = pop(f);
                case RECALL -> push(f, memory.get((String) s.what));
                case KEEP -> memory.put((String) s.what, pop(f));
                case ENEMY -> world.enemy(pop(f));
                case ME -> push(f, world.me());
                case GET -> push(f, get(pop(f), (String) s.what));
                case ITEM -> {
                    Object i = pop(f), of = pop(f);
                    push(f, item(of, i));
                }
                case LIST -> push(f, new ArrayList<>());
                case APPEND, EXTEND -> {
                    Object v = pop(f);
                    List<Object> to = null;
                    int k = 1;
                    for (Object o : f.stack) if (k++ == s.a) to = own(o);
                    if (s.op == Op.APPEND) to.add(v);
                    else to.addAll(list(v));
                    if (to.size() > LONG) throw new Mistake("a list of more than " + LONG + " things");
                }
                case UNPACK -> {
                    List<?> all = list(pop(f));
                    if (all.size() != s.a) throw new Mistake("here are " + s.a + " names for " + all.size() + " values");
                    for (int i = all.size() - 1; i >= 0; i--) push(f, all.get(i));
                }
                case TEXT -> {
                    StringBuilder out = new StringBuilder();
                    Object[] all = many(f, s.a);
                    for (Object o : all) out.append(text(o));
                    push(f, out.toString());
                }
                case BINARY -> {
                    Object b = pop(f), a = pop(f);
                    push(f, binary((String) s.what, a, b));
                }
                case COMPARE -> {
                    Object b = pop(f), a = pop(f);
                    push(f, compare((String) s.what, a, b));
                }
                case NOT -> push(f, !yes(pop(f)));
                case MINUS -> {
                    Object v = pop(f);
                    push(f, v instanceof Vec3 p ? p.scale(-1) : (Object) (0 - number(v)));
                }
                case JUMP -> f.at = s.a;
                case UNLESS -> {
                    if (!yes(pop(f))) f.at = s.a;
                }
                case AND, OR -> {
                    Object v = f.stack.peek() == NONE ? null : f.stack.peek();
                    if (yes(v) == (s.op == Op.OR)) f.at = s.a;
                    else f.stack.pop();
                }
                case ITER -> f.stack.push(new Going(list(pop(f))));
                case NEXT -> {
                    Going g = (Going) f.stack.peek();
                    if (g.next < g.all.size()) {
                        push(f, g.all.get(g.next++));
                    } else {
                        f.stack.pop();
                        f.at = s.a;
                    }
                }
                case POP -> f.stack.pop();
                case DUP -> f.stack.push(f.stack.peek());
                case CALL -> {
                    if (frames.size() >= DEEP) throw new Mistake("functions that call each other more than " + DEEP + " deep");
                    Frame to = new Frame(functions[s.a]);
                    Object[] with = many(f, s.b);
                    System.arraycopy(with, 0, to.slots, 0, with.length);
                    frames.push(to);
                }
                case PLAIN -> push(f, plain((String) s.what, many(f, s.a)));
                case DO -> push(f, world.call((String) s.what, many(f, s.a)));
                case ACT -> {
                    world.act(s.a, pop(f));
                    push(f, null);
                }
                case WAIT -> {
                    return Math.clamp(number(pop(f)), 0, 3600);
                }
                case RETURN -> {
                    Object v = pop(f);
                    frames.pop();
                    if (frames.isEmpty()) return -1;
                    push(frames.peek(), v);
                }
            }
        }
    }

    // ---- values ----

    private static void push(Frame f, Object v) {
        f.stack.push(v == null ? NONE : v);
    }

    private static Object pop(Frame f) {
        Object v = f.stack.pop();
        return v == NONE ? null : v;
    }

    private static Object[] many(Frame f, int n) {
        Object[] out = new Object[n];
        for (int i = n - 1; i >= 0; i--) out[i] = pop(f);
        return out;
    }

    @SuppressWarnings("unchecked")
    private static List<Object> own(Object o) {
        return (List<Object>) o;
    }

    public static boolean yes(Object v) {
        return switch (v) {
            case null -> false;
            case Boolean b -> b;
            case Double d -> d != 0;
            case String s -> !s.isEmpty();
            case List<?> l -> !l.isEmpty();
            default -> true;
        };
    }

    public static double number(Object v) {
        if (v instanceof Double d) return d;
        if (v instanceof Boolean b) return b ? 1 : 0;
        throw new Mistake(what(v) + " is not a number");
    }

    static List<?> list(Object v) {
        if (v instanceof List<?> l) return l;
        if (v instanceof Vec3 p) return List.of(p.x, p.y, p.z);
        if (v instanceof String s) return s.codePoints().mapToObj(Character::toString).toList();
        throw new Mistake(what(v) + " is not a list");
    }

    /** A place, also when it was written as three numbers. Null when it is none. */
    public static Vec3 place(Object v) {
        if (v instanceof Vec3 p) return p;
        return v instanceof List<?> l && l.size() == 3 && l.stream().allMatch(x -> x instanceof Double) ? new Vec3((Double) l.get(0), (Double) l.get(1), (Double) l.get(2)) : null;
    }

    /** For a message. */
    public static String what(Object v) {
        return switch (v) {
            case null -> "None";
            case String s -> '"' + s + '"';
            case Double d -> text(d);
            case Boolean b -> text(b);
            case Vec3 p -> "a place";
            case List<?> l -> "a list";
            default -> "a creature";
        };
    }

    public static String text(Object v) {
        return switch (v) {
            case null -> "None";
            case String s -> s;
            case Boolean b -> b ? "True" : "False";
            case Double d -> d == Math.rint(d) && Math.abs(d) < 1e15 ? Long.toString((long) (double) d) : Double.toString(d);
            case Vec3 p -> String.format(java.util.Locale.ROOT, "(%.1f, %.1f, %.1f)", p.x, p.y, p.z);
            case List<?> l -> "[" + String.join(", ", l.stream().map(Script::text).toList()) + "]";
            default -> String.valueOf(v);
        };
    }

    private Object get(Object of, String name) {
        if (of == null) throw new Mistake("None has no ." + name + ": ask first whether there is somebody, `if foe:`");
        Vec3 p = place(of);
        if (p == null) return world.get(of, name);
        return switch (name) {
            case "x" -> p.x;
            case "y" -> p.y;
            case "z" -> p.z;
            case "length" -> p.length();
            case "flat" -> p.horizontalDistance();
            case "level" -> new Vec3(p.x, 0, p.z);
            case "unit" -> p.lengthSqr() < 1e-12 ? Vec3.ZERO : p.normalize();
            default -> throw new Mistake("a place has no ." + name);
        };
    }

    private static Object item(Object of, Object i) {
        List<?> all = list(of);
        int k = (int) number(i), n = k < 0 ? k + all.size() : k;
        if (n < 0 || n >= all.size()) throw new Mistake("number " + k + " of a list of " + all.size());
        return all.get(n);
    }

    private static Object binary(String how, Object a, Object b) {
        Vec3 p = place(a), q = place(b);
        if (p != null && q != null) {
            if (how.equals("+")) return p.add(q);
            if (how.equals("-")) return p.subtract(q);
            throw new Mistake("two places cannot be put together with " + how);
        }
        if (p != null && how.equals("*")) return p.scale(number(b));
        if (q != null && how.equals("*")) return q.scale(number(a));
        if (p != null && how.equals("/")) return p.scale(1 / not0(number(b)));
        if (how.equals("+") && a instanceof String s && b instanceof String t) return s + t;
        if (how.equals("+") && a instanceof List<?> s && b instanceof List<?> t) {
            List<Object> out = new ArrayList<>(s);
            out.addAll(t);
            if (out.size() > LONG) throw new Mistake("a list of more than " + LONG + " things");
            return out;
        }
        if (!(a instanceof Double || a instanceof Boolean) || !(b instanceof Double || b instanceof Boolean)) throw new Mistake(what(a) + " " + how + " " + what(b) + " is not possible");
        double x = number(a), y = number(b);
        return switch (how) {
            case "+" -> x + y;
            case "-" -> x - y;
            case "*" -> x * y;
            case "/" -> x / not0(y);
            case "//" -> Math.floor(x / not0(y));
            case "%" -> {
                double r = x % not0(y);
                yield r != 0 && r < 0 != y < 0 ? r + y : r;
            }
            default -> finite(Math.pow(x, y));
        };
    }

    private static double not0(double v) {
        if (v == 0) throw new Mistake("it divides by 0");
        return v;
    }

    private static double finite(double v) {
        if (!Double.isFinite(v)) throw new Mistake("this has no answer that is a number");
        return v;
    }

    private static boolean same(Object a, Object b) {
        if (a instanceof Boolean && b instanceof Double || a instanceof Double && b instanceof Boolean) return number(a) == number(b);
        Vec3 p = place(a), q = place(b);
        if (p != null && q != null) return p.equals(q);
        if (a instanceof List<?> s && b instanceof List<?> t) {
            if (s.size() != t.size()) return false;
            for (int i = 0; i < s.size(); i++) if (!same(s.get(i), t.get(i))) return false;
            return true;
        }
        return Objects.equals(a, b);
    }

    private static Object compare(String how, Object a, Object b) {
        return switch (how) {
            case "==", "is" -> same(a, b);
            case "!=", "is not" -> !same(a, b);
            case "in" -> in(a, b);
            case "not in" -> !in(a, b);
            case "<" -> order(a, b, how) < 0;
            case "<=" -> order(a, b, how) <= 0;
            case ">" -> order(a, b, how) > 0;
            default -> order(a, b, how) >= 0;
        };
    }

    private static boolean in(Object a, Object b) {
        if (a instanceof String s && b instanceof String t) return t.contains(s);
        for (Object o : list(b)) if (same(a, o)) return true;
        return false;
    }

    private static int order(Object a, Object b, String how) {
        if (a instanceof String s && b instanceof String t) return s.compareTo(t);
        if ((a instanceof Double || a instanceof Boolean) && (b instanceof Double || b instanceof Boolean)) return Double.compare(number(a) + 0.0, number(b) + 0.0);
        if (a instanceof List<?> s && b instanceof List<?> t) {
            for (int i = 0; i < Math.min(s.size(), t.size()); i++) if (!same(s.get(i), t.get(i))) return order(s.get(i), t.get(i), how);
            return Integer.compare(s.size(), t.size());
        }
        throw new Mistake(what(a) + " " + how + " " + what(b) + " is not possible");
    }

    /** What Python itself can do. */
    private static Object plain(String name, Object[] v) {
        return switch (name) {
            case "min", "max", "sorted" -> choose(name, v);
            case "abs" -> v[0] instanceof Vec3 p ? (Object) p.length() : (Object) Math.abs(number(v[0]));
            case "round" -> {
                double k = v.length > 1 && v[1] != null ? Math.pow(10, number(v[1])) : 1;
                yield Math.rint(number(v[0]) * k) / k;     // half goes to even, as in Python
            }
            case "len" -> (double) list(v[0]).size();
            case "int" -> {
                double d = v[0] instanceof String s ? parsed(s) : number(v[0]);
                yield d < 0 ? Math.ceil(d) + 0.0 : Math.floor(d);
            }
            case "float" -> v[0] instanceof String s ? parsed(s) : number(v[0]);
            case "bool" -> yes(v[0]);
            case "str" -> text(v[0]);
            case "list", "tuple" -> new ArrayList<Object>(list(v[0]));
            case "sum" -> {
                double all = 0;
                for (Object o : list(v[0])) all += number(o);
                yield all;
            }
            case "any" -> list(v[0]).stream().anyMatch(Script::yes);
            case "all" -> list(v[0]).stream().allMatch(Script::yes);
            case "range" -> range(v);
            case "reversed" -> {
                List<Object> out = new ArrayList<>(list(v[0]));
                java.util.Collections.reverse(out);
                yield out;
            }
            case "enumerate", "zip" -> {
                List<?> a = list(v[0]), b = name.equals("zip") ? list(v[1]) : a;
                List<Object> out = new ArrayList<>();
                for (int i = 0; i < Math.min(a.size(), b.size()); i++) out.add(java.util.Arrays.asList(name.equals("zip") ? a.get(i) : (Object) (double) i, b.get(i)));
                yield out;
            }
            case "dist" -> {
                Vec3 a = place(v[0]), b = place(v[1]);
                if (a == null || b == null) throw new Mistake("math.dist is between two places");
                yield a.distanceTo(b);
            }
            case "sin" -> Math.sin(number(v[0]));
            case "cos" -> Math.cos(number(v[0]));
            case "tan" -> Math.tan(number(v[0]));
            case "asin" -> finite(Math.asin(number(v[0])));
            case "acos" -> finite(Math.acos(number(v[0])));
            case "atan" -> Math.atan(number(v[0]));
            case "atan2" -> Math.atan2(number(v[0]), number(v[1]));
            case "sqrt" -> finite(Math.sqrt(number(v[0])));
            case "hypot" -> Math.hypot(number(v[0]), number(v[1]));
            case "floor" -> Math.floor(number(v[0]));
            case "ceil" -> Math.ceil(number(v[0])) + 0.0;
            case "degrees" -> Math.toDegrees(number(v[0]));
            case "radians" -> Math.toRadians(number(v[0]));
            case "exp" -> finite(Math.exp(number(v[0])));
            case "copysign" -> Math.copySign(number(v[0]), number(v[1]));
            default -> throw new Mistake("this version of the runtime does not know " + name);
        };
    }

    private static double parsed(String s) {
        try {
            return Double.parseDouble(s.trim());
        } catch (NumberFormatException e) {
            throw new Mistake('"' + s + "\" is not a number");
        }
    }

    private static List<Object> range(Object[] v) {
        double from = v.length > 1 ? number(v[0]) : 0, to = number(v[v.length > 1 ? 1 : 0]), by = v.length > 2 ? not0(number(v[2])) : 1;
        List<Object> out = new ArrayList<>();
        for (double x = from; by > 0 ? x < to : x > to; x += by) {
            if (out.size() >= LONG) throw new Mistake("a range of more than " + LONG);
            out.add(x);
        }
        return out;
    }

    /** (all, by what, whether there is another answer for none, that answer), or for sorted (all, by what, whether the other way around). */
    private static Object choose(String name, Object[] v) {
        List<?> all = list(v[0]), keys = list(v[1]);
        if (name.equals("sorted")) {
            List<Integer> at = new ArrayList<>();
            for (int i = 0; i < all.size(); i++) at.add(i);
            boolean back = yes(v[2]);
            at.sort((a, b) -> back ? order(keys.get(b), keys.get(a), "<") : order(keys.get(a), keys.get(b), "<"));
            List<Object> out = new ArrayList<>();
            for (int i : at) out.add(all.get(i));
            return out;
        }
        if (all.isEmpty()) {
            if (yes(v[2])) return v[3];
            throw new Mistake(name + " of nothing: give default=None");
        }
        int best = 0;
        for (int i = 1; i < all.size(); i++) if (order(keys.get(i), keys.get(best), "<") * (name.equals("min") ? 1 : -1) < 0) best = i;
        return all.get(best);
    }
}
