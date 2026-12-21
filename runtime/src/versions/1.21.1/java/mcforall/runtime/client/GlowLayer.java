package mcforall.runtime.client;

import com.mojang.blaze3d.vertex.PoseStack;
import mcforall.runtime.CarriedMob;
import mcforall.runtime.EntityDefinition;
import net.minecraft.client.renderer.MultiBufferSource;
import net.minecraft.client.renderer.RenderType;
import net.minecraft.client.renderer.entity.layers.RenderLayer;
import net.minecraft.client.renderer.texture.OverlayTexture;

/** Draws the glowing bones once more as light on top. */
final class GlowLayer extends RenderLayer<CarriedMob, CarriedModel> {
    private final Faces faces;
    private final RenderType type;

    GlowLayer(CarriedRenderer renderer, EntityDefinition definition) {
        super(renderer);
        this.faces = Faces.read(definition, true);
        this.type = Light.of(definition.id().withPath(p -> "textures/entity/" + p + "_glow.png"));
    }

    @Override
    public void render(PoseStack stack, MultiBufferSource buffers, int light, CarriedMob mob, float walk, float speed, float partialTick, float age, float yaw, float pitch) {
        if (mob.isInvisible()) return;
        faces.pose = getParentModel().faces.pose;
        faces.hidden = getParentModel().faces.hidden;
        faces.compile(stack.last(), buffers.getBuffer(type), light, OverlayTexture.NO_OVERLAY, -1);
    }
}
