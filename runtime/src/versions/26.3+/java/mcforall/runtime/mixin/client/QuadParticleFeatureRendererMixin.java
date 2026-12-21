package mcforall.runtime.mixin.client;

import com.mojang.renderpearl.api.commands.RenderPass;
import mcforall.runtime.client.SoftDepth;
import net.minecraft.client.renderer.StagedVertexBuffer;
import net.minecraft.client.renderer.feature.QuadParticleFeatureRenderer;
import net.minecraft.client.renderer.oit.OitStage;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

@Mixin(QuadParticleFeatureRenderer.class)
abstract class QuadParticleFeatureRendererMixin {
    @Inject(method = "drawLayers", at = @At("HEAD"))
    private static void mcforall$bind(StagedVertexBuffer buffer, @SuppressWarnings("rawtypes") @org.spongepowered.asm.mixin.injection.Coerce Object group, RenderPass pass,
                                      OitStage stage, CallbackInfo info) {
        SoftDepth.bind(pass);
    }
}
