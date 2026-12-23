package mcforall.runtime.client;

import com.mojang.blaze3d.vertex.PoseStack;
import mcforall.runtime.EntityDefinition;
//? if >=1.21.9
import net.minecraft.client.renderer.SubmitNodeCollector;
//? else
//~ import net.minecraft.client.renderer.MultiBufferSource;
//? end
import net.minecraft.client.renderer.entity.layers.RenderLayer;
import net.minecraft.client.renderer.rendertype.RenderType;
import net.minecraft.client.renderer.texture.OverlayTexture;
import net.minecraft.resources.Identifier;

/** Draws the glowing bones once more as light on top. */
final class GlowLayer extends RenderLayer<CarriedState, CarriedModel> {
    private final CarriedModel model;
    private final Identifier[] pictures;                  // one for each variant, or null

    GlowLayer(CarriedRenderer renderer, EntityDefinition definition) {
        super(renderer);
        this.model = new CarriedModel(Faces.all(definition, true));
        this.pictures = definition.variants().stream().map(v -> v.glowing().isEmpty() ? null
                : definition.id().withPath(p -> "textures/entity/" + v.file(definition.id()) + "_glow.png")).toArray(Identifier[]::new);
    }

    //? if >=1.21.9
    @Override
    public void submit(PoseStack stack, SubmitNodeCollector collector, int light, CarriedState state, float yaw, float pitch) {
        if (state.isInvisible || pictures[state.variant] == null) return;
        collector.order(1).submitModel(model, state, stack, Light.of(pictures[state.variant]), light, OverlayTexture.NO_OVERLAY, -1, null, 0, null);
    }
    //? else
    //~ @Override
    //~ public void render(PoseStack stack, MultiBufferSource buffers, int light, CarriedState state, float yaw, float pitch) {
        //~ if (state.isInvisible || pictures[state.variant] == null) return;
        //~ model.setupAnim(state);
        //~ model.renderToBuffer(stack, buffers.getBuffer(Light.of(pictures[state.variant])), light, OverlayTexture.NO_OVERLAY);
    //~ }
    //? end
}
