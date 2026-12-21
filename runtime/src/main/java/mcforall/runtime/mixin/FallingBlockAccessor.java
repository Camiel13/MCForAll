package mcforall.runtime.mixin;

import net.minecraft.world.entity.item.FallingBlockEntity;
import net.minecraft.world.level.block.state.BlockState;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.gen.Accessor;

/** Vanilla only makes a falling block out of a block that it takes from the world. */
@Mixin(FallingBlockEntity.class)
public interface FallingBlockAccessor {
    @Accessor("blockState")
    void mcforall$block(BlockState state);
}
