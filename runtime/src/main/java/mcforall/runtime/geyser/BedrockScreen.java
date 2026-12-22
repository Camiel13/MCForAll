package mcforall.runtime.geyser;

import mcforall.runtime.fx.CameraPath;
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
import java.util.HashMap;
import java.util.Locale;
import java.util.Map;
import java.util.UUID;

/**
 * The screens of Bedrock players, by the camera of Geyser's API: the same parts as {@code Director} plays on a Java client. The server keeps the time, because Bedrock
 * itself never gives a camera back.
 */
final class BedrockScreen {
    private static final UUID OWNER = UUID.nameUUIDFromBytes("mcforall".getBytes());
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
        CameraPerspective view;
        long viewed, noLook, noWalk;
        Film film;

        Held(ServerPlayer player) {
            this.player = player;
            level = player.level();
        }

        boolean empty() {
            return hidden.isEmpty() && view == null && noLook == 0 && noWalk == 0 && film == null;
        }
    }

    /** {@code sent}: how many shots began; one more than there are when it is on its way back. {@code next}: the tick of the next. {@code bend}: until when it goes in small steps,
     * and {@code after}: when the shot after that begins. */
    private static final class Film {
        Part.Camera camera;
        Vec3 at, off;
        Entity on;
        CameraPath.Pose from;
        float yaw, scale;
        long since, next, bend, after;
        int sent;
    }

    private final Map<UUID, Held> held = new HashMap<>();

    BedrockScreen() {
        ServerTickEvents.END_SERVER_TICK.register(server -> held.values().removeIf(h -> {
            GeyserConnection c = BedrockEffects.connection(h.player);
            if (c == null || h.player.hasDisconnected()) return true;
            boolean gone = !h.player.isAlive() || h.player.level() != h.level;
            keep(h, c, gone ? Long.MAX_VALUE : now(h.player));
            return h.empty();
        }));
    }

    private static long now(ServerPlayer player) {
        return player.level().getServer().getTickCount();
    }

    void show(ServerPlayer player, GeyserConnection c, Part.Screen part, Vec3 at, float yaw, float scale, float strength, Entity on) {
        long now = now(player);
        CameraData camera = c.camera();
        Held h = held.computeIfAbsent(player.getUUID(), id -> new Held(player));
        if (h.player != player || h.level != player.level()) held.put(player.getUUID(), h = new Held(player));
        switch (part) {
            case Part.Shake s -> {
                if (!s.way().equals("turn")) camera.shakeCamera(Math.min(strength * (s.way().equals("move") ? 1f : 0.6f), 4f), s.seconds(), CameraShake.POSITIONAL);
                if (!s.way().equals("move")) camera.shakeCamera(Math.min(strength * (s.way().equals("turn") ? 1f : 0.4f), 4f), s.seconds(), CameraShake.ROTATIONAL);
            }
            case Part.Fade f -> camera.sendCameraFade(CameraFade.builder().color(new Color(f.color())).fadeInSeconds(f.into()).fadeHoldSeconds(f.hold()).fadeOutSeconds(f.out()).build());
            case Part.View v -> {
                h.view = CameraPerspective.valueOf(v.of().toUpperCase(Locale.ROOT));
                h.viewed = now + ticks(v.seconds());
                if (h.film == null) camera.forceCameraPerspective(h.view);
            }
            case Part.Lock l -> {
                if (l.look()) {
                    h.noLook = Math.max(h.noLook, now + ticks(l.seconds()));
                    camera.lockCamera(true, OWNER);
                }
                if (l.walk()) {
                    h.noWalk = Math.max(h.noWalk, now + ticks(l.seconds()));
                    c.entities().lockMovement(true, OWNER);
                }
            }
            case Part.Hide hide -> {
                for (String name : hide.what()) {
                    GuiElement element = HUD.get(name);
                    if (element == null) continue;
                    h.hidden.merge(element, now + ticks(hide.seconds()), Math::max);
                    camera.hideElement(element);
                }
            }
            case Part.Toast t -> c.sendToast(t.title(), t.text());
            case Part.Camera film -> {
                Film f = h.film = new Film();
                f.camera = film;
                f.on = film.ofViewer() ? player : on;
                f.at = film.ofViewer() ? player.position() : at;
                f.off = f.on == null ? Vec3.ZERO : f.at.subtract(f.on.position());
                f.from = eyes(player);
                f.yaw = yaw;
                f.scale = scale;
                f.since = f.next = now;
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

    /** Gives back whatever is over. */
    private static void keep(Held h, GeyserConnection c, long now) {
        CameraData camera = c.camera();
        h.hidden.entrySet().removeIf(e -> {
            if (e.getValue() > now) return false;
            camera.resetElement(e.getKey());
            return true;
        });
        if (h.noLook > 0 && h.noLook <= now) {
            camera.lockCamera(false, OWNER);
            h.noLook = 0;
        }
        if (h.noWalk > 0 && h.noWalk <= now) {
            c.entities().lockMovement(false, OWNER);
            h.noWalk = 0;
        }
        boolean looked = h.view != null && h.viewed <= now;
        if (looked) h.view = null;
        if (h.film != null) roll(h, c, now);
        else if (looked) camera.clearCameraInstructions();
    }

    /** The next place of the camera, when it is time. Bedrock itself moves between two shots; a camera that goes along gets a new place every few ticks. */
    private static void roll(Held h, GeyserConnection c, long now) {
        Film f = h.film;
        if (now < f.next) return;
        float t = (now - f.since) / 20f, end = f.camera.scene() + f.camera.back();
        if (now == Long.MAX_VALUE || t >= end - 0.01f) {
            h.film = null;
            c.camera().clearCameraInstructions();
            if (h.view != null) c.camera().forceCameraPerspective(h.view);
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
        // The first one of a cut has no way to go
        if (pose != null) send(c, pose, f.camera.follow() && f.sent++ == 0 && f.camera.shots().getFirst().seconds() == 0 ? 0 : STEP / 20f, "linear");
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
