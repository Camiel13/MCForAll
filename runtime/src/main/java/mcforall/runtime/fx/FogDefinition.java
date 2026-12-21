package mcforall.runtime.fx;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import net.minecraft.resources.Identifier;

/**
 * One kind of fog as written by {@code mcfa build} in {@code mcforall/fogs/<name>.json}. {@code start, end}: blocks from the
 * eye. {@code blend}: seconds to change. {@code mist}: an effect over the floor of its zones, or null.
 */
public record FogDefinition(Identifier id, float red, float green, float blue, float start, float end, float blend, Identifier mist) {
    public static final int FORMAT = 1;

    public static FogDefinition parse(JsonObject json) {
        int format = json.get("format").getAsInt();
        if (format != FORMAT) {
            throw new IllegalArgumentException("fog format " + format + " does not fit this runtime (" + FORMAT
                    + "): rebuild the mod, or install the matching MCForAll version");
        }
        JsonArray c = json.getAsJsonArray("color");
        return new FogDefinition(Identifier.parse(json.get("id").getAsString()), c.get(0).getAsFloat(), c.get(1).getAsFloat(), c.get(2).getAsFloat(),
                json.get("start").getAsFloat(), json.get("end").getAsFloat(), json.get("blend").getAsFloat(),
                json.get("mist").isJsonNull() ? null : Identifier.parse(json.get("mist").getAsString()));
    }
}
