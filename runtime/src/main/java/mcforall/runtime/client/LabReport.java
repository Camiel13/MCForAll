package mcforall.runtime.client;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import mcforall.runtime.CarriedMob;
import mcforall.runtime.McForAll;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientTickEvents;
import net.minecraft.client.Minecraft;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.world.entity.Entity;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;

/** For the test lab (-Dmcforall.lab=file): writes what this client itself knows about nearby entities, four times a second. */
final class LabReport {
    private LabReport() {}

    static void start(String file) {
        Path out = Path.of(file);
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

    private static JsonObject report(Minecraft client) {
        JsonObject root = new JsonObject();
        root.addProperty("tick", client.level.getGameTime());
        root.add("player", describe(client.player));
        root.addProperty("fog", Haze.amount());
        root.addProperty("light", client.level.getBrightness(net.minecraft.world.level.LightLayer.BLOCK, net.minecraft.core.BlockPos.containing(client.player.getEyePosition())));
        root.addProperty("effects", EffectPlayer.running());
        root.addProperty("effects_started", EffectPlayer.started());
        root.addProperty("fps", client.getFps());
        root.addProperty("aims_at", client.crosshairPickEntity == null ? null : client.crosshairPickEntity.getId() + "");
        JsonArray entities = new JsonArray();
        for (Entity e : client.level.entitiesForRendering()) {
            if (e != client.player) entities.add(describe(e));
        }
        root.add("entities", entities);
        return root;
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
        }
        return o;
    }
}
