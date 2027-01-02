package mcforall.runtime.geyser;

import mcforall.runtime.behavior.Words;
import mcforall.runtime.fx.CameraPath;
import mcforall.runtime.fx.Grip;
import mcforall.runtime.fx.Part;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.level.Level;
import net.minecraft.world.phys.Vec3;
import org.cloudburstmc.math.vector.Vector3f;
import org.geysermc.geyser.api.bedrock.camera.CameraData;
import org.geysermc.geyser.api.bedrock.camera.CameraEaseType;
import org.geysermc.geyser.api.bedrock.camera.CameraFade;
import org.geysermc.geyser.api.bedrock.camera.CameraPerspective;
import org.geysermc.geyser.api.bedrock.camera.CameraPosition;
import org.geysermc.geyser.api.bedrock.camera.CameraShake;
import org.geysermc.geyser.api.bedrock.camera.GuiElement;
import org.geysermc.geyser.api.connection.GeyserConnection;

import java.awt.Color;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.UUID;

/**
 * The screens of Bedrock players, by the camera of Geyser's API: the same parts as {@code Director} plays on a Java client. The server keeps the time, because Bedrock
 * itself never gives a camera back.
 */
final class BedrockScreen {
    private static final UUID OWNER = UUID.nameUUIDFromBytes("mcforall".getBytes());
    private static final int ARRIVED = 3, AGAIN = 10;    // ticks after which a camera is given back that was on its way, and is given back once more
    /** In seconds. Geyser refuses a fade that is shorter. */
    static final float SHORTEST_FADE = 0.5f;
    private static final float LEAST = 0.005f;           // a shake that nobody sees
    private static final int HEARTS = 10;                // ticks that the health of who held them stays away after it let go
    private static final int STEP = 2;                   // ticks between two places of a camera that goes along with something, or in a bend
    private static final Map<String, GuiElement> HUD = Map.ofEntries(Map.entry("hotbar", GuiElement.HOTBAR), Map.entry("health", GuiElement.HEALTH), Map.entry("food", GuiElement.FOOD_BAR),
            Map.entry("armor", GuiElement.ARMOR), Map.entry("air", GuiElement.AIR_BUBBLES_BAR), Map.entry("experience", GuiElement.PROGRESS_BAR), Map.entry("crosshair", GuiElement.CROSSHAIR),
            Map.entry("effects", GuiElement.EFFECTS_BAR), Map.entry("mount", GuiElement.VEHICLE_HEALTH), Map.entry("item_name", GuiElement.ITEM_TEXT_POPUP), Map.entry("tips", GuiElement.TOOL_TIPS),
            Map.entry("touch", GuiElement.TOUCH_CONTROLS), Map.entry("paper_doll", GuiElement.PAPER_DOLL));

    /** What one player has now, and until which tick. */
    private static final class Held {
        final ServerPlayer player;
        final Level level;
        final Map<GuiElement, Long> hidden = new HashMap<>();
        final List<Blow> blows = new ArrayList<>();
        CameraPerspective view;
        Color cover;
        long viewed, covered, noLook, noWalk;
        Film film;
        Grip grip;                                       // a creature holds them, or did so just now

        Held(ServerPlayer player) {
            this.player = player;
            level = player.level();
        }

        boolean empty() {
            return hidden.isEmpty() && blows.isEmpty() && view == null && covered == 0 && noLook == 0 && noWalk == 0 && film == null && grip == null;
        }
    }

    /** A shake, that goes in pieces: see {@link Part.Shake#piece}. */
    private static final class Blow {
        final Part.Shake shake;
        final float strength;
        final long since;
        int next;                                        // the age at which the next piece begins
        float moves, turns;                              // how strong it is now, as Bedrock counts

        Blow(Part.Shake shake, float strength, long since) {
            this.shake = shake;
            this.strength = strength;
            this.since = since;
        }

        /** Sends the piece that begins now, if any. {@code others}: what shakes this player, also this one. Returns whether it is over. */
        boolean send(CameraData camera, long now, List<Blow> others) {
            int age = (int) (now - since), piece = shake.piece(), all = Math.max(1, Math.round(shake.seconds() * 20));
            if (age >= all) return true;
            if (age < next) return false;
            next = age + piece;
            float hard = strength * shake.part(age), lasts = Math.min(piece, all - age) / 20f, moving = 0, turning = 0;
            for (Blow b : others) {
                if (b == this) continue;
                moving += b.moves;
                turning += b.turns;
            }
            moves = shake.there(false, hard, moving);
            turns = shake.there(true, hard, turning);
            if (moves > LEAST) camera.shakeCamera(moves, lasts, CameraShake.POSITIONAL);
            if (turns > LEAST) camera.shakeCamera(turns, lasts, CameraShake.ROTATIONAL);
            return false;
        }
    }

    /** A camera to give back (once more) at that tick. By the name of the player, who may be somebody else by then as far as the game knows: a death makes a new one. */
    private record Back(UUID player, long at) {}

    /** {@code sent}: how many shots began; one more than there are when it is on its way back. {@code next}: the tick of the next. {@code bend}: until when it goes in small steps,
     * and {@code after}: when the shot after that begins. {@code cut}: the next place is no movement. */
    private static final class Film {
        Part.Camera camera;
        Vec3 at, off;
        Entity on;
        CameraPath.Pose from;
        float yaw, scale;
        long since, next, bend, after;
        int sent;
        boolean cut;
    }

    private final Map<UUID, Held> held = new HashMap<>();
    private final List<Back> backs = new ArrayList<>();

    BedrockScreen() {
        ServerTickEvents.END_SERVER_TICK.register(server -> {
            for (ServerPlayer p : server.getPlayerList().getPlayers()) if (p.isPassenger() && Grip.of(p) != null && BedrockEffects.connection(p) != null) of(p);
            held.values().removeIf(h -> {
                GeyserConnection c = BedrockEffects.connection(h.player);
                if (c == null || h.player.hasDisconnected()) return true;
                if (!h.player.isAlive() || h.player.level() != h.level) stop(h, c);
                else keep(h, c, now(h.player));
                return h.empty();
            });
            backs.removeIf(b -> {
                if (server.getTickCount() < b.at) return false;
                ServerPlayer player = server.getPlayerList().getPlayer(b.player);
                GeyserConnection c = player == null ? null : BedrockEffects.connection(player);
                Held h = held.get(b.player);
                if (c != null && (h == null || h.film == null)) back(h, c);
                return true;
            });
        });
    }

    private static long now(ServerPlayer player) {
        return player.level().getServer().getTickCount();
    }

    /** What the new scene does not hold as well is given back in the next tick. */
    void take(ServerPlayer player) {
        Held h = held.get(player.getUUID());
        if (h == null) return;
        long now = now(player);
        h.noLook = Math.min(h.noLook, now);
        h.noWalk = Math.min(h.noWalk, now);
        h.hidden.replaceAll((element, until) -> Math.min(until, now));
    }

    private Held of(ServerPlayer player) {
        Held h = held.computeIfAbsent(player.getUUID(), id -> new Held(player));
        if (h.player != player || h.level != player.level()) held.put(player.getUUID(), h = new Held(player));
        return h;
    }

    void show(ServerPlayer player, GeyserConnection c, Part.Screen part, Vec3 at, float yaw, float scale, float strength, Entity on, float late) {
        long now = now(player), began = now - Math.round(late * 20);
        CameraData camera = c.camera();
        Held h = of(player);
        switch (part) {
            case Part.Shake s -> {
                Blow blow = new Blow(s, strength, now);
                blow.send(camera, now, h.blows);
                h.blows.add(blow);
            }
            case Part.Fade f -> {
                float into = Math.max(0, f.into() - late), hold = Math.max(0, f.hold() - Math.max(0, late - f.into())), out = Math.min(f.out(), f.into() + f.hold() + f.out() - late);
                h.cover = new Color(f.color());
                h.covered = now + ticks(into + hold + out);
                if (into + hold + out >= SHORTEST_FADE) camera.sendCameraFade(CameraFade.builder().color(h.cover).fadeInSeconds(into).fadeHoldSeconds(hold).fadeOutSeconds(out).build());
            }
            case Part.View v -> {
                h.view = CameraPerspective.valueOf(v.of().toUpperCase(Locale.ROOT));
                h.viewed = began + ticks(v.seconds());
                if (h.film == null) camera.forceCameraPerspective(h.view);
            }
            case Part.Lock l -> {
                if (l.look()) h.noLook = Math.max(h.noLook, began + ticks(l.seconds()));
                if (l.walk()) h.noWalk = Math.max(h.noWalk, began + ticks(l.seconds()));
                lock(c, true, l.look(), l.walk());
            }
            case Part.Hide hide -> {
                for (String name : hide.what()) {
                    GuiElement element = HUD.get(name);
                    if (element == null) continue;
                    h.hidden.merge(element, began + ticks(hide.seconds()), Math::max);
                    camera.hideElement(element);
                }
            }
            case Part.Toast t -> c.sendToast(Words.in(t.title(), player.clientInformation().language()), Words.in(t.text(), player.clientInformation().language()));
            case Part.Camera film -> {
                Film f = h.film = new Film();
                f.camera = film;
                f.on = film.ofViewer() ? player : on;
                f.at = film.ofViewer() ? player.position() : at;
                f.off = f.on == null ? Vec3.ZERO : f.at.subtract(f.on.position());
                f.from = mcforall.runtime.fx.Scenes.from(player);
                f.yaw = yaw;
                f.scale = scale;
                f.since = began;
                f.next = now;
                f.cut = began < now || film.follow() && film.shots().getFirst().seconds() == 0;
                if (began < now && !film.follow()) halfway(f, now);
                roll(h, c, now);
            }
            default -> {}
        }
    }

    private static int ticks(float seconds) {
        return Math.max(1, Math.round(seconds * 20));
    }

    private static CameraPath.Pose eyes(ServerPlayer player) {
        return new CameraPath.Pose(player.getEyePosition(), player.getYRot(), player.getXRot());
    }

    /** For who comes in while the camera is somewhere on its way: to there at once, and from there on as for everybody. */
    private static void halfway(Film f, long now) {
        List<Part.Shot> shots = f.camera.shots();
        float until = 0;
        for (Part.Shot s : shots) {
            f.sent++;
            until += s.seconds() + s.hold();
            f.bend = f.since + Math.round((until - s.hold()) * 20);
            f.after = f.since + Math.round(until * 20);
            if (now < f.after) break;
        }
        if (now < f.after) f.bend = Math.max(f.bend, now + 1);
    }

    /**
     * Holds or lets go of the controls. Geyser sends the lock on looking at once and that on walking later from its own thread, each with what it knows of the other at that moment: from here the
     * last one could be the older, and then somebody stays locked. On that thread they come in the order in which they are asked.
     */
    private static void lock(GeyserConnection c, boolean on, boolean look, boolean walk) {
        Runnable both = () -> {
            if (look) c.camera().lockCamera(on, OWNER);
            if (walk) c.entities().lockMovement(on, OWNER);
        };
        BedrockEffects.inItsLoop(c, both);
    }

    /** Everything back at once. */
    void release(ServerPlayer player, GeyserConnection c) {
        Held h = held.remove(player.getUUID());
        if (h != null) stop(h, c);
    }

    private void stop(Held h, GeyserConnection c) {
        h.blows.clear();
        if (h.covered > now(h.player) && h.player.isAlive()) c.camera().sendCameraFade(CameraFade.builder().color(h.cover).fadeInSeconds(0f).fadeHoldSeconds(0f).fadeOutSeconds(SHORTEST_FADE).build());
        h.covered = 0;
        if (h.film != null || h.grip != null) {
            h.film = null;
            h.grip = null;
            // Bedrock forgets to give a camera back that is on its way (MCPE-181364). So that one first goes home, in a moment
            send(c, eyes(h.player), STEP / 20f, "linear");
            backs.add(new Back(h.player.getUUID(), now(h.player) + ARRIVED));
            backs.add(new Back(h.player.getUUID(), now(h.player) + AGAIN));
            h.view = null;
        }
        keep(h, c, Long.MAX_VALUE);
    }

    /** The camera is the player's own again, or looks the way that something else still asks for. */
    private static void back(Held h, GeyserConnection c) {
        c.camera().clearCameraInstructions();
        if (h != null && h.view != null) c.camera().forceCameraPerspective(h.view);
    }

    /** Gives back whatever is over. */
    private void keep(Held h, GeyserConnection c, long now) {
        CameraData camera = c.camera();
        h.hidden.entrySet().removeIf(e -> {
            if (e.getValue() > now) return false;
            camera.resetElement(e.getKey());
            return true;
        });
        boolean looks = h.noLook > 0 && h.noLook <= now, walks = h.noWalk > 0 && h.noWalk <= now;
        if (looks) h.noLook = 0;
        if (walks) h.noWalk = 0;
        if (looks || walks) lock(c, false, looks, walks);
        if (h.covered <= now) h.covered = 0;
        h.blows.removeIf(b -> b.send(camera, now, h.blows));
        boolean looked = h.view != null && h.viewed <= now;
        if (looked) h.view = null;
        if (h.film != null) {
            roll(h, c, now);
            h.grip = null;
        } else if (hang(h, c, now)) return;
        else if (looked) camera.clearCameraInstructions();
    }

    /** The camera of somebody whom a creature holds gets a new place every few ticks. Returns whether it has one. */
    private boolean hang(Held h, GeyserConnection c, long now) {
        if (now == Long.MAX_VALUE) return false;           // all of it is given back
        var mob = Grip.of(h.player);
        double t = now / 20.0;
        if (mob != null && (h.grip == null || h.grip.gone())) h.grip = new Grip(t);
        if (h.grip == null) return false;
        if (mob != null) {                                 // or the hearts of something large would cover half of the view
            if (!h.hidden.containsKey(GuiElement.VEHICLE_HEALTH)) c.camera().hideElement(GuiElement.VEHICLE_HEALTH);
            h.hidden.merge(GuiElement.VEHICLE_HEALTH, now + HEARTS, Math::max);
        }
        if (mob == null) h.grip.loose(t);
        if (h.grip.over(t)) {
            h.grip = null;
            back(h, c);
            backs.add(new Back(h.player.getUUID(), now + AGAIN));
        } else if (now % STEP == 0) {
            send(c, h.grip.at(t + STEP / 20.0, h.player.getEyePosition(), h.player.getYRot(), h.player.getXRot(), mob == null ? null : mob.getBoundingBox().getCenter(), mob == null ? 0 : mob.sight(),
                    Grip.room(h.player)), STEP / 20f, "linear");
        }
        return true;
    }

    /** The next place of the camera, when it is time. Bedrock itself moves between two shots; a camera that goes along gets a new place every few ticks. */
    private void roll(Held h, GeyserConnection c, long now) {
        Film f = h.film;
        if (now < f.next) return;
        float t = (now - f.since) / 20f, end = f.camera.scene() + f.camera.back();
        if (t >= end - 0.01f) {
            h.film = null;
            back(h, c);
            backs.add(new Back(h.player.getUUID(), now + AGAIN));       // its last movement may still go on there, and then this is lost
            return;
        }
        CameraPath.Pose eyes = eyes(h.player);
        if (f.camera.follow() || now < f.bend) {
            step(h, c, f, now, t, eyes);
            return;
        }
        boolean back = f.sent >= f.camera.shots().size();
        Part.Shot s = back ? null : f.camera.shots().get(f.sent);
        CameraPath.Pose last = f.sent == 0 ? f.from : CameraPath.pose(f.camera.shots().get(f.sent - 1), f.at, f.yaw, f.scale, h.level, h.player);
        CameraPath.Pose next = back ? eyes : CameraPath.pose(s, f.at, f.yaw, f.scale, h.level, h.player);
        float seconds = back ? f.camera.back() : s.seconds(), until = back ? end : 0;
        f.sent++;
        if (!back) for (Part.Shot done : f.camera.shots().subList(0, f.sent)) until += done.seconds() + done.hold();
        if (seconds > 0 && last.bends(next)) {
            f.bend = f.since + Math.round((until - (back ? 0 : s.hold())) * 20);
            f.after = f.since + Math.round(until * 20);
            step(h, c, f, now, t, eyes);
            return;
        }
        send(c, next, seconds, back ? "in_out_sine" : s.ease());
        f.next = f.since + Math.round(until * 20);
    }

    private static void step(Held h, GeyserConnection c, Film f, long now, float t, CameraPath.Pose eyes) {
        float end = f.camera.scene() + f.camera.back();
        Vec3 origin = f.camera.follow() && f.on != null && !f.on.isRemoved() ? f.on.position().add(f.off) : f.at;
        CameraPath.Pose pose = CameraPath.at(f.camera, Math.min(t + STEP / 20f, end - 0.001f), origin, f.yaw, f.scale, f.from, eyes, h.level, h.player);
        if (pose != null) send(c, pose, f.cut ? 0 : STEP / 20f, "linear");
        f.cut = false;
        f.next = !f.camera.follow() && now + STEP >= f.bend ? f.after : now + STEP;
    }

    private static void send(GeyserConnection c, CameraPath.Pose pose, float seconds, String ease) {
        Vec3 look = pose.ahead(10);
        CameraPosition.Builder b = CameraPosition.builder().position(Vector3f.from(pose.at().x, pose.at().y, pose.at().z)).facingPosition(Vector3f.from(look.x, look.y, look.z))
                .renderPlayerEffects(true).playerPositionForAudio(false);
        if (seconds > 0) b.easeSeconds(seconds).easeType(CameraEaseType.valueOf(ease.equals("linear") || ease.equals("spring") ? ease.toUpperCase(Locale.ROOT) : "EASE_" + ease.toUpperCase(Locale.ROOT)));
        c.camera().sendCameraPosition(b.build());
    }
}
