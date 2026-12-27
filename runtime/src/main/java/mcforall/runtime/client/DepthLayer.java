package mcforall.runtime.client;

import com.mojang.blaze3d.vertex.PoseStack;
//? if >=1.21.9
import net.minecraft.client.renderer.SubmitNodeCollector;
//? else
//~ import net.minecraft.client.renderer.MultiBufferSource;
//? end
import net.minecraft.client.renderer.entity.layers.RenderLayer;
import net.minecraft.client.renderer.texture.OverlayTexture;
import net.minecraft.resources.Identifier;

/** Where a model that fades is nearest to the eye, drawn before the model itself: then nobody sees the boxes inside it. */
final class DepthLayer extends RenderLayer<CarriedState, CarriedModel> {
    //? if <1.21.9
    //~ // Drawn at once, while the model itself still waits in the buffer of the game
    //~ private static final MultiBufferSource.BufferSource OWN = MultiBufferSource.immediate(new com.mojang.blaze3d.vertex.ByteBufferBuilder(1536));
    //? end
    private final CarriedRenderer renderer;

    DepthLayer(CarriedRenderer renderer) {
        super(renderer);
        this.renderer = renderer;
    }

    private Identifier picture(CarriedState state) {
        return renderer.getTextureLocation(state);
    }

    //? if >=1.21.9
    @Override
    public void submit(PoseStack stack, SubmitNodeCollector collector, int light, CarriedState state, float yaw, float pitch) {
        if (state.isInvisible || !CarriedRenderer.fades(state)) return;
        collector.order(-1).submitModel(getParentModel(), state, stack, Depth.of(picture(state)), light, OverlayTexture.NO_OVERLAY, -1, null, 0, null);
    }
    //? else
    //~ @Override
    //~ public void render(PoseStack stack, MultiBufferSource buffers, int light, CarriedState state, float yaw, float pitch) {
        //~ if (state.isInvisible || !CarriedRenderer.fades(state)) return;
        //~ getParentModel().renderToBuffer(stack, OWN.getBuffer(Depth.of(picture(state))), light, OverlayTexture.NO_OVERLAY);
        //~ OWN.endBatch();
    //~ }
    //? end
}
