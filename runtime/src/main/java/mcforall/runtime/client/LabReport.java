package mcforall.runtime.client;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import mcforall.runtime.CarriedMob;
import mcforall.runtime.McForAll;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientTickEvents;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.components.AbstractButton;
import net.minecraft.client.gui.components.events.ContainerEventHandler;
import net.minecraft.client.gui.components.events.GuiEventListener;
import net.minecraft.client.gui.screens.Screen;
import net.minecraft.client.gui.screens.inventory.AbstractContainerScreen;
import net.minecraft.client.gui.screens.inventory.MerchantScreen;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.inventory.ChestMenu;
import net.minecraft.world.inventory.Slot;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;

/**
 * For the test lab (-Dmcforall.lab=file): writes what this client itself knows about nearby entities, four times a second.
 * Without a graphics card drawing takes whole processor cores. So it only draws as many frames as the file beside it (.awake)
 * says, until the time of that file; the lab puts that forward while somebody looks.
 */
final class LabReport {
    private static final java.util.Deque<String> CHAT = new java.util.ArrayDeque<>();
    private static int said;                             // how many lines of chat there were, also those that are no longer in the list
    private static final int ASLEEP = 3;                   // frames per second
    private static long until;
    private static int frames = ASLEEP;

    private LabReport() {}

    static void start(String file) {
        Path out = Path.of(file), awake = Path.of(file + ".awake");
        net.fabricmc.fabric.api.client.message.v1.ClientReceiveMessageEvents.ALLOW_GAME.register((text, overlay) -> {
            if (overlay) return true;
            CHAT.addLast(text.getString());
            said++;
            if (CHAT.size() > 20) CHAT.removeFirst();
            return false;                                  // not on the photos
        });
        Path frames = Path.of(file + ".frames");
        ClientTickEvents.END_CLIENT_TICK.register(client -> mcforall.runtime.lab.Frames.look(frames));
        ClientTickEvents.END_CLIENT_TICK.register(client -> client.getFramerateLimitTracker().setFramerateLimit(speed(awake)));
        ClientTickEvents.END_CLIENT_TICK.register(client -> {
            if (client.level == null || client.player == null || client.player.tickCount % 5 != 0) return;
            try {
                Path tmp = out.resolveSibling(out.getFileName() + ".tmp");
                Files.writeString(tmp, report(client).toString());
                Files.move(tmp, out, StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
            } catch (IOException e) {
                McForAll.LOGGER.warn("[MCForAll] lab report: {}", e.toString());
            }
        });
    }

    private static int speed(Path awake) {
        long time = awake.toFile().lastModified();
        if (time != until) {
            until = time;
            try {
                frames = Integer.parseInt(Files.readString(awake).trim());
            } catch (IOException | NumberFormatException e) {
                frames = 30;
            }
        }
        return until > System.currentTimeMillis() ? frames : ASLEEP;
    }

    private static JsonObject report(Minecraft client) {
        JsonObject root = new JsonObject();
        root.addProperty("tick", client.level.getGameTime());
        root.add("player", describe(client.player));
        root.addProperty("fog", Haze.amount());
        root.addProperty("light", client.level.getBrightness(net.minecraft.world.level.LightLayer.BLOCK, net.minecraft.core.BlockPos.containing(client.player.getEyePosition())));
        root.addProperty("effects", EffectPlayer.running());
        root.addProperty("effects_started", EffectPlayer.started());
        root.add("screen", Director.report());
        root.add("open", open(client));
        root.add("statuses", StatusHud.report());
        root.add("music", Tunes.report());
        root.add("words", words(client));
        root.addProperty("fps", client.getFps());
        root.addProperty("aims_at", client.crosshairPickEntity == null ? null : client.crosshairPickEntity.getId() + "");
        root.addProperty("block", client.hitResult instanceof net.minecraft.world.phys.BlockHitResult hit && hit.getType() == net.minecraft.world.phys.HitResult.Type.BLOCK
                ? client.level.getBlockState(hit.getBlockPos()).toString() : null);
        JsonArray entities = new JsonArray();
        for (Entity e : client.level.entitiesForRendering()) {
            if (e != client.player) entities.add(describe(e));
        }
        root.add("entities", entities);
        return root;
    }

    /** What stands on the screen without opening one: the list at the side, the bars at the top, and the last things in the chat. */
    private static JsonObject words(Minecraft client) {
        JsonObject o = new JsonObject();
        JsonArray side = new JsonArray(), bars = new JsonArray(), chat = new JsonArray();
        net.minecraft.world.scores.Scoreboard all = client.level.getScoreboard();
        net.minecraft.world.scores.Objective shown = all.getDisplayObjective(net.minecraft.world.scores.DisplaySlot.SIDEBAR);
        if (shown != null) {
            side.add(shown.getDisplayName().getString());
            all.listPlayerScores(shown).stream().filter(s -> !s.isHidden()).sorted(java.util.Comparator.comparingInt(s -> -s.value())).forEach(s -> side.add(s.ownerName().getString()));
        }
        ((mcforall.runtime.mixin.client.BossHealthOverlayAccessor) client.gui.hud.getBossOverlay()).mcforall$events().values().forEach(b -> {
            JsonArray bar = new JsonArray();
            bar.add(b.getName().getString());
            bar.add(b.getProgress());
            bars.add(bar);
        });
        CHAT.forEach(chat::add);
        o.add("side", side);
        o.add("bars", bars);
        o.add("chat", chat);
        o.addProperty("said", said);
        return o;
    }

    /** The screen that is open, with the middle of each button and slot in pixels of the window. */
    private static JsonObject open(Minecraft client) {
        Screen screen = client.gui.screen();
        if (screen == null) return null;
        double scale = client.getWindow().getGuiScale();
        JsonObject o = new JsonObject();
        JsonArray buttons = new JsonArray(), slots = new JsonArray();
        String kind = screen instanceof MerchantScreen ? "Merchant" : screen instanceof AbstractContainerScreen<?> ? "Container" : "Screen";
        o.addProperty("kind", kind);
        o.addProperty("title", screen.getTitle().getString());
        buttons(screen, scale, buttons);
        if (screen instanceof AbstractContainerScreen<?> chest) {
            int wide = screen instanceof MerchantScreen ? 276 : 176, high = chest.getMenu() instanceof ChestMenu m ? 114 + m.getRowCount() * 18 : 166;
            for (Slot s : chest.getMenu().slots) slots.add(place(s.hasItem() ? s.getItem().getHoverName().getString() : "", (screen.width - wide) / 2 + s.x + 8, (screen.height - high) / 2 + s.y + 8, scale));
        }
        o.add("buttons", buttons);
        o.add("slots", slots);
        return o;
    }

    private static void buttons(ContainerEventHandler in, double scale, JsonArray out) {
        for (GuiEventListener c : in.children()) {
            if (c instanceof AbstractButton b && b.visible) out.add(place(b.getMessage().getString(), b.getX() + b.getWidth() / 2.0, b.getY() + b.getHeight() / 2.0, scale));
            else if (c instanceof ContainerEventHandler more) buttons(more, scale, out);
        }
    }

    private static JsonArray place(String text, double x, double y, double scale) {
        JsonArray out = new JsonArray();
        out.add(text);
        out.add(x * scale);
        out.add(y * scale);
        return out;
    }

    private static JsonObject describe(Entity e) {
        JsonObject o = new JsonObject();
        o.addProperty("id", e.getId());
        o.addProperty("type", BuiltInRegistries.ENTITY_TYPE.getKey(e.getType()).toString());
        o.addProperty("class", e.getClass().getSimpleName());
        o.addProperty("x", e.getX());
        o.addProperty("y", e.getY());
        o.addProperty("z", e.getZ());
        o.addProperty("yaw", e.getYRot());
        o.addProperty("width", e.getBbWidth());
        o.addProperty("height", e.getBbHeight());
        o.addProperty("vehicle", e.getVehicle() == null ? null : e.getVehicle().getId());
        if (e instanceof CarriedMob m) {
            o.addProperty("base", m.clipState().base());
            o.addProperty("action", m.clipState().action());
            o.addProperty("sequence", m.clipState().sequence());
            o.addProperty("variant", m.variant());
            o.addProperty("pose", m.clipState().pose());
            o.addProperty("hurt", m.hurtTime);
            o.addProperty("health", m.getHealth());
            JsonArray parts = new JsonArray();
            for (mcforall.runtime.BodyPart p : m.parts()) {
                JsonObject q = new JsonObject();
                q.addProperty("id", p.getId());
                q.addProperty("name", p.name);
                q.addProperty("x", p.getX());
                q.addProperty("y", p.getY() + p.getBbHeight() / 2);
                q.addProperty("z", p.getZ());
                q.addProperty("width", p.getBbWidth());
                q.addProperty("height", p.getBbHeight());
                parts.add(q);
            }
            o.add("parts", parts);
            JsonObject locators = new JsonObject();        // where its effects come out as it is drawn here
            for (String name : new java.util.TreeSet<>(m.definition().rig().locators.keySet())) {
                net.minecraft.world.phys.Vec3 at = m.locator(name);
                if (at == null) continue;
                JsonArray place = new JsonArray();
                place.add(at.x);
                place.add(at.y);
                place.add(at.z);
                locators.add(name, place);
            }
            o.add("locators", locators);
            if (m.sway() != null) {
                o.addProperty("roll", m.sway().roll());
                o.addProperty("nose", m.sway().pitch());
            }
            CarriedMob.Cut cut = m.pose() == null ? null : m.cut();
            if (cut != null) {
                JsonArray gate = new JsonArray();             // where it is cut off now
                for (double v : new double[]{cut.at().x, cut.at().y, cut.at().z, cut.way().x, cut.way().y, cut.way().z}) gate.add(v);
                o.add("gate", gate);
            }
        }
        return o;
    }
}
