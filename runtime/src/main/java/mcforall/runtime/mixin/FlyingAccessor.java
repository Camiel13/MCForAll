package mcforall.runtime.mixin;

import net.minecraft.server.network.ServerGamePacketListenerImpl;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.gen.Accessor;

/** Who stands on something of ours in the air does not fly: the game counts the ticks without blocks under a player, and sends them away after 80. */
@Mixin(ServerGamePacketListenerImpl.class)
public interface FlyingAccessor {
    @Accessor("aboveGroundTickCount")
    void mcforall$ticks(int ticks);
}
