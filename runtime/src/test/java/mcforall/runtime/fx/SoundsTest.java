package mcforall.runtime.fx;

import org.junit.jupiter.api.Test;

import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

class SoundsTest {
    private static final Sounds.Known KNOWN = new Sounds.Known(Part.id("test:boom"), 50, 200, 0.1f);

    private static List<String> names(double distance) {
        return Sounds.heard(KNOWN, KNOWN.id(), 0, 1, distance).stream().map(h -> h.id().getPath()).toList();
    }

    @Test
    void whoIsFarHearsTheOtherHalfLater() {
        assertEquals(List.of("boom"), names(10));
        assertEquals(List.of("boom", "boom_far"), names(35));
        assertEquals(List.of("boom_far"), names(120));
        assertEquals(7, Sounds.heard(KNOWN, KNOWN.id(), 0, 1, 120).getFirst().delay());
        float half = Sounds.heard(KNOWN, KNOWN.id(), 0, 1, 35).get(1).volume();
        assertTrue(half > 0.4 && half < 0.6);
    }

    @Test
    void anyOtherSoundIsAsItWas() {
        Sounds.Heard only = Sounds.heard(null, KNOWN.id(), 32, 0.5f, 20).getFirst();
        assertEquals(new Sounds.Heard(KNOWN.id(), 32, 0.5f, 0), only);
    }
}
