package mcforall.runtime.client;

import com.mojang.blaze3d.vertex.PoseStack;
import com.mojang.blaze3d.vertex.VertexConsumer;
import mcforall.runtime.CarriedMob;
import net.minecraft.client.model.EntityModel;
import net.minecraft.client.renderer.RenderType;

/** See the newest version of this file. Here the renderer gives the pose to the faces itself. */
final class CarriedModel extends EntityModel<CarriedMob> {
    final Faces[] variants;
    Faces faces;                                         // of the one that is drawn now

    CarriedModel(Faces[] variants) {
        super(RenderType::entityCutoutNoCull);
        this.variants = variants;
        this.faces = variants[0];
    }

    @Override
    public void setupAnim(CarriedMob mob, float walk, float speed, float age, float yaw, float pitch) {}

    @Override
    public void renderToBuffer(PoseStack stack, VertexConsumer out, int light, int overlay, int color) {
        faces.compile(stack.last(), out, light, overlay, color);
    }
}
