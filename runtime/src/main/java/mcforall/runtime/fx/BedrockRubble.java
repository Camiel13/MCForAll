package mcforall.runtime.fx;

import mcforall.runtime.mixin.FallingBlockAccessor;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.entity.EntityTypes;
import net.minecraft.world.entity.item.FallingBlockEntity;
import net.minecraft.world.level.block.state.BlockState;

import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/**
 * What Bedrock players see of a {@link Rubble}: Geyser has no block displays, so it is a falling block that goes where the
 * piece goes. It gets the size of the piece, but it cannot turn.
 */
public final class BedrockRubble extends FallingBlockEntity {
    private static final Map<Integer, Float> SIZES = new ConcurrentHashMap<>();
    private final Rubble piece;
    private final float size;

    BedrockRubble(ServerLevel level, BlockState state, Rubble piece, float size) {
        super(EntityTypes.FALLING_BLOCK, level);
        ((FallingBlockAccessor) (Object) this).mcforall$block(state);
        this.piece = piece;
        this.size = size;
        dropItem = false;
        setNoGravity(true);
        follow();
        setStartPos(blockPosition());
        SIZES.put(getId(), size);
    }

    /** The size of the one with this network id, or null. Any thread may ask. */
    public static Float size(int id) {
        return SIZES.get(id);
    }

    private void follow() {
        setPos(piece.body().at.x, piece.body().at.y - size / 2, piece.body().at.z);
    }

    @Override
    public void tick() {
        if (piece.isRemoved()) discard();
        else follow();
    }

    //? if >=1.21.3
    @Override
    //? end
    public void onRemoval(RemovalReason reason) {
        super.onRemoval(reason);
        SIZES.remove(getId());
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
