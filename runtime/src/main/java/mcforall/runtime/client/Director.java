package mcforall.runtime.client;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import mcforall.runtime.fx.CameraPath;
import mcforall.runtime.fx.EffectDefinition;
import mcforall.runtime.fx.Effects;
import mcforall.runtime.fx.Part;
import mcforall.runtime.fx.PartPayload;
import net.minecraft.client.CameraType;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.components.toasts.SystemToast;
import net.minecraft.client.multiplayer.ClientLevel;
import net.minecraft.client.player.LocalPlayer;
import net.minecraft.network.chat.Component;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.phys.Vec3;

import java.util.HashMap;
import java.util.Locale;
import java.util.Map;

/** Takes the camera, the controls or parts of the screen for a while when the server says so, and always gives them back: in time, at a death and in another world. */
public final class Director {
    /** {@code off}: from the entity to the place of the effect. {@code from}: where the camera was, known at the first frame. */
    private static final class Film {
        final Part.Camera camera;
        final float since, yaw, scale;
        final Vec3 at, off;
        final Entity on;
        CameraPath.Pose from;

        Film(Part.Camera camera, PartPayload p, LocalPlayer player) {
            this.camera = camera;
            since = now() - p.late();
            yaw = p.yaw();
            scale = p.scale();
            Entity found = p.on() == 0 ? null : player.level().getEntity(p.on() - 1);
            on = camera.ofViewer() ? player : found;
            at = camera.ofViewer() ? player.position() : p.at();
            off = on == null ? Vec3.ZERO : at.subtract(on.position());
        }
    }

    private static final Map<String, Float> HIDDEN = new HashMap<>();
    private static int ticks;
    private static ClientLevel world;
    private static Film film;
    private static CameraType view, before;
    private static float viewed, noLook, noWalk;

    private Director() {}

    /** Seconds, that stand still when the game does. */
    static float now() {
        return (ticks + Minecraft.getInstance().getDeltaTracker().getGameTimeDeltaPartialTick(true)) / 20f;
    }

    static void receive(PartPayload p) {
        EffectDefinition d = Effects.get(p.effect());
        Minecraft mc = Minecraft.getInstance();
        if (p.part() < 0) clear();
        if (p.part() < 0 || d == null || p.part() >= d.parts().size() || mc.player == null) return;
        switch (d.parts().get(p.part())) {
            case Part.Shake s -> Shake.start(s, p.strength());
            case Part.Flash f -> Cover.start(f, p.strength());
            case Part.Fade f -> Cover.start(f, p.late());
            case Part.Camera c -> film = new Film(c, p, mc.player);
            case Part.View v -> {
                view = CameraType.valueOf(v.of().equals("third_person") ? "THIRD_PERSON_BACK" : v.of().toUpperCase(Locale.ROOT));
                viewed = now() + v.seconds() - p.late();
            }
            case Part.Lock l -> {
                if (l.look()) noLook = Math.max(noLook, now() + l.seconds() - p.late());
                if (l.walk()) noWalk = Math.max(noWalk, now() + l.seconds() - p.late());
            }
            case Part.Hide h -> h.what().forEach(w -> HIDDEN.merge(w, now() + h.seconds() - p.late(), Math::max));
            case Part.Toast t -> SystemToast.add(mc.gui.toastManager(), new SystemToast.SystemToastId(), Component.literal(t.title()), t.text().isEmpty() ? null : Component.literal(t.text()));
            default -> {}
        }
        direct();
    }

    static void tick(ClientLevel level) {
        ticks++;
        LocalPlayer player = Minecraft.getInstance().player;
        if (level != world || player == null || player.isDeadOrDying()) clear();
        world = level;
        HIDDEN.values().removeIf(until -> until < now());
        if (view != null && viewed < now()) view = null;
        if (film != null && now() - film.since > film.camera.scene() + film.camera.back()) film = null;
        direct();
    }

    /** The way of looking that the player chose comes back when nothing asks for another. A camera of ours counts as one from behind: that shows the player and no hand. */
    private static void direct() {
        var options = Minecraft.getInstance().options;
        CameraType wanted = film != null ? CameraType.THIRD_PERSON_BACK : view;
        if (wanted == null) {
            if (before != null) options.setCameraType(before);
            before = null;
            return;
        }
        if (before == null) before = options.getCameraType();
        if (options.getCameraType() != wanted) options.setCameraType(wanted);
    }

    static void clear() {
        film = null;
        view = null;
        noLook = noWalk = 0;
        HIDDEN.clear();
        Shake.clear();
        Cover.clear();
        direct();
    }

    /** Where the camera has to be instead, or null. Given is where the game puts it. */
    public static CameraPath.Pose camera(Vec3 at, float yaw, float pitch, float partial) {
        LocalPlayer player = Minecraft.getInstance().player;
        if (film == null || player == null) return null;
        CameraPath.Pose eyes = (view != null ? view : before).isFirstPerson() ? new CameraPath.Pose(player.getEyePosition(partial), player.getViewYRot(partial), player.getViewXRot(partial))
                : new CameraPath.Pose(at, yaw, pitch);
        if (film.from == null) film.from = eyes;
        Vec3 origin = film.camera.follow() && film.on != null && !film.on.isRemoved() ? film.on.getPosition(partial).add(film.off) : film.at;
        return CameraPath.at(film.camera, now() - film.since, origin, film.yaw, film.scale, film.from, eyes, player.level(), player);
    }

    public static boolean holdsHead() {
        return noLook > now();
    }

    public static boolean holdsFeet() {
        return noWalk > now();
    }

    /** Whether a part of the HUD is hidden, by the names of {@code fx.hide}. */
    public static boolean hides(String part) {
        return !HIDDEN.isEmpty() && HIDDEN.containsKey(part);
    }

    /** For the test lab. */
    static JsonObject report() {
        Minecraft mc = Minecraft.getInstance();
        JsonObject o = new JsonObject();
        JsonArray hidden = new JsonArray();
        HIDDEN.keySet().stream().sorted().forEach(hidden::add);
        o.addProperty("covered", Cover.covered());
        o.addProperty("view", mc.options.getCameraType().name().toLowerCase(Locale.ROOT));
        o.addProperty("film", film != null);
        o.addProperty("no_look", holdsHead());
        o.addProperty("no_walk", holdsFeet());
        o.addProperty("shakes", Shake.now() != null);
        o.add("hidden", hidden);
        return o;
    }
}
