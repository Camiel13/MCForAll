package mcforall.runtime.behavior;

import com.google.gson.JsonArray;
import mcforall.runtime.CarriedMob;

import java.util.List;

/**
 * The way that something fights: how far it stays away between two attacks, how much of its time it is in the air, how it chooses its attacks, how long it takes to breathe and which
 * ground it does not leave. What a project does not say follows from its size and from its attacks, see {@link #resolve}.
 */
public final class Style implements Behavior {
    enum Pick { MIX, OTHER, TURNS, FIRST }

    private static final double UNKNOWN = -1;

    private final String when;
    final Pick pick;
    double near, far, circle, air, low, high, restLeast, restMost;
    final double area;
    final int pack;
    private boolean resolved;

    Style(CarriedMob mob, Behaviors.Params p) {
        when = p.text("when", null);
        pick = Pick.valueOf(p.text("pick", "mix").toUpperCase(java.util.Locale.ROOT));
        double[] keep = pair(p, "keep"), height = pair(p, "height"), rest = pair(p, "rest");
        near = keep[0];
        far = keep[1];
        low = height[0];
        high = height[1];
        restLeast = rest[0];
        restMost = rest[1];
        circle = p.number("circle", UNKNOWN);
        air = p.number("air", UNKNOWN);
        area = p.number("area", 0);
        pack = (int) p.number("pack", 0);
    }

    private static double[] pair(Behaviors.Params p, String name) {
        return p.json().get(name) instanceof JsonArray a ? new double[]{a.get(0).getAsDouble(), a.get(1).getAsDouble()} : new double[]{UNKNOWN, UNKNOWN};
    }

    boolean fits(CarriedMob mob) {
        return mob.holds(when);
    }

    /** What nobody said: somebody small is quick and moves around its enemy, somebody large takes its time, and who only reaches far keeps its distance. */
    Style resolve(CarriedMob mob, List<Attack> attacks) {
        if (resolved) return this;
        resolved = true;
        double wide = mob.definition().width(), shortest = attacks.stream().mapToDouble(Attack::far).min().orElse(2), large = Math.clamp((wide - 0.6) / 2, 0, 1);
        if (near < 0) {
            near = shortest > 5 ? Math.min(shortest * 0.4, 7) : 0.5 + wide * 0.4;
            far = shortest > 5 ? Math.min(shortest * 0.8, 13) : near + 2.5;
        }
        if (circle < 0) circle = 0.7 * (1 - 0.6 * large);
        if (restLeast < 0) {
            restLeast = 0.2 + 0.5 * large;
            restMost = 0.8 + 0.9 * large;
        }
        Flight f = mob.flight();
        if (f == null) {
            air = 0;
            return this;
        }
        if (air < 0) air = 0.6;
        if (low < 0) {
            low = f.low();
            high = f.low() + (f.high() - f.low()) * 0.6;
        }
        return this;
    }
}
