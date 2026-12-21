package mcforall.runtime.mixin.client;

import com.llamalad7.mixinextras.injector.wrapmethod.WrapMethod;
import com.llamalad7.mixinextras.injector.wrapoperation.Operation;
import com.mojang.blaze3d.pipeline.RenderTarget;
import com.mojang.blaze3d.systems.RenderSystem;
import com.mojang.renderpearl.api.commands.RenderPass;
import com.mojang.renderpearl.api.textures.FilterMode;
import mcforall.runtime.client.SoftDepth;
import net.minecraft.client.Minecraft;
import net.minecraft.client.renderer.LevelRenderer;
import net.minecraft.client.renderer.LevelTargetBundle;
import net.minecraft.client.renderer.RenderPassLayouts;
import net.minecraft.client.renderer.chunk.ChunkSectionsToRender;
import net.minecraft.client.renderer.feature.FeatureRenderDispatcher;
import org.spongepowered.asm.mixin.Final;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

import java.util.Optional;
import java.util.OptionalDouble;

/** The game draws everything in one pass, and depth cannot be copied inside one: soft particles get a pass of their own. */
@Mixin(LevelRenderer.class)
abstract class LevelRendererMixin {
    @Shadow @Final private LevelTargetBundle targets;

    @WrapMethod(method = "executeClassicTransparency")
    private void mcforall$soft(ChunkSectionsToRender chunks, ChunkSectionsToRender.ImprovedFogTextures fog, FeatureRenderDispatcher.PreparedFrame frame, RenderPass pass,
                               boolean waterMask, Operation<Void> original) {
        if (!SoftDepth.wanted()) {
            original.call(chunks, fog, frame, pass, waterMask);
            return;
        }
        pass.close();                                  // closing it again later does nothing
        SoftDepth.prepare();
        RenderTarget main = Minecraft.getInstance().gameRenderer.mainRenderTarget();
        try (RenderPass next = RenderSystem.getDevice().createCommandEncoder().createRenderPass(() -> "Translucent after MCForAll",
                RenderPassLayouts.COLOR_DEPTH, main.getColorTextureView(), Optional.empty(), main.getDepthTextureView(), OptionalDouble.empty())) {
            RenderSystem.bindDefaultUniforms(next);
            next.setUniform("WaterMaskSampler", targets.waterMask.get().getColorTextureView(), RenderSystem.getSamplerCache().getClampToEdge(FilterMode.NEAREST));
            original.call(chunks, fog, frame, next, waterMask);
        }
    }

    @Inject(method = "executeOit", at = @At("HEAD"))
    private void mcforall$softSorted(CallbackInfo info) {
        SoftDepth.prepare();
    }
}
