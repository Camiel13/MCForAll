package mcforall.runtime.client;

import com.google.gson.JsonArray;
import mcforall.runtime.StatusPayload;
import mcforall.runtime.Statuses;
//? if >=1.21.6
import net.fabricmc.fabric.api.client.rendering.v1.hud.HudElementRegistry;
//? else
//~ import net.fabricmc.fabric.api.client.rendering.v1.HudRenderCallback;
//? end
import net.minecraft.client.Minecraft;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.Identifier;
import net.minecraft.world.effect.MobEffectInstance;

import java.util.ArrayList;
import java.util.List;

/** The status effects of mods, in a row below those of the game: the picture, how long it lasts, and for a moment its name. */
final class StatusHud {
    private static final Identifier FRAME = Identifier.withDefaultNamespace("hud/effect_background");
    private static final int WIDE = 25, ROW = 26, NAMED = 60, WHITE = 0xFFFFFFFF, RED = 0xFFFF8080, BLUE = 0xFF80E0FF;

    private record Shown(StatusPayload.One one, long until, long named) {}

    private static List<Shown> all = List.of();

    private StatusHud() {}

    static void register() {
        //? if >=26.4
        //~ HudElementRegistry.addLast(Identifier.fromNamespaceAndPath("mcforall", "status"), graphics -> {
        //? else if >=1.21.6
        HudElementRegistry.addLast(Identifier.fromNamespaceAndPath("mcforall", "status"), (graphics, time) -> {
        //? else
        //~ HudRenderCallback.EVENT.register((graphics, time) -> {
        //? end
            Minecraft mc = Minecraft.getInstance();
            if (all.isEmpty() || mc.player == null || Director.hides("effects")) return;
            long now = mc.player.level().getGameTime();
            int x = graphics.guiWidth(), y = below(mc.player.getActiveEffects());
            for (Shown s : all) {
                Statuses.Kind k = Statuses.kind(s.one().id());
                if (k == null) continue;
                x -= WIDE;
                Identifier picture = Identifier.fromNamespaceAndPath(k.id().getNamespace(), "textures/status/" + k.id().getPath() + ".png");
                String left = Statuses.time((int) Math.max(0, s.until() - now)), level = String.valueOf(s.one().level());
                Component name = Component.translatableWithFallback("status." + k.id().getNamespace() + "." + k.id().getPath(), k.name());
                int color = k.bad() ? RED : BLUE;
                //? if >=26.4
                //~ graphics.blitSprite(net.minecraft.client.gui.GuiPipeline.TEXTURED, FRAME, x, y, 24, 24);
                //~ graphics.blit(net.minecraft.client.gui.GuiPipeline.TEXTURED, picture, x + 3, y + 3, 0f, 0f, 18, 18, 18, 18);
                //? else if >=1.21.6
                graphics.blitSprite(net.minecraft.client.renderer.RenderPipelines.GUI_TEXTURED, FRAME, x, y, 24, 24);
                graphics.blit(net.minecraft.client.renderer.RenderPipelines.GUI_TEXTURED, picture, x + 3, y + 3, 0f, 0f, 18, 18, 18, 18);
                //? else if >=1.21.3
                //~ graphics.blitSprite(net.minecraft.client.renderer.RenderType::guiTextured, FRAME, x, y, 24, 24);
                //~ graphics.blit(net.minecraft.client.renderer.RenderType::guiTextured, picture, x + 3, y + 3, 0f, 0f, 18, 18, 18, 18);
                //? else
                //~ graphics.blitSprite(FRAME, x, y, 24, 24);
                //~ graphics.blit(picture, x + 3, y + 3, 0f, 0f, 18, 18, 18, 18);
                //? end
                graphics.text(mc.font, left, x + 12 - mc.font.width(left) / 2, y + 25, WHITE);
                if (s.one().level() > 1) graphics.text(mc.font, level, x + 22 - mc.font.width(level), y + 14, WHITE);
                if (now < s.named()) graphics.text(mc.font, name, graphics.guiWidth() - 2 - mc.font.width(name), y + 35 + 10 * all.indexOf(s), color);
            }
        });
    }

    /** The game has one row for what is good and one for what is bad. */
    private static int below(java.util.Collection<MobEffectInstance> effects) {
        int rows = 0;
        for (MobEffectInstance e : effects) if (e.showIcon()) rows = Math.max(rows, e.getEffect().value().isBeneficial() ? 1 : 2);
        return 1 + rows * ROW;
    }

    static void set(List<StatusPayload.One> now) {
        Minecraft mc = Minecraft.getInstance();
        long time = mc.level == null ? 0 : mc.level.getGameTime();
        List<Shown> next = new ArrayList<>();
        for (StatusPayload.One o : now) {
            Shown old = all.stream().filter(s -> s.one().id().equals(o.id()) && s.one().level() == o.level()).findFirst().orElse(null);
            next.add(new Shown(o, time + o.ticks(), old == null ? time + NAMED : old.named()));
        }
        all = next;
    }

    static JsonArray report() {
        JsonArray out = new JsonArray();
        all.forEach(s -> out.add(s.one().id() + " " + s.one().level()));
        return out;
    }
}
