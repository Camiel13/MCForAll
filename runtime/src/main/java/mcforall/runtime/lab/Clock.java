package mcforall.runtime.lab;

import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;
import net.minecraft.core.BlockPos;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.ChunkPos;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.concurrent.locks.LockSupport;

/**
 * For the test lab: time in the game that only goes on when somebody asks for it, and then as fast as this computer can. Between two ticks the server answers commands as always, so that what a
 * test asks and does takes no time in the game, and the same test goes the same way on a fast and on a slow computer.
 *
 * <p>A server that nobody asked anything for a while stops by itself ({@code -Dmcforall.idle=seconds}), and sooner when this computer runs out of memory.
 */
public final class Clock {
    private static final float FASTEST = 10000;
    private static final long PATIENCE = 10_000_000_000L;
    private static long hopeless;                          // until when it does not wait for land that did not come
    private static final long SECOND = 1_000_000_000L, IDLE = Long.getLong("mcforall.idle", 0) * SECOND;
    private static final long QUIET = 20 * SECOND, FULL = 600_000;                 // FULL: kB of free memory under which a server that waits goes away
    private static boolean held;
    private static int left;                               // ticks
    private static long asked = System.nanoTime(), looked = asked;

    private Clock() {}

    public static void register() {
        ServerTickEvents.START_SERVER_TICK.register(Clock::tick);
    }

    /** From now on the game waits for {@link #run}. */
    public static void hold(MinecraftServer server) {
        held = true;
        left = 0;
        server.tickRateManager().setTickRate(FASTEST);
        asked();
    }

    /** As usual again. */
    public static void go(MinecraftServer server) {
        held = false;
        server.tickRateManager().setTickRate(20);
        asked();
    }

    public static void run(int ticks) {
        left += ticks;
        asked();
    }

    /** How many ticks still have to come. */
    public static int left() {
        asked();
        return held ? left : 0;
    }

    /** Somebody is busy with this server. */
    public static void asked() {
        asked = System.nanoTime();
    }

    private static void tick(MinecraftServer server) {
        if (held && left <= 0) server.managedBlock(() -> {
            Guest.work();
            if (left > 0 || !held || !server.isRunning() || tired(server)) return true;
            if (System.nanoTime() - asked > SECOND) LockSupport.parkNanos(2_000_000);          // nobody is in a hurry
            return false;
        });
        else if (!held && server.getTickCount() % 20 == 0) tired(server);
        if (held) left--;
        if (held && left >= 0) land(server);
    }

    /** New land comes at the pace of this computer. The game waits for it, or the seconds that somebody gives it would be over before there is any. */
    private static void land(MinecraftServer server) {
        long end = System.nanoTime() + PATIENCE;
        if (System.nanoTime() < hopeless) return;
        while (!there(server)) {
            if (System.nanoTime() > end) {
                hopeless = System.nanoTime() + 30 * SECOND;
                return;
            }
            boolean busy = false;
            for (ServerLevel level : server.getAllLevels()) busy |= level.getChunkSource().pollTask();
            if (!busy) LockSupport.parkNanos(100_000);
        }
    }

    /** Whether all land that somebody asked for is there, with who lives on it, and that around the guest. */
    private static boolean there(MinecraftServer server) {
        for (ServerLevel level : server.getAllLevels()) {
            var asked = level.getForceLoadedChunks().iterator();
            while (asked.hasNext()) if (!there(level, asked.nextLong())) return false;
        }
        Guest g = Guest.here();
        if (g == null || g.isRemoved()) return true;
        int x = g.getBlockX() >> 4, z = g.getBlockZ() >> 4;
        for (int i = -1; i <= 1; i++) for (int k = -1; k <= 1; k++) if (!there((ServerLevel) g.level(), ChunkPos.pack(x + i, z + k))) return false;
        return true;
    }

    private static boolean there(ServerLevel level, long chunk) {
        return level.areEntitiesLoaded(chunk) && level.isPositionEntityTicking(new BlockPos(ChunkPos.getX(chunk) << 4, 64, ChunkPos.getZ(chunk) << 4));
    }

    /** Stops a server that nobody needs any more. */
    private static boolean tired(MinecraftServer server) {
        long now = System.nanoTime(), since = now - asked;
        if (IDLE == 0 || since < QUIET || now - looked < 2 * SECOND) return false;
        looked = now;
        if (since < IDLE && free() > FULL) return false;
        server.halt(false);
        return true;
    }

    private static long free() {
        try {
            for (String line : Files.readAllLines(Path.of("/proc/meminfo"))) {
                if (line.startsWith("MemAvailable:")) return Long.parseLong(line.replaceAll("\\D+", ""));
            }
        } catch (IOException | NumberFormatException e) {
            return Long.MAX_VALUE;                         // not on Linux
        }
        return Long.MAX_VALUE;
    }
}
