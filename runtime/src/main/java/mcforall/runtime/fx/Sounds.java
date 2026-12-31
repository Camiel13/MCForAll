package mcforall.runtime.fx;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import mcforall.runtime.Live;
import net.fabricmc.loader.api.FabricLoader;
import net.fabricmc.loader.api.ModContainer;
import net.minecraft.core.Holder;
import net.minecraft.network.protocol.game.ClientboundSoundPacket;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.sounds.SoundEvent;
import net.minecraft.sounds.SoundSource;
import net.minecraft.world.phys.Vec3;
import java.io.Reader;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.function.Predicate;
import java.util.stream.Stream;

/**
 * Sounds that know more than those of the game: what is heard of them from far away, a moment later, and how much each time differs. Who is near hears the sound itself, who is
 * far another one, {@code <name>_far}, and in between both. The server works that out for every player without this mod, a client with it for itself.
 */
public final class Sounds {
    /** {@code range}: how many blocks the sound itself carries. {@code far}: the same for its other half, or 0. {@code vary}: how much higher or lower it may be. */
    public record Known(Identifier id, float range, float far, float vary) {}

    /** What somebody hears of a sound. {@code delay}: in ticks. */
    public record Heard(Identifier id, float range, float volume, int delay) {}

    /** Blocks that sound goes in a tick. */
    private static final double SPEED = 17;
    /** From this part of its range, the other half begins to be heard. */
    private static final float BEGIN = 0.4f;
    /** Blocks that a sound of the game carries. */
    private static final float USUAL = 16;
    private static final Map<Identifier, Known> KNOWN = new HashMap<>();

    private Sounds() {}

    static Runnable read() {
        Map<Identifier, Known> all = new HashMap<>();
        for (ModContainer mod : FabricLoader.getInstance().getAllMods()) {
            Path dir = Live.find(mod, "mcforall/sounds").orElse(null);
            if (dir == null) continue;
            try (Stream<Path> files = Files.list(dir)) {
                for (Path file : files.filter(f -> f.toString().endsWith(".json")).toList()) {
                    try (Reader in = Files.newBufferedReader(file)) {
                        JsonObject o = JsonParser.parseReader(in).getAsJsonObject();
                        Identifier id = Identifier.parse(o.get("id").getAsString());
                        all.put(id, new Known(id, o.get("range").getAsFloat(), o.get("far").getAsFloat(), o.get("vary").getAsFloat()));
                    }
                }
            } catch (Exception e) {
                throw new IllegalStateException("Cannot read the MCForAll sounds of mod " + mod.getMetadata().getId(), e);
            }
        }
        return () -> {
            KNOWN.clear();
            KNOWN.putAll(all);
        };
    }

    /** A sound by its name, one of ours with how far it carries. */
    public static SoundEvent event(Identifier id) {
        Known known = KNOWN.get(id);
        return known == null ? SoundEvent.createVariableRangeEvent(id) : SoundEvent.createFixedRangeEvent(id, known.range);
    }

    /** Whether there is more to a sound than the game knows. */
    public static boolean special(SoundEvent sound) {
        Known known = KNOWN.get(sound.location());
        return known != null && (known.far > 0 || known.vary > 0);
    }

    /** The names of all sounds of the mods. */
    public static Set<Identifier> all() {
        return KNOWN.keySet();
    }

    /** What is heard of a sound at a distance in blocks. {@code range}: what it carries when we know no more of it, or 0. */
    public static List<Heard> heard(Identifier id, float range, float volume, double distance) {
        return heard(KNOWN.get(id), id, range, volume, distance);
    }

    static List<Heard> heard(Known known, Identifier id, float range, float volume, double distance) {
        if (known == null || known.far <= 0) return List.of(new Heard(id, range, volume, 0));
        List<Heard> out = new ArrayList<>();
        int delay = (int) (distance / SPEED);
        float begin = known.range * BEGIN;
        if (distance < known.range) out.add(new Heard(id, known.range, volume, delay));
        if (distance > begin) out.add(new Heard(id.withSuffix("_far"), known.far, volume * (float) Math.min(1, (distance - begin) / (known.range - begin)), delay));
        return out;
    }

    /** How many blocks a sound carries: {@code distance} is that of its file, and above 1 the volume makes it more instead of louder. */
    public static float reach(float volume, float distance) {
        return Math.max(1, volume) * distance;
    }

    /** What is left of a sound at so many blocks: less and less, and nothing at the end of its reach. */
    public static float fades(double distance, float reach) {
        return reach <= 0 ? 0 : (float) Math.clamp(1 - distance / reach, 0.0, 1.0);
    }

    /** How far away something of these sounds can be heard. */
    static double carries(List<EffectDefinition.Cue> cues) {
        double most = 0;
        for (EffectDefinition.Cue c : cues) {
            Known known = KNOWN.get(c.sound());
            most = Math.max(most, Math.max(reach(c.volume(), c.range() > 0 ? c.range() : USUAL), known == null ? 0 : known.far));
        }
        return most;
    }

    /** How high it is this time. */
    public static float pitch(Identifier id, float pitch, float random) {
        Known known = KNOWN.get(id);
        return known == null ? pitch : pitch * (1 + (random * 2 - 1) * known.vary);
    }

    /** For everybody nearby for whom {@code to} holds. */
    public static void play(ServerLevel level, SoundEvent sound, Vec3 at, SoundSource source, float volume, float pitch, Predicate<ServerPlayer> to) {
        Identifier id = sound.location();
        Known known = KNOWN.get(id);
        float range = sound.getRange(volume), high = pitch(id, pitch, level.getRandom().nextFloat());
        long seed = level.getRandom().nextLong();
        double most = known == null ? range : Math.max(range, known.far);
        for (ServerPlayer player : List.copyOf(level.players())) {
            double far = Scenes.view(player).at().distanceTo(at);
            if (far > most || !to.test(player)) continue;
            if (known == null) {
                send(player, sound, at, source, volume, high, seed);
                continue;
            }
            for (Heard h : heard(known, id, range, volume, far)) {
                SoundEvent event = SoundEvent.createFixedRangeEvent(h.id(), h.range());
                Effects.later(level, h.delay() / 20f, () -> send(player, event, at, source, h.volume(), high, seed));
            }
        }
    }

    private static void send(ServerPlayer player, SoundEvent sound, Vec3 at, SoundSource source, float volume, float pitch, long seed) {
        if (!player.hasDisconnected()) player.connection.send(new ClientboundSoundPacket(Holder.direct(sound), source, at.x, at.y, at.z, volume, pitch, seed));
    }
}
