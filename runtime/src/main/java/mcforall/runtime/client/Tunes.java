package mcforall.runtime.client;

import com.google.gson.JsonObject;
import mcforall.runtime.fx.MusicPayload;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientTickEvents;
import net.minecraft.client.Minecraft;
import net.minecraft.client.resources.sounds.AbstractTickableSoundInstance;
import net.minecraft.client.resources.sounds.SoundInstance;
import net.minecraft.resources.Identifier;
import net.minecraft.sounds.SoundEvent;
import net.minecraft.sounds.SoundSource;

import java.util.ArrayList;
import java.util.List;

/** Music that the server chose, see {@link mcforall.runtime.Music}: it comes up, goes over into the next, and keeps the music of the game still. */
final class Tunes {
    private static final class Tune extends AbstractTickableSoundInstance {
        final Identifier id;
        final float step;
        boolean going;

        Tune(Identifier id, float fade, boolean loop) {
            super(SoundEvent.createVariableRangeEvent(id), SoundSource.MUSIC, SoundInstance.createUnseededRandom());
            this.id = id;
            step = fade <= 0 ? 1 : 1 / (fade * 20);
            volume = fade <= 0 ? 1 : 0;
            looping = loop;
            delay = 0;
            relative = true;
            attenuation = Attenuation.NONE;
        }

        @Override
        public boolean canStartSilent() {
            return true;
        }

        @Override
        public void tick() {}

        /** Louder, or quieter when something else has come. False once it is gone. */
        boolean fade(float leave) {
            volume = going ? Math.max(0, volume - leave) : Math.min(1, volume + step);
            if (going && volume <= 0) stop();
            return !isStopped();
        }

        boolean looping() {
            return looping;
        }

        float loud() {
            return volume;
        }
    }

    private static final List<Tune> ALL = new ArrayList<>();
    private static Tune now;
    private static boolean still;                          // whether the music of the game has to be
    private static float leave = 1;
    private static int ticks;

    private Tunes() {}

    static void register() {
        ClientTickEvents.END_CLIENT_TICK.register(Tunes::tick);
    }

    static void receive(MusicPayload p) {
        still = !p.own();
        Identifier id = p.sound().orElse(null);
        if (p.fade() > 0 || id == null) {
            leave = p.fade() <= 0 ? 1 : 1 / (p.fade() * 20);
            for (Tune t : ALL) t.going = true;
        }                                                  // without a fade it is the next track, and the last one just ends
        now = id == null ? null : new Tune(id, p.fade(), p.loop());
        if (now == null) return;
        ALL.add(now);
        Minecraft.getInstance().getSoundManager().play(now);
    }

    static void clear() {
        for (Tune t : ALL) Minecraft.getInstance().getSoundManager().stop(t);
        ALL.clear();
        now = null;
        still = false;
    }

    private static void tick(Minecraft client) {
        if (client.level == null || client.isPaused()) return;
        boolean look = ++ticks % 20 == 0;
        if (still && look) client.getMusicManager().stopPlaying();
        ALL.removeIf(t -> !t.fade(leave) || t != now && look && !client.getSoundManager().isActive(t));
        if (look && now != null && now.looping() && !client.getSoundManager().isActive(now)) {      // the sounds were loaded again, or the player came into another world
            Tune again = new Tune(now.id, 0, true);
            ALL.remove(now);
            ALL.add(again);
            now = again;
            client.getSoundManager().play(again);
        }
    }

    /** For the lab. */
    static JsonObject report() {
        JsonObject o = new JsonObject();
        o.addProperty("still", still);
        o.addProperty("now", now == null ? null : now.id.toString());
        for (Tune t : ALL) o.addProperty((t == now ? "" : "before ") + t.id, t.loud());
        return o;
    }
}
