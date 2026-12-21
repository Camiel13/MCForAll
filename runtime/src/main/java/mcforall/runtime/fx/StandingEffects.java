package mcforall.runtime.fx;

import com.mojang.serialization.Codec;
import com.mojang.serialization.codecs.RecordCodecBuilder;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.util.datafix.DataFixTypes;
import net.minecraft.world.level.saveddata.SavedData;
import net.minecraft.world.level.saveddata.SavedDataType;
import net.minecraft.world.phys.Vec3;

import java.util.Collection;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;

/**
 * Effects that go on at a place without any entity: smoke over a chimney, steam from a vent. Saved with the world. Only
 * what such a place can have goes on: particles, sounds and light, and never damage, rubble or a shaking view.
 */
public final class StandingEffects {
    private static final double SEEN = 72;

    /** {@code every}: seconds between two times that it plays; a stream has no gap when this is its length. */
    public record Place(String name, Identifier effect, Vec3 at, Vec3 way, float scale, float every) {
        static final Codec<Place> CODEC = RecordCodecBuilder.create(i -> i.group(
                Codec.STRING.fieldOf("name").forGetter(Place::name), Identifier.CODEC.fieldOf("effect").forGetter(Place::effect),
                Vec3.CODEC.fieldOf("at").forGetter(Place::at), Vec3.CODEC.fieldOf("way").forGetter(Place::way),
                Codec.FLOAT.fieldOf("scale").forGetter(Place::scale), Codec.FLOAT.fieldOf("every").forGetter(Place::every)).apply(i, Place::new));
    }

    private static final class Saved extends SavedData {
        static final SavedDataType<Saved> TYPE = new SavedDataType<>(Identifier.fromNamespaceAndPath("mcforall", "standing_effects"), () -> new Saved(List.of()),
                Place.CODEC.listOf().xmap(Saved::new, s -> List.copyOf(s.places.values())), DataFixTypes.SAVED_DATA_COMMAND_STORAGE);
        final Map<String, Place> places = new TreeMap<>();

        Saved(List<Place> list) {
            list.forEach(p -> places.put(p.name(), p));
        }
    }

    private StandingEffects() {}

    /** Let an effect go on at a place, or replace the one with this name. {@code every}: 0 for as long as it lasts. */
    public static void place(ServerLevel level, String name, Identifier effect, Vec3 at, Vec3 way, float scale, float every) {
        Saved saved = level.getDataStorage().computeIfAbsent(Saved.TYPE);
        saved.places.put(name, new Place(name, effect, at, way, scale, every));
        saved.setDirty();
    }

    public static boolean remove(ServerLevel level, String name) {
        Saved saved = level.getDataStorage().computeIfAbsent(Saved.TYPE);
        if (saved.places.remove(name) == null) return false;
        saved.setDirty();
        return true;
    }

    public static Collection<Place> places(ServerLevel level) {
        return Collections.unmodifiableCollection(level.getDataStorage().computeIfAbsent(Saved.TYPE).places.values());
    }

    static void tick(ServerLevel level) {
        long now = level.getGameTime();
        for (Place p : places(level)) {
            EffectDefinition d = Effects.get(p.effect());
            if (d == null || level.players().stream().noneMatch(q -> q.distanceToSqr(p.at()) < SEEN * SEEN)) continue;
            if (d.glow() != null) LightSpots.lamp(level, "standing:" + p.name(), p.at(), d.glow().level(), 20);
            int every = Math.max(2, Math.round((p.every() > 0 ? p.every() : d.length()) * 20));
            // Not all at the same moment
            if ((now + (p.name().hashCode() & 0xffff)) % every == 0) Effects.play(level, d.quiet(), p.at(), p.way(), p.scale(), null, false);
        }
    }
}
