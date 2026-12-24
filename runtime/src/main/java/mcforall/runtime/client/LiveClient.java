package mcforall.runtime.client;

import mcforall.runtime.Live;
import mcforall.runtime.McForAll;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientTickEvents;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.ArrayList;
import java.util.Collection;

/** The client's half of {@link Live}: when the lab writes a new stamp it reads the mods, their pictures and their sounds again, and writes the same stamp, or what went wrong, in a file beside it. */
final class LiveClient {
    private static String done = "";

    private LiveClient() {}

    static void start() {
        done = read();
        ClientTickEvents.END_CLIENT_TICK.register(client -> {
            String now = read();
            if (now.isEmpty() || now.equals(done)) return;
            done = now;
            try {
                Live.read();
            } catch (RuntimeException e) {
                McForAll.LOGGER.error("[MCForAll] the mod cannot be read again", e);
                answer("error " + e.getMessage());
                return;
            }
            client.reloadResourcePacks().whenComplete((nothing, e) -> answer(e != null ? "error " + e
                    : onTop(client.getResourcePackRepository().getSelectedIds()) ? now : "error the resource pack mcfa_live is not in use, or lies under those of the mods"));
        });
    }

    private static boolean onTop(Collection<String> packs) {
        return new ArrayList<>(packs).indexOf("file/mcfa_live") == packs.size() - 1 && !packs.isEmpty();
    }

    private static String read() {
        try {
            return Files.exists(Live.stamp()) ? Files.readString(Live.stamp()) : "";
        } catch (IOException e) {
            return "";
        }
    }

    private static void answer(String text) {
        Path to = Live.stamp().resolveSibling("client"), tmp = Live.stamp().resolveSibling("client.tmp");
        try {
            Files.writeString(tmp, text);
            Files.move(tmp, to, StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
        } catch (IOException e) {
            McForAll.LOGGER.warn("[MCForAll] lab: {}", e.toString());
        }
    }
}
