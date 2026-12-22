package mcforall.runtime.mixin.client;

import mcforall.runtime.client.Director;
import net.minecraft.client.player.Input;
import net.minecraft.client.player.KeyboardInput;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/** No key moves the player while {@code fx.lock} holds the feet. */
@Mixin(KeyboardInput.class)
abstract class FeetMixin extends Input {
    @Inject(method = "tick", at = @At("TAIL"))
    private void mcforall$hold(CallbackInfo info) {
        if (!Director.holdsFeet()) return;
        up = down = left = right = jumping = shiftKeyDown = false;
        leftImpulse = forwardImpulse = 0;
    }
}
