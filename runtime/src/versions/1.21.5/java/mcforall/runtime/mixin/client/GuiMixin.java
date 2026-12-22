package mcforall.runtime.mixin.client;

import mcforall.runtime.client.Director;
import net.minecraft.client.gui.Gui;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/** Lets {@link Director} hide parts of the HUD, before Fabric had a list of them. */
@Mixin(Gui.class)
abstract class GuiMixin {
    private static void mcforall$hide(String part, CallbackInfo info) {
        if (Director.hides(part)) info.cancel();
    }

    @Inject(method = "renderItemHotbar", at = @At("HEAD"), cancellable = true)
    private void mcforall$hotbar(CallbackInfo info) {
        mcforall$hide("hotbar", info);
    }

    @Inject(method = "renderHearts", at = @At("HEAD"), cancellable = true)
    private void mcforall$health(CallbackInfo info) {
        mcforall$hide("health", info);
    }

    @Inject(method = "renderFood", at = @At("HEAD"), cancellable = true)
    private void mcforall$food(CallbackInfo info) {
        mcforall$hide("food", info);
    }

    @Inject(method = "renderArmor", at = @At("HEAD"), cancellable = true)
    private static void mcforall$armor(CallbackInfo info) {
        mcforall$hide("armor", info);
    }

    /** 1.21.1 draws the bubbles together with the food and the hearts. */
    @Inject(method = "renderAirBubbles", at = @At("HEAD"), cancellable = true, require = 0)
    private void mcforall$air(CallbackInfo info) {
        mcforall$hide("air", info);
    }

    @Inject(method = {"renderExperienceBar", "renderExperienceLevel", "renderJumpMeter"}, at = @At("HEAD"), cancellable = true)
    private void mcforall$experience(CallbackInfo info) {
        mcforall$hide("experience", info);
    }

    @Inject(method = "renderCrosshair", at = @At("HEAD"), cancellable = true)
    private void mcforall$crosshair(CallbackInfo info) {
        mcforall$hide("crosshair", info);
    }

    @Inject(method = "renderEffects", at = @At("HEAD"), cancellable = true)
    private void mcforall$effects(CallbackInfo info) {
        mcforall$hide("effects", info);
    }

    @Inject(method = "renderVehicleHealth", at = @At("HEAD"), cancellable = true)
    private void mcforall$mount(CallbackInfo info) {
        mcforall$hide("mount", info);
    }

    @Inject(method = "renderSelectedItemName", at = @At("HEAD"), cancellable = true)
    private void mcforall$itemName(CallbackInfo info) {
        mcforall$hide("item_name", info);
    }
}
