package mcforall.runtime.client;

import net.minecraft.client.model.EntityModel;
import net.minecraft.client.renderer.rendertype.RenderTypes;

final class CarriedModel extends EntityModel<CarriedState> {
    final Faces[] variants;

    CarriedModel(Faces[] variants) {
        super(Faces.part(variants), RenderTypes::entityCutout); // a texel is there or not, as entity_alphatest on Bedrock
        this.variants = variants;
    }

    @Override
    public void setupAnim(CarriedState state) {
        for (int i = 0; i < variants.length; i++) {
            if (variants[i] == null) continue;
            variants[i].pose = i == state.variant ? state.pose : null;
            variants[i].hidden = state.hidden;
            variants[i].cut = state.cut;
        }
    }
}
