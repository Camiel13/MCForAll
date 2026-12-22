package mcforall.runtime;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

/** An item as Python writes it. */
class OwnItemsTest {
    private static final String WAND = """
            {"format": 1, "id": "a:wand", "title": "Wand", "tool": true, "stack": {"id": "minecraft:poisonous_potato", "components": {}}, "lasts": 20, "most": 1, "food": [4, 2.5, true],
             "does": [{"type": "mcforall:item", "event": "used", "to": "aim", "effect": "a:boom", "at": "spot", "ray": null, "sound": null, "damage": 4, "heal": 0, "burn": 1.5, "inflict": [], "push": 10, "lift": 0,
                       "throw": null, "speed": 24, "summon": null, "count": 1, "most": 8, "teleport": false, "run": null, "reach": 24, "radius": 0, "spread": 0, "cooldown": 1.5,
                       "every": 0.01, "chance": 1, "cost": null}]}""";

    private static JsonObject wand() {
        return JsonParser.parseString(WAND).getAsJsonObject();
    }

    @Test
    void reads() {
        OwnItems.Kind k = OwnItems.parse(wand());
        assertEquals("a:wand", k.id().toString());
        assertEquals(4, k.food());
        assertTrue(k.always() && k.tool());
        OwnItems.Act a = k.does().getFirst();
        assertTrue(a.aim());
        assertEquals(30, a.cooldown());
        assertEquals(1, a.every(), "at least once per tick");
        assertEquals(0.5, a.deed().push(), 1e-9, "blocks per tick");
        assertEquals(-1, a.cost(), "nothing said: what is usual for this item");
        assertNull(a.deed().toss());
    }

    @Test
    void refuses() {
        JsonObject other = wand();
        other.addProperty("format", 99);
        assertThrows(IllegalArgumentException.class, () -> OwnItems.parse(other));
        JsonObject broken = wand();
        broken.getAsJsonArray("does").get(0).getAsJsonObject().addProperty("push", Double.NaN);
        assertThrows(IllegalArgumentException.class, () -> OwnItems.parse(broken));
    }
}
