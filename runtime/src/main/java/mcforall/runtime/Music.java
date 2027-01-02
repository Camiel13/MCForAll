package mcforall.runtime;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import mcforall.runtime.fx.MusicPayload;
import mcforall.runtime.lab.Guest;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;
import net.fabricmc.fabric.api.networking.v1.PayloadTypeRegistry;
import net.fabricmc.fabric.api.networking.v1.ServerPlayConnectionEvents;
import net.fabricmc.fabric.api.networking.v1.ServerPlayNetworking;
import net.fabricmc.loader.api.FabricLoader;
import net.fabricmc.loader.api.ModContainer;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Holder;
import net.minecraft.network.protocol.game.ClientboundSoundEntityPacket;
import net.minecraft.network.protocol.game.ClientboundStopSoundPacket;
import net.minecraft.resources.Identifier;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.sounds.SoundEvent;
import net.minecraft.sounds.SoundSource;
import net.minecraft.world.level.Level;

import java.io.Reader;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.UUID;

/**
 * Music of a place, a time, a number or a fight. The server chooses for each player: what somebody asked for by hand, then what a creature nearby plays ({@link #near}), then the first that fits. A client with
 * this mod fades it and lets it begin again without a seam. For the others, also on Bedrock, it is a sound that goes along with the player, started again when it has ended.
 */
public final class Music {
    private static final int LOOK = 5, STAY = 20, AFTER = 80, HUSH = 200;          // ticks: between two looks, before other music comes, before it is still after a fight or a place, and between two times that the game is told to be still
    private static final double RECORD = 64;

    /** {@code tracks}: the names of their sounds, with how many ticks they take. {@code plays}: whether it has a place, a time or a number of its own. */
    private record Piece(Identifier id, List<Track> tracks, float fade, int pause, String time, boolean plays, String when, Rules.Where where) {
        boolean fits(MinecraftServer server, ServerPlayer p) {
            return plays && (time == null || Rules.day(server.overworld()) == time.equals("day")) && Scores.holds(server, when, p) && where.has((ServerLevel) p.level(), p.position());
        }

        boolean loops() {
            return tracks.size() == 1 && pause == 0;
        }
    }

    private record Track(Identifier sound, int ticks) {}

    /** What a player hears. {@code next}: when a track has ended and the next one begins. {@code other}: since when something else should play, or -1. */
    private static final class Heard {
        Piece piece;
        boolean asked;
        int track;
        long next, other = -1;
        Level level;
        int body;
    }

    private record Near(Identifier id, long until) {}

    private static Map<Identifier, Piece> all = Map.of();
    private static final Map<UUID, Heard> HEARD = new HashMap<>();
    private static final Map<UUID, Near> NEAR = new HashMap<>();
    private static final Map<UUID, Identifier> BY_HAND = new HashMap<>();
    private static final Map<Level, Map<BlockPos, Long>> RECORDS = new HashMap<>();

    private Music() {}

    static Runnable read() {
        Map<Identifier, Piece> out = new LinkedHashMap<>();
        for (ModContainer mod : FabricLoader.getInstance().getAllMods()) {
            Path file = Live.find(mod, "mcforall/music.json").orElse(null);
            if (file == null) continue;
            try (Reader in = Files.newBufferedReader(file)) {
                for (JsonElement e : JsonParser.parseReader(in).getAsJsonArray()) {
                    JsonObject o = e.getAsJsonObject();
                    List<Track> tracks = new ArrayList<>();
                    for (JsonElement t : o.getAsJsonArray("tracks")) {
                        JsonArray a = t.getAsJsonArray();
                        tracks.add(new Track(Identifier.parse(a.get(0).getAsString()), Math.max(1, Math.round(a.get(1).getAsFloat() * 20))));
                    }
                    Identifier id = Identifier.parse(o.get("id").getAsString());
                    out.put(id, new Piece(id, List.copyOf(tracks), o.get("fade").getAsFloat(), Math.round(o.get("pause").getAsFloat() * 20), Deed.text(o, "time"), o.get("plays").getAsBoolean(), Deed.text(o, "when"), Rules.Where.of(o)));
                }
            } catch (Exception e) {
                throw new IllegalStateException("Cannot read the MCForAll music of mod " + mod.getMetadata().getId(), e);
            }
        }
        return () -> all = out;
    }

    static void register() {
        read().run();
        PayloadTypeRegistry.clientboundPlay().register(MusicPayload.TYPE, MusicPayload.CODEC);
        if (all.isEmpty() && !Live.on()) return;
        ServerTickEvents.END_SERVER_TICK.register(Music::tick);
        ServerPlayConnectionEvents.DISCONNECT.register((handler, server) -> {
            UUID who = handler.getPlayer().getUUID();
            HEARD.remove(who);
            NEAR.remove(who);
            BY_HAND.remove(who);
        });
        ServerLifecycleEvents.SERVER_STOPPED.register(server -> {
            HEARD.clear();
            NEAR.clear();
            BY_HAND.clear();
            RECORDS.clear();
        });
    }

    public static Set<Identifier> all() {
        return all.keySet();
    }

    /** What this player hears now, or null. */
    public static Identifier heard(ServerPlayer p) {
        Heard h = HEARD.get(p.getUUID());
        return h == null ? null : h.piece.id;
    }

    /** Lets a player hear this above all other music, until it is null. */
    public static void play(ServerPlayer p, Identifier id) {
        if (id == null) BY_HAND.remove(p.getUUID());
        else BY_HAND.put(p.getUUID(), id);
        Heard h = HEARD.get(p.getUUID());
        if (h != null) h.other = -1000;                                             // at once
    }

    /** Something near a player plays this. Call it again and again; it stops a moment after the last time. */
    public static void near(ServerPlayer p, Identifier id) {
        long now = p.level().getServer().getTickCount();
        Near other = NEAR.get(p.getUUID());
        if (other == null || other.until < now || other.id.equals(id)) NEAR.put(p.getUUID(), new Near(id, now + 15));
    }

    /** A jukebox plays: music of a place makes room for it. */
    public static void record(Level level, BlockPos pos) {
        if (!all.isEmpty() && level instanceof ServerLevel s) RECORDS.computeIfAbsent(level, l -> new HashMap<>()).put(pos.immutable(), s.getServer().getTickCount() + 10L);
    }

    private static void tick(MinecraftServer server) {
        long now = server.getTickCount();
        for (ServerPlayer p : List.copyOf(server.getPlayerList().getPlayers())) {
            Heard h = HEARD.get(p.getUUID());
            if (now % LOOK == 0) h = look(server, p, h, now);
            if (h == null) continue;
            boolean moved = h.level != p.level() || h.body != p.getId();             // their game stops what goes along with somebody who is gone
            if (h.piece.tracks.isEmpty()) {
                if (now % HUSH == 0 && !fades(p) && !OwnBlocks.bedrock(p.getUUID())) p.connection.send(new ClientboundStopSoundPacket(null, SoundSource.MUSIC));
            } else if (moved) {
                begin(p, h, now, 0);
            } else if (now >= h.next && !(h.piece.loops() && fades(p))) {
                h.track = (h.track + 1) % h.piece.tracks.size();
                begin(p, h, now, 0);
            }
        }
    }

    private static Heard look(MinecraftServer server, ServerPlayer p, Heard h, long now) {
        Near near = NEAR.get(p.getUUID());
        boolean asked = true;
        Piece wish = all.get(BY_HAND.get(p.getUUID()));
        if (wish == null && near != null && near.until >= now) wish = all.get(near.id);
        if (wish == null) {
            asked = false;
            if (!record(p, now)) wish = all.values().stream().filter(m -> m.fits(server, p)).findFirst().orElse(null);
        }
        if (h != null && h.piece == wish) {
            h.other = -1;
            h.asked = asked;
            return h;
        }
        if (h == null && wish == null) return null;
        if (h != null && all.containsValue(h.piece)) {
            if (h.other == -1) h.other = now;
            if (now - h.other < (asked ? 0 : wish == null || h.asked ? AFTER : STAY)) return h;
        }
        if (h != null) end(p, h, wish);
        if (wish == null) {
            HEARD.remove(p.getUUID());
            return null;
        }
        Heard out = new Heard();
        out.piece = wish;
        out.asked = asked;
        HEARD.put(p.getUUID(), out);
        if (h == null && !fades(p)) p.connection.send(new ClientboundStopSoundPacket(null, OwnBlocks.bedrock(p.getUUID()) ? null : SoundSource.MUSIC));
        begin(p, out, now, wish.fade);
        return out;
    }

    private static boolean record(ServerPlayer p, long now) {
        Map<BlockPos, Long> here = RECORDS.get(p.level());
        if (here == null) return false;
        here.values().removeIf(until -> until < now);
        return here.keySet().stream().anyMatch(at -> net.minecraft.world.phys.Vec3.atCenterOf(at).distanceToSqr(p.position()) < RECORD * RECORD);
    }

    private static boolean fades(ServerPlayer p) {
        return Guest.hears(p, MusicPayload.TYPE);
    }

    private static void begin(ServerPlayer p, Heard h, long now, float fade) {
        Track t = h.piece.tracks.isEmpty() ? null : h.piece.tracks.get(h.track);
        h.next = t == null ? Long.MAX_VALUE : now + t.ticks + h.piece.pause;
        h.level = p.level();
        h.body = p.getId();
        if (fades(p)) ServerPlayNetworking.send(p, new MusicPayload(Optional.ofNullable(t).map(Track::sound), false, fade, h.piece.loops()));
        else if (t != null) p.connection.send(new ClientboundSoundEntityPacket(Holder.direct(SoundEvent.createVariableRangeEvent(t.sound)), SoundSource.MUSIC, p, 1, 1, 0));
    }

    /** {@code next}: what comes after it, or null. */
    private static void end(ServerPlayer p, Heard h, Piece next) {
        if (fades(p)) {
            if (next == null) ServerPlayNetworking.send(p, new MusicPayload(Optional.empty(), true, h.piece.fade, false));
        } else if (!h.piece.tracks.isEmpty()) {
            p.connection.send(new ClientboundStopSoundPacket(h.piece.tracks.get(h.track).sound, SoundSource.MUSIC));
        }
    }
}
