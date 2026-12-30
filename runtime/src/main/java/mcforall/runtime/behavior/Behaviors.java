package mcforall.runtime.behavior;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import mcforall.runtime.CarriedMob;
import net.minecraft.world.phys.Vec3;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import java.util.function.BiFunction;

/** Names of behaviors and the code that makes them. */
public final class Behaviors {
    private static final Map<String, BiFunction<CarriedMob, Params, Behavior>> ALL = new TreeMap<>();

    static {
        register("mcforall:wander", Wander::new);
        register("mcforall:hunt", Hunt::new);
        register("mcforall:fight", Style::new);
        register("mcforall:mind", Mind::new);
        register("mcforall:melee", Melee::new);
        register("mcforall:breath", Breath::new);
        register("mcforall:fly", Flight::new);
        register("mcforall:swim", Swim::new);
        register("mcforall:ride", Ride::new);
        register("mcforall:body", Body::new);
        register("mcforall:collide", Collide::new);
        register("mcforall:throw", Throw::new);
        register("mcforall:attack", Cast::new);
        register("mcforall:on", On::new);
        register("mcforall:flee", Flee::new);
        register("mcforall:lure", Lure::new);
        register("mcforall:tame", Tame::new);
        register("mcforall:boss", Boss::new);
        register("mcforall:bar", Bar::new);
        register("mcforall:count", Count::new);
        register("mcforall:music", Tune::new);
        register("mcforall:crowd", Crowd::new);
        register("mcforall:feed", Feed::new);
        register("mcforall:peace", Peace::new);
        register("mcforall:toughen", Toughen::new);
        register("mcforall:might", Might::new);
        register("mcforall:wears", Wears::new);
        register("mcforall:home", Home::new);
        register("mcforall:guard", Guard::new);
        register("mcforall:herd", Herd::new);
        register("mcforall:breed", Breed::new);
        register("mcforall:talk", Talk::new);
        register("mcforall:trade", Trade::new);
    }

    private Behaviors() {}

    static boolean finite(double v) {
        return Double.isFinite(v);
    }

    static boolean finite(Vec3 v) {
        return v != null && Double.isFinite(v.x) && Double.isFinite(v.y) && Double.isFinite(v.z);
    }

    static double clampFinite(double v, double fallback, double min, double max) {
        if (!Double.isFinite(v)) return fallback;
        return Math.clamp(v, min, max);
    }

    /** Add a behavior under a name such as "my_mod:charge". Call it from your mod's initializer. */
    public static void register(String id, BiFunction<CarriedMob, Params, Behavior> factory) {
        ALL.put(id, factory);
    }

    public static List<Behavior> create(CarriedMob mob, List<JsonObject> list) {
        List<Behavior> out = new ArrayList<>();
        for (int i = 0; i < list.size(); i++) {
            JsonObject json = list.get(i);
            JsonElement typeEl = json.get("type");
            if (typeEl == null || typeEl.isJsonNull()) {
                throw new IllegalStateException("[MCForAll] " + mob.definition().id() + " has a behavior entry without a type");
            }
            String type = typeEl.getAsString();
            BiFunction<CarriedMob, Params, Behavior> factory = ALL.get(type);
            if (factory == null) {
                throw new IllegalStateException("[MCForAll] " + mob.definition().id() + " uses behavior " + type
                        + ", which no installed mod registers. Known: " + ALL.keySet());
            }
            out.add(factory.apply(mob, new Params(json, i)));
        }
        return out;
    }

    /** The settings of one behavior, as Python wrote them. {@code index}: which one of its creature it is. */
    public record Params(JsonObject json, int index) {
        public double number(String name, double otherwise) {
            JsonElement e = json.get(name);
            if (e == null || e.isJsonNull()) return otherwise;
            double v = e.getAsDouble();
            return Double.isFinite(v) ? v : otherwise;
        }

        public String text(String name, String otherwise) {
            JsonElement e = json.get(name);
            return e == null || e.isJsonNull() ? otherwise : e.getAsString();
        }

        public boolean flag(String name, boolean otherwise) {
            JsonElement e = json.get(name);
            return e == null || e.isJsonNull() ? otherwise : e.getAsBoolean();
        }
    }
}
