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

/** Draws the glowing bones once more as light on top. */
final class GlowLayer extends RenderLayer<CarriedState, CarriedModel> {
    private final CarriedModel model;
    private final RenderType type;

    GlowLayer(CarriedRenderer renderer, EntityDefinition definition) {
        super(renderer);
        this.model = new CarriedModel(Faces.read(definition, true));
        this.type = Light.of(definition.id().withPath(p -> "textures/entity/" + p + "_glow.png"));
    }

    //? if >=1.21.9
    @Override
    public void submit(PoseStack stack, SubmitNodeCollector collector, int light, CarriedState state, float yaw, float pitch) {
        if (state.isInvisible) return;
        collector.order(1).submitModel(model, state, stack, type, light, OverlayTexture.NO_OVERLAY, -1, null, 0, null);
    }
    //? else
    //~ @Override
    //~ public void render(PoseStack stack, MultiBufferSource buffers, int light, CarriedState state, float yaw, float pitch) {
        //~ if (state.isInvisible) return;
        //~ model.setupAnim(state);
        //~ model.renderToBuffer(stack, buffers.getBuffer(type), light, OverlayTexture.NO_OVERLAY);
    //~ }
    //? end
}
