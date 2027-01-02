package mcforall.runtime.behavior;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.mojang.serialization.DynamicOps;
import com.mojang.serialization.JsonOps;
import mcforall.runtime.lab.Guest;
import net.minecraft.core.Holder;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.nbt.Tag;
import net.minecraft.network.chat.Component;
import net.minecraft.network.chat.ComponentSerialization;
import net.minecraft.resources.Identifier;
import net.minecraft.server.dialog.Dialog;
import net.minecraft.server.level.ServerPlayer;

import java.util.List;

/** Shows one page of a conversation as a dialog of the game, which Geyser turns into a form for Bedrock players. Before 1.21.6 there were none. */
public final class TalkScreen {
    /** The answer to a dialog comes back under this name. */
    public static final Identifier ANSWER = Identifier.fromNamespaceAndPath("mcforall", "talk");
    private static final int WIDE = 300;

    private TalkScreen() {}

    static void open(ServerPlayer p, Component title, Component text, List<Component> choices, int token) {
        DynamicOps<JsonElement> ops = p.registryAccess().createSerializationContext(JsonOps.INSTANCE);
        JsonObject dialog = new JsonObject(), body = new JsonObject();
        dialog.addProperty("type", choices.isEmpty() ? "minecraft:notice" : "minecraft:multi_action");
        dialog.add("title", json(ops, title));
        dialog.addProperty("pause", false);
        body.addProperty("type", "minecraft:plain_message");
        body.add("contents", json(ops, text));
        body.addProperty("width", WIDE);
        dialog.add("body", body);
        if (!choices.isEmpty()) {
            JsonArray actions = new JsonArray();
            for (int i = 0; i < choices.size(); i++) {
                JsonObject button = new JsonObject(), action = new JsonObject();
                button.add("label", json(ops, choices.get(i)));
                button.addProperty("width", WIDE);
                action.addProperty("type", "minecraft:custom");
                action.addProperty("id", ANSWER.toString());
                JsonObject said = new JsonObject();                    // Geyser only sends back an answer that is a compound
                said.addProperty("choice", token + " " + i);
                action.add("payload", said);
                button.add("action", action);
                actions.add(button);
            }
            dialog.add("actions", actions);
            dialog.addProperty("columns", 1);
        }
        if (p instanceof Guest g) {
            g.titled(title.getString());
            g.page(choices, token);
        }
        p.openDialog(Holder.direct(Dialog.DIRECT_CODEC.parse(ops, dialog).getOrThrow(e -> new IllegalStateException("[MCForAll] a page of a conversation: " + e))));
    }

    private static JsonElement json(DynamicOps<JsonElement> ops, Component c) {
        return ComponentSerialization.CODEC.encodeStart(ops, c).getOrThrow();
    }

    /** What a client sent back. */
    public static void answered(ServerPlayer p, Tag payload) {
        String[] parts = (payload instanceof CompoundTag c ? c.getStringOr("choice", "") : "").split(" ");
        try {
            if (parts.length == 2) Talk.chosen(p, Integer.parseInt(parts[0]), Integer.parseInt(parts[1]));
        } catch (NumberFormatException e) {
            mcforall.runtime.McForAll.LOGGER.debug("[MCForAll] {} sent an answer that is none", p.getUUID());
        }
    }
}
