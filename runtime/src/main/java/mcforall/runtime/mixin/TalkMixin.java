package mcforall.runtime.mixin;

import mcforall.runtime.behavior.TalkScreen;
import net.minecraft.network.protocol.common.ServerboundCustomClickActionPacket;
import net.minecraft.server.network.ServerCommonPacketListenerImpl;
import net.minecraft.server.network.ServerGamePacketListenerImpl;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/** The answers of players to our dialogs: the game tells mods what was answered, but not by whom. */
@Mixin(ServerCommonPacketListenerImpl.class)
abstract class TalkMixin {
    @Inject(method = "handleCustomClickAction", at = @At("TAIL"))
    private void mcforall$answered(ServerboundCustomClickActionPacket packet, CallbackInfo done) {
        if ((Object) this instanceof ServerGamePacketListenerImpl game && packet.id().equals(TalkScreen.ANSWER)) packet.payload().ifPresent(t -> TalkScreen.answered(game.player, t));
    }
}
