package mcforall.runtime.mixin.client;

import com.mojang.blaze3d.systems.RenderPass;
import mcforall.runtime.client.SoftDepth;
import net.minecraft.client.renderer.SubmitNodeCollection;
import net.minecraft.client.renderer.feature.ParticleFeatureRenderer;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

@Mixin(ParticleFeatureRenderer.class)
abstract class QuadParticleFeatureRendererMixin {
    @Inject(method = "renderTranslucent", at = @At("HEAD"))
    private void mcforall$depth(SubmitNodeCollection nodes, CallbackInfo info) {
        SoftDepth.prepare();
    }

    @Inject(method = "prepareRenderPass", at = @At("TAIL"))
    private void mcforall$bind(RenderPass pass, CallbackInfo info) {
        SoftDepth.bind(pass);
    }
}
