package mcforall.runtime.mixin.client;

import com.llamalad7.mixinextras.injector.wrapoperation.Operation;
import com.llamalad7.mixinextras.injector.wrapoperation.WrapOperation;
import com.mojang.blaze3d.framegraph.FramePass;
import net.minecraft.client.renderer.LevelRenderer;
import net.minecraft.client.renderer.LevelTargetBundle;
import org.spongepowered.asm.mixin.Final;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.Unique;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * The game draws the clouds after the particles, so clouds far away came over smoke that is near, which looked like holes in it. Here they come
 * just before the particles, drawn by the same code: that of the game, or of a mod that has its own clouds.
 */
@Mixin(LevelRenderer.class)
abstract class LevelRendererMixin {
    @Shadow @Final private LevelTargetBundle targets;
    @Unique private Runnable mcforall$clouds;

    @WrapOperation(method = "addCloudsPass", at = @At(value = "INVOKE", target = "Lcom/mojang/blaze3d/framegraph/FramePass;executes(Ljava/lang/Runnable;)V"))
    private void mcforall$keep(FramePass pass, Runnable draw, Operation<Void> executes) {
        boolean apart = targets.clouds != null;        // "improved transparency" draws them in a picture of their own, and puts all of those in order later
        mcforall$clouds = apart ? null : draw;
        executes.call(pass, apart ? draw : (Runnable) this::mcforall$drawClouds);
    }

    /** Once per frame: before the particles, or in their own turn when those did not come. */
    @Unique
    private void mcforall$drawClouds() {
        Runnable draw = mcforall$clouds;
        mcforall$clouds = null;
        if (draw != null) draw.run();
    }

    //? if >=26.2
    @Inject(method = "lambda$addMainPass$0", at = @At(value = "INVOKE",
            target = "Lnet/minecraft/client/renderer/feature/FeatureRenderDispatcher$PreparedFrame;executeTranslucentAfterTerrain()V"))
    private void mcforall$first(CallbackInfo info) {
        mcforall$drawClouds();
    }
    //? else if >=26.1
    //~ @Inject(method = "lambda$addMainPass$0", at = @At(value = "INVOKE",
            //~ target = "Lnet/minecraft/client/renderer/feature/FeatureRenderDispatcher;renderTranslucentParticles()V"))
    //~ private void mcforall$first(CallbackInfo info) {
        //~ mcforall$drawClouds();
    //~ }
    //? else
    //~ @WrapOperation(method = "addParticlesPass", at = @At(value = "INVOKE", target = "Lcom/mojang/blaze3d/framegraph/FramePass;executes(Ljava/lang/Runnable;)V"))
    //~ private void mcforall$first(FramePass pass, Runnable draw, Operation<Void> executes) {
        //~ executes.call(pass, (Runnable) () -> {
            //~ mcforall$drawClouds();
            //~ draw.run();
        //~ });
    //~ }
    //? end
}
