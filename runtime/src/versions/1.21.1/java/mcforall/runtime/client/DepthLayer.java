package mcforall.runtime.client;

import com.mojang.blaze3d.vertex.ByteBufferBuilder;
import com.mojang.blaze3d.vertex.PoseStack;
import mcforall.runtime.CarriedMob;
import net.minecraft.client.renderer.MultiBufferSource;
import net.minecraft.client.renderer.entity.layers.RenderLayer;
import net.minecraft.client.renderer.texture.OverlayTexture;

/** See the newest version of this file. */
final class DepthLayer extends RenderLayer<CarriedMob, CarriedModel> {
    private static final MultiBufferSource.BufferSource OWN = MultiBufferSource.immediate(new ByteBufferBuilder(1536));
    private final CarriedRenderer renderer;

    DepthLayer(CarriedRenderer renderer) {
        super(renderer);
        this.renderer = renderer;
    }

    @Override
    public void render(PoseStack stack, MultiBufferSource buffers, int light, CarriedMob mob, float walk, float speed, float partialTick, float age, float yaw, float pitch) {
        if (mob.isInvisible() || !renderer.fades()) return;
        getParentModel().faces.compile(stack.last(), OWN.getBuffer(Depth.of(renderer.getTextureLocation(mob))), light, OverlayTexture.NO_OVERLAY, -1);
        OWN.endBatch();
    }
}
