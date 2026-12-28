package mcforall.runtime.fx;

import mcforall.runtime.mixin.FallingBlockAccessor;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.entity.EntityTypes;
import net.minecraft.world.entity.item.FallingBlockEntity;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.material.MapColor;
import org.joml.Quaternionf;

import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/**
 * What Bedrock players see of a {@link Rubble}: Geyser has no block displays, so it is a falling block that goes where the
 * piece goes. Our pack makes a cube of it that has the texture, the size and the turn of the piece. With a pack from
 * before 0.2 it stays a falling block, which Bedrock draws whole and straight.
 */
public final class BedrockRubble extends FallingBlockEntity {
    private static final double LIFT = 0.5;                  // blocks above the middle of the piece, as in the pack: the light comes from there
    private static final Map<Integer, BedrockRubble> ALL = new ConcurrentHashMap<>();
    private static volatile Map<Block, Integer> known = Map.of();
    private final Rubble piece;
    private final float size;
    private final int block;
    private volatile Look look;
    private boolean lies;                                    // it lies still, and everybody has heard where

    /** {@code block}: its number in the pack. x, y, z: its size in blocks. */
    public record Look(int block, Quaternionf turn, float x, float y, float z) {}

    BedrockRubble(ServerLevel level, BlockState state, Rubble piece, float size) {
        super(EntityTypes.FALLING_BLOCK, level);
        ((FallingBlockAccessor) (Object) this).mcforall$block(state);
        this.piece = piece;
        this.size = size;
        block = number(state);
        dropItem = false;
        setNoGravity(true);
        follow();
        setStartPos(blockPosition());
        ALL.put(getId(), this);
    }

    /** The blocks that the pack has a texture for, in its order. */
    public static void know(List<String> blocks) {
        Map<Block, Integer> out = new LinkedHashMap<>();
        for (int i = 0; i < blocks.size(); i++) {
            int at = i;
            BuiltInRegistries.BLOCK.getOptional(Identifier.parse(blocks.get(i))).ifPresent(b -> out.put(b, at));
        }
        known = Collections.unmodifiableMap(out);
    }

    /** All that are there, by network id. Any thread may ask. */
    public static Map<Integer, BedrockRubble> all() {
        return ALL;
    }

    /** How it lies, or null when no pack has the cube. */
    public Look look() {
        return look;
    }

    public float size() {
        return size;
    }

    /** The number of this block, or of one with the same color on a map. */
    private static int number(BlockState state) {
        Integer n = known.get(state.getBlock());
        if (n != null) return n;
        MapColor color = state.getBlock().defaultMapColor();
        for (Map.Entry<Block, Integer> e : known.entrySet()) if (e.getKey().defaultMapColor() == color) return e.getValue();
        return 0;
    }

    private void follow() {
        RigidBody b = piece.body();
        boolean cube = !known.isEmpty();
        setPos(b.at.x, b.at.y + (cube ? LIFT : -size / 2), b.at.z);
        float left = piece.showing() * 2;
        if (cube) look = new Look(block, new Quaternionf(b.turn), (float) b.hx * left, (float) b.hy * left, (float) b.hz * left);
    }

    @Override
    public void tick() {
        if (piece.isRemoved()) discard();
        else {
            boolean still = piece.body().asleep() && piece.showing() >= 1;
            if (still && lies) return;
            lies = still;
            follow();
            needsSync = true;                              // the game tells the place of a falling block once per second
        }
    }

    //? if >=1.21.3
    @Override
    //? end
    public void onRemoval(RemovalReason reason) {
        super.onRemoval(reason);
        ALL.remove(getId());
    }

    @Override
    public boolean broadcastToPlayer(ServerPlayer player) {
        return Effects.other().knows(player);
    }

    @Override
    public boolean shouldBeSaved() {
        return false;
    }
}
