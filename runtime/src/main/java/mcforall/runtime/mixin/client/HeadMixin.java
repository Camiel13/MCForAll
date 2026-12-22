package mcforall.runtime.mixin.client;

import mcforall.runtime.client.Director;
import net.minecraft.client.player.LocalPlayer;
import net.minecraft.world.entity.Entity;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/** The mouse turns nobody while {@code fx.lock} holds the head. */
@Mixin(Entity.class)
abstract class HeadMixin {
    @Inject(method = "turn", at = @At("HEAD"), cancellable = true)
    private void mcforall$hold(CallbackInfo info) {
        if ((Object) this instanceof LocalPlayer && Director.holdsHead()) info.cancel();
    }
}
