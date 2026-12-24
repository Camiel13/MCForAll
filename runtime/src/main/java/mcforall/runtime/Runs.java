package mcforall.runtime;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.mojang.brigadier.exceptions.CommandSyntaxException;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.server.MinecraftServer;

import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

/**
 * The commands of {@code run=} in every mod. They go without output, so nobody would ever hear that one is wrong. That is why the game reads them all once when the server
 * starts, with the commands of the other mods there, and says in the log which ones it cannot read.
 */
final class Runs {
    private Runs() {}

    static void check(MinecraftServer server) {
        CarriedTypes.all().values().forEach(d -> check(server, d.id().toString(), d.behavior()));
        OwnBlocks.all().values().forEach(b -> check(server, b.kind.id().toString(), b.kind.does()));
        OwnItems.all().values().forEach(k -> k.does().forEach(a -> {
            if (a.deed().run() != null) tell(server, k.id().toString(), a.event(), a.deed().run());
        }));
    }

    private static void check(MinecraftServer server, String who, List<JsonObject> behaviors) {
        for (JsonObject b : behaviors) {
            Set<String> runs = new LinkedHashSet<>();
            find(b, runs);
            String when = b.has("event") ? b.get("event").getAsString() : b.get("type").getAsString();
            runs.forEach(run -> tell(server, who, when, run));
        }
    }

    /** Also inside: the steps of an attack, the choices of a conversation. */
    private static void find(JsonElement e, Set<String> runs) {
        if (e.isJsonArray()) for (JsonElement x : e.getAsJsonArray()) find(x, runs);
        if (e.isJsonObject()) e.getAsJsonObject().asMap().forEach((key, x) -> {
            if (key.equals("run") && x.isJsonPrimitive()) runs.add(x.getAsString());
            else find(x, runs);
        });
    }

    private static void tell(MinecraftServer server, String who, String when, String run) {
        String wrong = wrong(server, run);
        if (wrong != null) McForAll.LOGGER.error("[MCForAll] {} ({}) runs the command \"{}\", which cannot work, unless a mod that is not here brings it: {}", who, when, run, wrong);
    }

    /** What the game has against a command, or null. */
    static String wrong(MinecraftServer server, String run) {
        CommandSourceStack source = server.createCommandSourceStack().withSuppressedOutput();
        try {
            //? if >=26.4
            //~ server.getCommands().parseBox().parse(run, net.minecraft.commands.ParseContext.of(source)).unpack();
            //? else
            var read = server.getCommands().getDispatcher().parse(run, source);
            Commands.validateParseResults(read);
            if (read.getContext().getLastChild().getCommand() == null) return "it is not complete";
            //? end
            return null;
        } catch (CommandSyntaxException e) {
            return e.getMessage();
        }
    }
}
