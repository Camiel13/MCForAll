package mcforall.runtime.lab;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import mcforall.runtime.BodyPart;
import mcforall.runtime.CarriedMob;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.phys.Vec3;
import net.minecraft.world.scores.DisplaySlot;
import net.minecraft.world.scores.Objective;
import net.minecraft.world.scores.Scoreboard;

import java.util.Comparator;
import java.util.TreeSet;

/** What the lab hears about somebody in the world, and of the list at the side: the same from a client as from a {@link Guest}. */
public final class Report {
    private Report() {}

    /** The list at the side of the screen, with its title first. */
    public static JsonArray side(Scoreboard all) {
        JsonArray side = new JsonArray();
        Objective shown = all.getDisplayObjective(DisplaySlot.SIDEBAR);
        if (shown != null) {
            side.add(shown.getDisplayName().getString());
            all.listPlayerScores(shown).stream().filter(s -> !s.isHidden()).sorted(Comparator.comparingInt(s -> -s.value())).forEach(s -> side.add(s.ownerName().getString()));
        }
        return side;
    }

    public static JsonObject describe(Entity e) {
        JsonObject o = new JsonObject();
        o.addProperty("id", e.getId());
        o.addProperty("type", BuiltInRegistries.ENTITY_TYPE.getKey(e.getType()).toString());
        o.addProperty("class", e.getClass().getSimpleName());
        o.addProperty("x", e.getX());
        o.addProperty("y", e.getY());
        o.addProperty("z", e.getZ());
        o.addProperty("yaw", e.getYRot());
        o.addProperty("width", e.getBbWidth());
        o.addProperty("height", e.getBbHeight());
        o.addProperty("vehicle", e.getVehicle() == null ? null : e.getVehicle().getId());
        if (e instanceof CarriedMob m) {
            o.addProperty("base", m.clipState().base());
            o.addProperty("action", m.clipState().action());
            o.addProperty("sequence", m.clipState().sequence());
            o.addProperty("variant", m.variant());
            o.addProperty("pose", m.clipState().pose());
            o.addProperty("hurt", m.hurtTime);
            o.addProperty("health", m.getHealth());
            JsonArray parts = new JsonArray();
            for (BodyPart p : m.parts()) {
                JsonObject q = new JsonObject();
                q.addProperty("id", p.getId());
                q.addProperty("name", p.name);
                q.addProperty("x", p.getX());
                q.addProperty("y", p.getY() + p.getBbHeight() / 2);
                q.addProperty("z", p.getZ());
                q.addProperty("width", p.getBbWidth());
                q.addProperty("height", p.getBbHeight());
                parts.add(q);
            }
            o.add("parts", parts);
            JsonObject locators = new JsonObject();        // where its effects come out
            for (String name : new TreeSet<>(m.definition().rig().locators.keySet())) {
                Vec3 at = m.locator(name);
                if (at == null) continue;
                JsonArray place = new JsonArray();
                place.add(at.x);
                place.add(at.y);
                place.add(at.z);
                locators.add(name, place);
            }
            o.add("locators", locators);
            if (m.sway() != null) {
                o.addProperty("roll", m.sway().roll());
                o.addProperty("nose", m.sway().pitch());
            }
            CarriedMob.Cut cut = m.pose() == null ? null : m.cut();
            if (cut != null) {
                JsonArray gate = new JsonArray();             // where it is cut off now
                for (double v : new double[]{cut.at().x, cut.at().y, cut.at().z, cut.way().x, cut.way().y, cut.way().z}) gate.add(v);
                o.add("gate", gate);
            }
        }
        return o;
    }
}
