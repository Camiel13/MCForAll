package mcforall.runtime.mixin.client;

import com.llamalad7.mixinextras.sugar.Local;
import mcforall.runtime.client.Shake;
import net.minecraft.client.Camera;
import net.minecraft.world.phys.Vec3;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

@Mixin(Camera.class)
abstract class CameraMixin {
    @Shadow private float xRot;
    @Shadow private float yRot;
    @Shadow private Vec3 position;

    @Shadow
    protected abstract void setRotation(float yRot, float xRot);

    @Inject(method = "alignWithEntity", at = @At("TAIL"))
    private void mcforall$shake(CallbackInfo info, @Local(argsOnly = true) float partialTick) {
        float[] turn = Shake.at(position, partialTick);
        if (turn != null) setRotation(yRot + turn[0], Math.clamp(xRot + turn[1], -90f, 90f));
    }
}
