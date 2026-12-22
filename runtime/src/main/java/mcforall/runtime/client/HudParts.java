package mcforall.runtime.client;

import net.fabricmc.fabric.api.client.rendering.v1.hud.HudElement;
import net.fabricmc.fabric.api.client.rendering.v1.hud.HudElementRegistry;
import net.fabricmc.fabric.api.client.rendering.v1.hud.VanillaHudElements;
import net.minecraft.resources.Identifier;

/** Lets {@link Director} hide parts of the HUD. Before 1.21.6 GuiMixin does this. */
final class HudParts {
    private HudParts() {}

    static void register() {
        part("hotbar", VanillaHudElements.HOTBAR);
        part("health", VanillaHudElements.HEALTH_BAR);
        part("food", VanillaHudElements.FOOD_BAR);
        part("armor", VanillaHudElements.ARMOR_BAR);
        part("air", VanillaHudElements.AIR_BAR);
        part("experience", VanillaHudElements.INFO_BAR, VanillaHudElements.EXPERIENCE_LEVEL);
        part("crosshair", VanillaHudElements.CROSSHAIR);
        //? if >=26.1
        part("effects", VanillaHudElements.MOB_EFFECTS);
        //? else
        //~ part("effects", VanillaHudElements.STATUS_EFFECTS);
        //? end
        part("mount", VanillaHudElements.MOUNT_HEALTH);
        part("item_name", VanillaHudElements.HELD_ITEM_TOOLTIP);
    }

    private static void part(String name, Identifier... elements) {
        for (Identifier element : elements) {
            HudElementRegistry.replaceElement(element, old -> new HudElement() {
                //? if >=26.4
                //~ @Override
                //~ public void update(net.minecraft.client.DeltaTracker time) {
                    //~ old.update(time);
                //~ }

                //~ @Override
                //~ public void extractRenderState(net.minecraft.client.gui.GuiGraphicsExtractor graphics) {
                    //~ if (!Director.hides(name)) old.extractRenderState(graphics);
                //~ }
                //? else if >=26.1
                @Override
                public void extractRenderState(net.minecraft.client.gui.GuiGraphicsExtractor graphics, net.minecraft.client.DeltaTracker time) {
                    if (!Director.hides(name)) old.extractRenderState(graphics, time);
                }
                //? else
                //~ @Override
                //~ public void render(net.minecraft.client.gui.GuiGraphics graphics, net.minecraft.client.DeltaTracker time) {
                    //~ if (!Director.hides(name)) old.render(graphics, time);
                //~ }
                //? end
            });
        }
    }
}
