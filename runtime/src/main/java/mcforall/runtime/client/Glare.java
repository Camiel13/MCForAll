package mcforall.runtime.client;

import mcforall.runtime.fx.EffectDefinition;
import mcforall.runtime.fx.Effects;
//? if >=1.21.6
import net.fabricmc.fabric.api.client.rendering.v1.hud.HudElementRegistry;
//? else
//~ import net.fabricmc.fabric.api.client.rendering.v1.HudRenderCallback;
//? end
import net.minecraft.client.Minecraft;
import net.minecraft.client.player.LocalPlayer;
import net.minecraft.resources.Identifier;
import net.minecraft.world.phys.Vec3;

import java.util.ArrayList;
import java.util.List;

/** The view lights up after a flash. Players who hide lightning flashes in their accessibility settings do not see it. */
final class Glare {
    private record Light(EffectDefinition.Flash flash, float strength, long since) {}

    private static final List<Light> LIGHTS = new ArrayList<>();

    private Glare() {}

    static void register() {
        //? if >=26.4
        //~ HudElementRegistry.addFirst(Identifier.fromNamespaceAndPath("mcforall", "flash"), graphics -> {
        //? else if >=1.21.6
        HudElementRegistry.addFirst(Identifier.fromNamespaceAndPath("mcforall", "flash"), (graphics, time) -> {
        //? else
        //~ HudRenderCallback.EVENT.register((graphics, time) -> {
        //? end
            int color = color();
            if (color != 0) graphics.fill(0, 0, graphics.guiWidth(), graphics.guiHeight(), color);
        });
    }

    static void start(EffectDefinition.Flash flash, float scale, Vec3 at) {
        Minecraft mc = Minecraft.getInstance();
        LocalPlayer player = mc.player;
        if (player == null || mc.options.hideLightningFlash().get()) return;
        Vec3 to = at.subtract(player.getEyePosition());
        double facing = to.lengthSqr() < 1 ? 1 : 0.6 + 0.4 * Math.max(0, to.normalize().dot(player.getViewVector(1f)));
        float strength = (float) (Effects.flash(flash, scale, to.length()) * facing);
        if (strength > 0.02f) LIGHTS.add(new Light(flash, strength, System.nanoTime()));
    }

    private static int color() {
        if (LIGHTS.isEmpty()) return 0;
        long now = System.nanoTime();
        float best = 0;
        int color = 0;
        for (Light l : LIGHTS) {
            float left = 1 - (now - l.since()) / 1e9f / l.flash().seconds();
            float alpha = left <= 0 ? 0 : l.strength() * left * left;
            if (alpha > best) {
                best = alpha;
                color = l.flash().color();
            }
        }
        LIGHTS.removeIf(l -> (now - l.since()) / 1e9f > l.flash().seconds());
        return best < 0.004f ? 0 : Math.round(Math.min(best, 0.9f) * 255) << 24 | color;
    }
}
