package mcforall.runtime.mixin.client;

import net.minecraft.client.Minecraft;
import net.minecraft.client.particle.ParticleEngine;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

@Mixin(ParticleEngine.class)
abstract class ParticleEngineMixin {
    @Inject(method = "render", at = @At("TAIL"))
    private void mcforall$draw(CallbackInfo info) {
        Minecraft.getInstance().renderBuffers().bufferSource().endBatch();
    }
}
