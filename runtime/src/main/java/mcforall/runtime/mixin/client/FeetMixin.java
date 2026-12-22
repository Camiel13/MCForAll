package mcforall.runtime.mixin.client;

import mcforall.runtime.client.Director;
import net.minecraft.client.player.ClientInput;
import net.minecraft.client.player.KeyboardInput;
import net.minecraft.world.entity.player.Input;
import net.minecraft.world.phys.Vec2;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/** No key moves the player while {@code fx.lock} holds the feet. */
@Mixin(KeyboardInput.class)
abstract class FeetMixin extends ClientInput {
    @Inject(method = "tick", at = @At("TAIL"))
    private void mcforall$hold(CallbackInfo info) {
        if (!Director.holdsFeet()) return;
        keyPresses = Input.EMPTY;
        //? if >=1.21.5
        moveVector = Vec2.ZERO;
        //? else
        //~ leftImpulse = forwardImpulse = 0;
        //? end
    }
}
