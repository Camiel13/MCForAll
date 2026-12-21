package mcforall.runtime.client;

import net.minecraft.client.model.EntityModel;
import net.minecraft.client.renderer.rendertype.RenderTypes;

final class CarriedModel extends EntityModel<CarriedState> {
    private final Faces faces;

    CarriedModel(Faces faces) {
        super(faces.part(), RenderTypes::entityCutout); // a texel is there or not, as entity_alphatest on Bedrock
        this.faces = faces;
    }

    @Override
    public void setupAnim(CarriedState state) {
        faces.pose = state.pose;
        faces.hidden = state.hidden;
    }
}
