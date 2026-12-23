package mcforall.runtime.behavior;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import net.minecraft.network.chat.Component;
import net.minecraft.network.chat.MutableComponent;
import net.minecraft.server.level.ServerPlayer;

/** Text for one player: a string, or one for each language with English for the rest. The server chooses, so that every client can read it. */
final class Words {
    private Words() {}

    static MutableComponent of(JsonElement text, ServerPlayer p) {
        if (!(text instanceof JsonObject all)) return Component.literal(text.getAsString());
        JsonElement own = all.get(p.clientInformation().language());
        return Component.literal((own != null ? own : all.get("en_us")).getAsString());
    }
}
