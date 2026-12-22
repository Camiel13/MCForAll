package mcforall.runtime;

import com.google.gson.JsonParser;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class EntityDefinitionTest {
    private static final String JSON = """
            {"format": %d, "id": "demo:cat", "width": 1.5, "height": 2, "health": 30, "speed": 0.25,
             "seats": ["back"], "default_clip": "idle", "moves": {"idle": "idle", "walk": "walk", "fly": "glide"},
             "look": {"bones": [["head", 1]], "yaw": 70, "pitch": 45}, "reach": 0.5, "glowing": ["head"],
             "flags": ["saddled"], "visible_when": {"saddle": "saddled", "mane": "!saddled"},
             "behavior": [{"type": "mcforall:melee", "clip": "walk", "damage": 3}],
             "parts": [{"name": "head", "bone": "head", "center": [0, 12, -6], "width": 0.5, "height": 0.5, "damage": 2}],
             "alive": false, "breaks": true, "on_death": null, "hurt_clip": null, "death_clip": "glide", "light_every": 3,
             "attached": [{"at": "back", "effect": "demo:halo", "level": 12, "flicker": 0.2, "when": "!saddled"}],
             "fogs": [{"fog": "demo:haze", "radius": 8, "when": null}],
             "scenery": true, "solid": [1, 2, 3],
             "life": {"title": "Cat", "xp": 5, "attributes": {"armor": 4}, "states": ["angry"],
                      "voice": {"ambient": ["demo:purr", 24], "hurt": ["minecraft:entity.cat.hurt", 0], "death": null, "step": null, "quiet": true,
                                "every": 160, "volume": 0.8, "pitch": 1.2},
                      "takes": {"#minecraft:is_fire": 0, "minecraft:cactus": 2},
                      "drops": [["minecraft:string", 1, 3, 0.5, 1]],
                      "wild": {"biomes": ["minecraft:plains", "#minecraft:is_forest"], "weight": 8, "least": 1, "most": 3, "monster": false,
                               "light": "bright", "water": false, "low": -64, "high": 320, "chunks": 0, "cave": false}},
             "rig": {"bones": [["body", -1, [0, 8, 0], [0, 0, 0], null], ["head", 0, [0, 12, -4], [0, 0, 0], "eyes"]],
                     "locators": {"back": ["body", [0, 12, 4]]},
                     "clips": [{"name": "idle", "length": 2, "loop": "loop", "speed": 0, "look": 1, "tracks": [], "lights": {"eyes": [0, 1, 2, 0]},
                                "marks": {}, "sounds": [], "effects": []},
                               {"name": "walk", "length": 1.5, "loop": "loop", "speed": 2, "look": 1, "tracks": [[1, 0, [0, 0, 0, 0]]], "lights": {},
                                "marks": {"hit": 0.6}, "sounds": [[0.2, "demo:step", 1, 1, 0]], "effects": [[0.1, 0.9, "demo:dust", "back"]]},
                               {"name": "glide", "length": 1, "loop": "loop", "speed": 0, "look": 1, "tracks": [], "lights": {},
                                "marks": {}, "sounds": [], "effects": []}]}}""";

    @Test
    void readsEveryField() {
        EntityDefinition d = EntityDefinition.parse(JsonParser.parseString(JSON.formatted(EntityDefinition.FORMAT)).getAsJsonObject());
        assertEquals("demo:cat", d.id().toString());
        assertEquals(0, d.defaultClip());
        assertEquals(1, d.clip("walk"));
        assertEquals(-1, d.clip("run"));
        assertEquals(-0.25, new mcforall.runtime.rig.Pose(d.rig()).locator(d.seats().getFirst()).z);
        assertTrue(d.clips().get(1).moves()[1] && !d.clips().get(1).moves()[0]);
        assertEquals(2, d.move("hover")); // hovers with its fly clip when it has no other
        assertEquals(0, d.move("idle"));
        assertEquals(0.6f, d.clips().get(1).marks().get("hit"));
        assertEquals("mcforall:melee", d.behavior().getFirst().get("type").getAsString());
        assertEquals(1, d.parts().getFirst().bone());
        assertEquals(2, d.deathClip());
        assertEquals(-1, d.hurtClip());
        assertEquals("demo:dust", d.clips().get(1).effects().getFirst().effect().toString());
        assertTrue(!d.alive() && d.breaks() && d.scenery() && d.solid()[2] == 3 && !d.turnsFreely());
        assertEquals(java.util.List.of("saddled"), d.flags());
        assertTrue(d.isBoneVisible("body", java.util.Set.of()));
        assertTrue(!d.isBoneVisible("saddle", java.util.Set.of()));
        assertTrue(d.isBoneVisible("saddle", java.util.Set.of("saddled")));
        assertTrue(d.isBoneVisible("mane", java.util.Set.of()));
        assertTrue(!d.isBoneVisible("mane", java.util.Set.of("saddled")));
        EntityDefinition.Attached lamp = d.attached().getFirst();
        assertEquals("demo:halo 12", lamp.effect() + " " + lamp.level());
        assertTrue(EntityDefinition.holds(lamp.when(), java.util.Set.of()) && !EntityDefinition.holds(lamp.when(), java.util.Set.of("saddled")));
        assertTrue(EntityDefinition.holds(d.fogs().getFirst().when(), java.util.Set.of()));
        Life life = d.life();
        assertEquals(24, life.voice().ambient().getRange(1));
        assertEquals(16, life.voice().hurt().getRange(1));
        assertTrue(life.voice().death() == null && life.voice().quiet());
        assertEquals("minecraft:string 1 3", life.drops().getFirst().item() + " " + life.drops().getFirst().least() + " " + life.drops().getFirst().most());
        assertEquals(java.util.List.of("minecraft:plains", "#minecraft:is_forest"), life.wild().biomes());
        assertEquals(4, life.attributes().get("armor"));
        assertEquals(0, life.takes().get("#minecraft:is_fire"));
    }

    @Test
    void loopsStartTheirSoundsEveryRound() {
        EntityDefinition d = EntityDefinition.parse(JsonParser.parseString(JSON.formatted(EntityDefinition.FORMAT)).getAsJsonObject());
        mcforall.runtime.rig.Animator animator = new mcforall.runtime.rig.Animator(d.rig(), d.look());
        int[] count = new int[2];
        for (int tick = 0; tick <= 61; tick++) { // 3.05 seconds: steps at 0.2 and 1.7
            animator.update(new ClipState(1, -1, 0, -1f), tick / 20.0, 2, 0, 0);
            animator.cues(new mcforall.runtime.rig.Animator.Cues() {
                @Override
                public void sound(mcforall.runtime.fx.EffectDefinition.Cue cue) {
                    count[0]++;
                }

                @Override
                public void effect(mcforall.runtime.rig.Rig.EffectCue cue, int run) {
                    count[1]++;
                }
            });
        }
        assertEquals(2, count[0]);
        assertEquals(2, count[1]);
    }

    @Test
    void refusesAnotherFormat() {
        Exception e = assertThrows(IllegalArgumentException.class,
                () -> EntityDefinition.parse(JsonParser.parseString(JSON.formatted(99)).getAsJsonObject()));
        assertTrue(e.getMessage().contains("rebuild the mod"));
    }

    @Test
    void sequenceWrapsAndAlwaysChanges() {
        ClipState s = new ClipState(0, -1, ClipState.MAX_SEQUENCE, -1f);
        assertEquals(0, s.act(2, -1f).sequence());
        assertTrue(s.act(2, 0f).posed());
        assertEquals(1, s.withBase(1).base());
    }
}
