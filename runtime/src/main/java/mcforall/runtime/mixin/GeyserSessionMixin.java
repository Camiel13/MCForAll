package mcforall.runtime.mixin;

import mcforall.runtime.Guests;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Pseudo;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.ModifyArg;

/** The number of chunks in which the game of a Bedrock player keeps creatures moving, see {@link Guests#moves}. Geyser has no setting for it. */
@Pseudo
@Mixin(targets = "org.geysermc.geyser.session.GeyserSession", remap = false)
public abstract class GeyserSessionMixin {
    @ModifyArg(method = "buildStartGamePacket", at = @At(value = "INVOKE", target = "setServerChunkTickRange(I)V"), require = 0)
    private int mcforall$movesFurther(int chunks) {
        return Guests.moves(chunks);
    }
}
