package mcforall.runtime.client;

import com.mojang.blaze3d.vertex.PoseStack;
import mcforall.runtime.CarriedMob;
import mcforall.runtime.EntityDefinition;
import net.minecraft.client.renderer.MultiBufferSource;
import net.minecraft.client.renderer.RenderType;
import net.minecraft.client.renderer.entity.layers.RenderLayer;
import net.minecraft.client.renderer.texture.OverlayTexture;
import net.minecraft.resources.Identifier;

/** Draws the glowing bones once more as light on top. */
final class GlowLayer extends RenderLayer<CarriedMob, CarriedModel> {
    private final Faces[] variants;
    private final Identifier[] pictures;                  // one for each variant, or null

    GlowLayer(CarriedRenderer renderer, EntityDefinition definition) {
        super(renderer);
        this.variants = Faces.all(definition, true);
        this.pictures = definition.variants().stream().map(v -> v.glowing().isEmpty() ? null
                : definition.id().withPath(p -> "textures/entity/" + v.file(definition.id()) + "_glow.png")).toArray(Identifier[]::new);
    }

    @Override
    public void render(PoseStack stack, MultiBufferSource buffers, int light, CarriedMob mob, float walk, float speed, float partialTick, float age, float yaw, float pitch) {
        Faces faces = variants[mob.variant()];
        if (mob.isInvisible() || faces == null) return;
        faces.pose = getParentModel().faces.pose;
        faces.hidden = getParentModel().faces.hidden;
        faces.compile(stack.last(), buffers.getBuffer(Light.of(pictures[mob.variant()])), light, OverlayTexture.NO_OVERLAY, -1);
    }
}
