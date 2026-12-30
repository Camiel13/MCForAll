package mcforall.runtime.behavior;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import mcforall.runtime.Scores;
import net.minecraft.network.chat.Component;
import net.minecraft.network.chat.MutableComponent;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.entity.player.Player;

import java.util.List;
import java.util.Locale;
import java.util.function.ToIntFunction;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.stream.Collectors;

/**
 * Text for one player: a string, or one for each language with English for the rest. The server chooses, so that every client can read it. Numbers stand in it by name:
 * "{score.my_mod.tasks}", "{time world.my_mod.left}" as minutes and seconds, "{best score.my_mod.points}" for who has the most, and "{player}".
 */
public final class Words {
    private static final Pattern NUMBER = Pattern.compile("\\{(?:(best|time) )?((?:score|team|world)\\.[a-z0-9_.-]+)}|\\{player}");

    private static final Pattern OWN = Pattern.compile("\\{(time )?([a-z][a-z0-9_]*(?:\\.[a-z][a-z0-9_]*)?)}");       // those of players and the server have the name of their mod in them, and so one dot more

    private Words() {}

    public static MutableComponent of(JsonElement text, ServerPlayer p) {
        return of(text, p, p);
    }

    /** As it stands there in a language such as "nl_nl", without numbers in it. */
    public static String in(JsonElement text, String language) {
        if (!(text instanceof JsonObject all)) return text.getAsString();
        return (all.has(language) ? all.get(language) : all.get("en_us")).getAsString();
    }

    /** {@code about}: whose name and numbers are in it. */
    public static MutableComponent of(JsonElement text, ServerPlayer reader, Player about) {
        String said = in(text, reader.clientInformation().language());
        return Component.literal(said.indexOf('{') < 0 ? said : filled(said, reader.level().getServer(), about));
    }

    /** The same with numbers of a creature in it, "{fed}" and "{time left}", besides those of the player who reads it. */
    static MutableComponent of(JsonElement text, ServerPlayer reader, ToIntFunction<String> own) {
        String said = OWN.matcher(in(text, reader.clientInformation().language())).replaceAll(m -> m.group().equals("{player}") ? Matcher.quoteReplacement(m.group())
                : m.group(1) == null ? String.valueOf(own.applyAsInt(m.group(2))) : time(own.applyAsInt(m.group(2))));
        return Component.literal(filled(said, reader.level().getServer(), reader));
    }

    /** Say it in the chat of one player. Nothing for null. */
    public static void tell(JsonElement text, Player to, Player about) {
        if (text != null && !text.isJsonNull() && to instanceof ServerPlayer p) p.sendSystemMessage(of(text, p, about));
    }

    private static String filled(String said, MinecraftServer server, Player about) {
        return NUMBER.matcher(said).replaceAll(m -> Matcher.quoteReplacement(m.group(2) == null ? about.getName().getString()
                : "best".equals(m.group(1)) ? best(server, m.group(2))
                : "time".equals(m.group(1)) ? time(Scores.get(server, m.group(2), about))
                : String.valueOf(Scores.get(server, m.group(2), about))));
    }

    private static String time(int seconds) {
        return String.format(Locale.ROOT, "%s%d:%02d", seconds < 0 ? "-" : "", Math.abs(seconds) / 60, Math.abs(seconds) % 60);
    }

    /** Who has the most of it, all of them when it is the same; nobody with 0. */
    private static String best(MinecraftServer server, String name) {
        List<ServerPlayer> all = server.getPlayerList().getPlayers();
        int most = all.stream().mapToInt(p -> Scores.get(server, name, p)).max().orElse(0);
        return most <= 0 ? "-" : all.stream().filter(p -> Scores.get(server, name, p) == most).map(p -> p.getName().getString()).sorted().collect(Collectors.joining(", "));
    }
}
