package mcforall.runtime.mixin.client;

import com.llamalad7.mixinextras.injector.wrapoperation.Operation;
import com.llamalad7.mixinextras.injector.wrapoperation.WrapOperation;
import com.llamalad7.mixinextras.sugar.Local;
import com.mojang.blaze3d.vertex.PoseStack;
import mcforall.runtime.client.Beams;
import net.minecraft.client.renderer.MultiBufferSource;
import net.minecraft.client.renderer.entity.EndCrystalRenderer;
import net.minecraft.world.entity.boss.enderdragon.EndCrystal;
import net.minecraft.world.phys.Vec3;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;

/** See {@link Beams}. */
@Mixin(EndCrystalRenderer.class)
abstract class EndCrystalRendererMixin {
    private static final String RENDER = "render(Lnet/minecraft/world/entity/boss/enderdragon/EndCrystal;FFLcom/mojang/blaze3d/vertex/PoseStack;Lnet/minecraft/client/renderer/MultiBufferSource;I)V";

    @WrapOperation(method = RENDER, at = @At(value = "INVOKE", target = "Lcom/mojang/blaze3d/vertex/PoseStack;translate(FFF)V", ordinal = 2))
    private void mcforall$begins(PoseStack stack, float x, float y, float z, Operation<Void> usual, @Local(argsOnly = true) EndCrystal crystal, @Local(argsOnly = true, ordinal = 1) float partial) {
        Vec3 way = Beams.way(crystal, partial);
        if (way == null) usual.call(stack, x, y, z);
        else usual.call(stack, (float) way.x, (float) way.y, (float) way.z);
    }

    @WrapOperation(method = RENDER, at = @At(value = "INVOKE", target = "Lnet/minecraft/client/renderer/entity/EnderDragonRenderer;renderCrystalBeams(FFFFILcom/mojang/blaze3d/vertex/PoseStack;Lnet/minecraft/client/renderer/MultiBufferSource;I)V"))
    private void mcforall$ends(float x, float y, float z, float shown, int time, PoseStack stack, MultiBufferSource out, int light, Operation<Void> usual, @Local(argsOnly = true) EndCrystal crystal) {
        Vec3 way = Beams.way(crystal, shown);
        if (Beams.lost(crystal, shown)) return;
        if (way == null) usual.call(x, y, z, shown, time, stack, out, light);
        else usual.call((float) -way.x, (float) -way.y + EndCrystalRenderer.getY(crystal, shown), (float) -way.z, shown, time, stack, out, light);
    }
}
