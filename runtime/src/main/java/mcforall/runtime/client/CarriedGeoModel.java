package mcforall.runtime.client;

import com.geckolib.model.GeoModel;
import com.geckolib.renderer.base.GeoRenderState;
import net.minecraft.resources.Identifier;

/** Files of one entity: {@code geckolib/models} and {@code textures/entity}, named after it. It has no GeckoLib animations. */
final class CarriedGeoModel extends GeoModel<CarriedAnimatable> {
    private final Identifier id;
    private final Identifier texture;

    CarriedGeoModel(Identifier id) {
        this.id = id;
        this.texture = id.withPath(p -> "textures/entity/" + p + ".png");
    }

    @Override
    public Identifier getModelResource(GeoRenderState state) {
        return id;
    }

    @Override
    public Identifier getTextureResource(GeoRenderState state) {
        return texture;
    }

    @Override
    public Identifier getAnimationResource(CarriedAnimatable animatable) {
        return id;
    }
}
