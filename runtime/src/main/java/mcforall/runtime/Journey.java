package mcforall.runtime;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;

import java.util.Locale;
import java.util.Set;

/** Bringing players somewhere, and back to where they came from: {@code rule.on(go=...)}. */
final class Journey {
    private static final String FROM = "mcforall.from+"; // a tag of the player, which the game saves and keeps after dying

    private Journey() {}

    /** {@code to}: a dimension and a place, or "back". False when there is no way there. */
    static boolean go(MinecraftServer server, ServerPlayer p, JsonElement to) {
        String from = p.entityTags().stream().filter(t -> t.startsWith(FROM)).findFirst().orElse(null);
        if (!(to instanceof JsonArray a)) {
            if (from == null) return false;
            p.removeTag(from);
            String[] s = from.substring(FROM.length()).split("\\+");
            return move(server, p, s[0] + ":" + s[1], Double.parseDouble(s[2]), Double.parseDouble(s[3]), Double.parseDouble(s[4]));
        }
        // From one place in a game to the next: "back" is where it all began
        if (from == null) p.addTag(FROM + String.format(Locale.ROOT, "%s+%.2f+%.2f+%.2f", p.level().dimension().identifier().toString().replace(':', '+'), p.getX(), p.getY(), p.getZ()));
        return move(server, p, a.get(0).getAsString(), a.get(1).getAsDouble(), a.get(2).getAsDouble(), a.get(3).getAsDouble());
    }

    private static boolean move(MinecraftServer server, ServerPlayer p, String dimension, double x, double y, double z) {
        ServerLevel level = server.getLevel(ResourceKey.create(Registries.DIMENSION, Identifier.parse(dimension)));
        if (level == null) {
            McForAll.LOGGER.error("[MCForAll] There is no dimension {} in this game", dimension);
            return false;
        }
        p.stopRiding();
        p.resetFallDistance();
        //? if >=1.21.3
        return p.teleportTo(level, x, y, z, Set.of(), p.getYRot(), p.getXRot(), true);
        //? else
        //~ return p.teleportTo(level, x, y, z, Set.of(), p.getYRot(), p.getXRot());
        //? end
    }
}
