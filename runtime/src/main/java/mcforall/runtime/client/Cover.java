package mcforall.runtime.client;

import mcforall.runtime.fx.Part;
//? if >=1.21.6
import net.fabricmc.fabric.api.client.rendering.v1.hud.HudElementRegistry;
import net.fabricmc.fabric.api.client.rendering.v1.hud.VanillaHudElements;
//? else
//~ import net.fabricmc.fabric.api.client.rendering.v1.HudRenderCallback;
//? end
import net.minecraft.client.Minecraft;
import net.minecraft.resources.Identifier;

import java.util.ArrayList;
import java.util.List;

/** One color over the whole view, under the hotbar: flashes and a fade. Players who hide lightning flashes in their accessibility settings do not see a flash. */
final class Cover {
    private record Light(Part.Flash flash, float strength, float since) {}

    private static final List<Light> LIGHTS = new ArrayList<>();
    private static Part.Fade fade;
    private static float since;

    private Cover() {}

    static void register() {
        //? if >=26.4
        //~ HudElementRegistry.attachElementAfter(VanillaHudElements.MISC_OVERLAYS, Identifier.fromNamespaceAndPath("mcforall", "cover"), graphics -> {
        //? else if >=1.21.6
        HudElementRegistry.attachElementAfter(VanillaHudElements.MISC_OVERLAYS, Identifier.fromNamespaceAndPath("mcforall", "cover"), (graphics, time) -> {
        //? else
        //~ HudRenderCallback.EVENT.register((graphics, time) -> {
        //? end
            // Over the dark corners that the game draws first, and under the words
            for (int color : new int[]{flash(), fade()}) if (color != 0) graphics.fill(0, 0, graphics.guiWidth(), graphics.guiHeight(), color);
        });
    }

    static void start(Part.Flash flash, float strength) {
        if (!Minecraft.getInstance().options.hideLightningFlash().get()) LIGHTS.add(new Light(flash, strength, Director.now()));
    }

    /** A new one takes the place of the last, as on Bedrock. */
    static void start(Part.Fade next, float late) {
        fade = next;
        since = Director.now() - late;
    }

    static void clear() {
        LIGHTS.clear();
        fade = null;
    }

    private static int flash() {
        if (LIGHTS.isEmpty()) return 0;
        float now = Director.now(), best = 0;
        int color = 0;
        for (Light l : LIGHTS) {
            float left = 1 - (now - l.since()) / l.flash().seconds(), alpha = left <= 0 ? 0 : l.strength() * left * left;
            if (alpha > best) {
                best = alpha;
                color = l.flash().color();
            }
        }
        LIGHTS.removeIf(l -> now - l.since() > l.flash().seconds());
        return over(color, best);
    }

    private static int fade() {
        float cover = covered();
        return cover <= 0 ? 0 : over(fade.color(), cover);
    }

    /** How much of the view the fade covers now, 0 to 1. */
    static float covered() {
        if (fade == null) return 0;
        float t = Director.now() - since;
        if (t < fade.into()) return t / fade.into();
        t -= fade.into() + fade.hold();
        if (t <= 0) return 1;
        if (t < fade.out()) return 1 - t / fade.out();
        fade = null;
        return 0;
    }

    private static int over(int color, float alpha) {
        return alpha < 0.004f ? 0 : Math.round(Math.min(alpha, 1) * 255) << 24 | color;
    }
}
