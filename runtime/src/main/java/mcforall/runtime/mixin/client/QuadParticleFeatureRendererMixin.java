package mcforall.runtime.mixin.client;

import com.mojang.blaze3d.systems.RenderPass;
import mcforall.runtime.client.SoftDepth;
import net.minecraft.client.renderer.StagedVertexBuffer;
import net.minecraft.client.renderer.feature.FeatureFrameContext;
import net.minecraft.client.renderer.feature.QuadParticleFeatureRenderer;
import net.minecraft.client.renderer.texture.TextureManager;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

import java.util.List;
import java.util.Map;

@Mixin(QuadParticleFeatureRenderer.class)
abstract class QuadParticleFeatureRendererMixin {
    @Inject(method = "executeGroup(Lnet/minecraft/client/renderer/feature/FeatureFrameContext;ILjava/util/List;Z)V", at = @At("HEAD"))
    private void mcforall$depth(FeatureFrameContext context, int index, List<QuadParticleFeatureRenderer.Submit> group, boolean last, CallbackInfo info) {
        SoftDepth.prepare(group);
    }

    @Inject(method = "drawLayers", at = @At("HEAD"))
    private static void mcforall$bind(StagedVertexBuffer buffer, Map<?, ?> layers, RenderPass pass, TextureManager textures, CallbackInfo info) {
        SoftDepth.bind(pass);
    }
}
