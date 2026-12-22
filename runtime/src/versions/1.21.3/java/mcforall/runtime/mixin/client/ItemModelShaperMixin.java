package mcforall.runtime.mixin.client;

import mcforall.runtime.client.ItemPictures;
import net.minecraft.client.Minecraft;
import net.minecraft.client.renderer.ItemModelShaper;
import net.minecraft.client.resources.model.BakedModel;
import net.minecraft.world.item.ItemStack;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/** Our items look like themselves instead of like the item of the game that they are made of. */
@Mixin(ItemModelShaper.class)
abstract class ItemModelShaperMixin {
    @Inject(method = "getItemModel(Lnet/minecraft/world/item/ItemStack;)Lnet/minecraft/client/resources/model/BakedModel;", at = @At("HEAD"), cancellable = true)
    private void mcforall$ours(ItemStack stack, CallbackInfoReturnable<BakedModel> info) {
        BakedModel ours = ItemPictures.of(stack, Minecraft.getInstance().getModelManager());
        if (ours != null) info.setReturnValue(ours);
    }
}
