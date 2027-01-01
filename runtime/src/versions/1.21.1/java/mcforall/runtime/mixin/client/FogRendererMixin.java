package mcforall.runtime.mixin.client;

import com.mojang.blaze3d.systems.RenderSystem;
import mcforall.runtime.client.Haze;
import net.minecraft.client.Camera;
import net.minecraft.client.multiplayer.ClientLevel;
import net.minecraft.client.renderer.FogRenderer;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/** The color comes first, and the sky gets it too. The distances follow, for the sky and for the world. */
@Mixin(FogRenderer.class)
abstract class FogRendererMixin {
    @Shadow private static float fogRed;
    @Shadow private static float fogGreen;
    @Shadow private static float fogBlue;

    @Inject(method = "setupColor", at = @At("RETURN"))
    private static void mcforall$color(Camera camera, float partialTick, ClientLevel level, int renderDistance, float darken, CallbackInfo info) {
        Haze.Air air = new Haze.Air();
        air.red = fogRed;
        air.green = fogGreen;
        air.blue = fogBlue;
        air.end = air.edge = 1;
        Haze.apply(air, camera);
        fogRed = air.red;
        fogGreen = air.green;
        fogBlue = air.blue;
        RenderSystem.clearColor(fogRed, fogGreen, fogBlue, 0);
    }

    @Inject(method = "setupFog", at = @At("RETURN"))
    private static void mcforall$zone(Camera camera, FogRenderer.FogMode mode, float far, boolean thick, float partialTick, CallbackInfo info) {
        Haze.Air air = new Haze.Air();
        air.start = RenderSystem.getShaderFogStart();
        air.end = RenderSystem.getShaderFogEnd();
        air.edge = Math.max(air.end, far);               // a fight with a boss has fog of half as far
        Haze.apply(air, camera);
        RenderSystem.setShaderFogStart(air.start);
        RenderSystem.setShaderFogEnd(air.end);
    }
}
