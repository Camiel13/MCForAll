package mcforall.runtime.lab;

import net.minecraft.core.BlockPos;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.util.Mth;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.LeavesBlock;
import net.minecraft.world.level.block.state.BlockState;

/**
 * Ground to watch a creature on, around 0, 0 of the flat world of the lab: "flat", "rough" (hills, cliffs, boulders and trees) "narrow" (between high walls, with towers and pieces of
 * wall where something wide just gets through) "water" or "lava" (a basin with pillars in it).
 * The same seed gives the same ground.
 */
final class Land {
    static final int HIGH = 26;                          // blocks above the ground that belong to it
    private static final int SPAWN = 5, DEEP = 9, GRID = 13, ROOM = 17;

    private Land() {}

    static void make(ServerLevel level, String kind, int floor, int radius, int seed) {
        BlockPos.MutableBlockPos p = new BlockPos.MutableBlockPos();
        BlockState air = Blocks.AIR.defaultBlockState(), stone = Blocks.STONE.defaultBlockState(), grass = Blocks.GRASS_BLOCK.defaultBlockState();
        BlockState water = (kind.equals("lava") ? Blocks.LAVA : Blocks.WATER).defaultBlockState(), brick = Blocks.SMOOTH_STONE.defaultBlockState();
        boolean basin = kind.equals("water") || kind.equals("lava");
        int out = radius + 2;                              // over the edge, so that the next kind takes all of this one away
        for (int x = -out; x <= out; x++) {
            for (int z = -out; z <= out; z++) {
                boolean in = Math.max(Math.abs(x), Math.abs(z)) <= radius;
                int high = !in || kind.equals("flat") ? 0 : kind.equals("rough") ? height(x, z, seed) : 0;
                boolean cliff = high - height(x + 1, z, seed) > 2 || high - height(x, z + 1, seed) > 2 || high - height(x - 1, z, seed) > 2 || high - height(x, z - 1, seed) > 2;
                int tower = kind.equals("narrow") && in ? Math.max(Math.abs(x), Math.abs(z)) == radius ? HIGH : tower(x, z, seed) : 0;
                boolean pillar = basin && pillar(x, z, seed), edge = Math.max(Math.abs(x), Math.abs(z)) == radius;
                for (int y = 0; y <= HIGH; y++) {
                    BlockState s = air;
                    if (kind.equals("rough") && y < high) s = y == high - 1 && !cliff ? grass : stone;
                    if (y < tower) s = brick;
                    if (basin && in && y <= DEEP) s = edge || pillar ? brick : y < DEEP ? water : air;
                    p.set(x, floor + y, z);
                    if (level.getBlockState(p) != s) level.setBlock(p, s, Block.UPDATE_CLIENTS);
                }
            }
        }
        if (kind.equals("rough")) for (int x = -radius + 4; x <= radius - 4; x += GRID) for (int z = -radius + 4; z <= radius - 4; z += GRID) grow(level, floor, x, z, radius, seed);
    }

    /** Something that stands on it: a boulder, a tree or nothing. */
    private static void grow(ServerLevel level, int floor, int gx, int gz, int radius, int seed) {
        int x = gx + (int) (hash(gx, gz, seed + 1) * GRID * 0.7), z = gz + (int) (hash(gx, gz, seed + 2) * GRID * 0.7);
        double kind = hash(gx, gz, seed + 3);
        if (kind > 0.7 || Math.max(Math.abs(x), Math.abs(z)) > radius - 4 || Math.hypot(x, z) < SPAWN + 4) return;
        int foot = floor + height(x, z, seed);
        BlockState log = Blocks.OAK_LOG.defaultBlockState(), leaf = Blocks.OAK_LEAVES.defaultBlockState().setValue(LeavesBlock.PERSISTENT, true), rock = Blocks.COBBLESTONE.defaultBlockState();
        if (kind < 0.35) {
            int size = 1 + (int) (hash(gx, gz, seed + 4) * 2);
            for (int a = -size; a <= size; a++) for (int b = -size; b <= size; b++) for (int y = -3; y <= size * 2; y++) {
                if (a * a + b * b + (y - size) * (y - size) * 0.7 < (size + 0.6) * (size + 0.6)) level.setBlock(new BlockPos(x + a, foot + y, z + b), rock, Block.UPDATE_CLIENTS);
            }
            return;
        }
        for (int a = -2; a <= 2; a++) for (int b = -2; b <= 2; b++) for (int y = 4; y <= 6; y++) {
            if (Math.abs(a) + Math.abs(b) + (y == 6 ? 1 : 0) < 4) level.setBlock(new BlockPos(x + a, foot + y, z + b), leaf, Block.UPDATE_CLIENTS);
        }
        for (int y = 0; y < 6; y++) level.setBlock(new BlockPos(x, foot + y, z), log, Block.UPDATE_CLIENTS);
    }

    static int height(int x, int z, int seed) {
        double h = noise(x / 17.0, z / 17.0, seed) * 7 + noise(x / 6.0, z / 6.0, seed + 11) * 2.4 + (noise(x / 13.0, z / 13.0, seed + 23) > 0.62 ? 4 : 0);
        return (int) Math.round(h * Math.clamp((Math.hypot(x, z) - SPAWN) / 8, 0.0, 1.0));
    }

    private static boolean pillar(int x, int z, int seed) {
        int gx = Math.floorDiv(x, 9), gz = Math.floorDiv(z, 9);
        if (hash(gx, gz, seed + 5) > 0.6 || Math.hypot(gx * 9 + 4, gz * 9 + 4) < 7) return false;
        return Math.abs(x - gx * 9 - 4) <= 1 && Math.abs(z - gz * 9 - 4) <= 1;
    }

    /** How high the tower or the piece of wall is that stands here. */
    private static int tower(int x, int z, int seed) {
        int gx = Math.floorDiv(x, ROOM), gz = Math.floorDiv(z, ROOM);
        double kind = hash(gx, gz, seed + 6);
        int a = x - gx * ROOM - 4 - (int) (hash(gx, gz, seed + 7) * 8), b = z - gz * ROOM - 4 - (int) (hash(gx, gz, seed + 8) * 8), wide = kind < 0.25 ? 5 : 1, deep = kind > 0.75 ? 5 : 1;
        if (Math.hypot(x, z) < SPAWN + 3 || Math.abs(a) > wide || Math.abs(b) > deep) return 0;
        return 12 + (int) (hash(gx, gz, seed + 9) * (HIGH - 11));
    }

    private static double noise(double x, double z, int seed) {
        int x0 = Mth.floor(x), z0 = Mth.floor(z);
        double u = x - x0, v = z - z0;
        u = u * u * (3 - 2 * u);
        v = v * v * (3 - 2 * v);
        return Mth.lerp(v, Mth.lerp(u, hash(x0, z0, seed), hash(x0 + 1, z0, seed)), Mth.lerp(u, hash(x0, z0 + 1, seed), hash(x0 + 1, z0 + 1, seed)));
    }

    /** 0 to 1, the same for the same place. */
    private static double hash(int x, int z, int seed) {
        long h = x * 341873128712L + z * 132897987541L + seed * 42317861L;
        h = (h ^ (h >>> 31)) * 0x7fb5d329728ea185L;
        h = (h ^ (h >>> 27)) * 0x81dadef4bc2dd44dL;
        return ((h ^ (h >>> 33)) >>> 11) * 0x1.0p-53;
    }
}
