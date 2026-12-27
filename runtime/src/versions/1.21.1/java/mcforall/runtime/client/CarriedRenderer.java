package mcforall.runtime.client;

import com.mojang.blaze3d.vertex.PoseStack;
import com.mojang.math.Axis;
import mcforall.runtime.CarriedMob;
import mcforall.runtime.EntityDefinition;
import mcforall.runtime.rig.Jolt;
import mcforall.runtime.rig.Sway;
import net.minecraft.client.renderer.MultiBufferSource;
import net.minecraft.client.renderer.culling.Frustum;
import net.minecraft.client.renderer.entity.EntityRendererProvider;
import net.minecraft.client.renderer.entity.MobRenderer;
import net.minecraft.client.renderer.rendertype.RenderType;
import net.minecraft.client.renderer.rendertype.RenderTypes;
import net.minecraft.resources.Identifier;
import org.joml.Quaternionf;

import java.util.Set;

/** See the newest version of this file. Here a renderer still works with the entity itself. */
final class CarriedRenderer extends MobRenderer<CarriedMob, CarriedModel> {
    private final EntityDefinition definition;
    private final Identifier[] textures;                 // one for each variant
    private float seen = 1;                              // of the one that is drawn now, see Rig.seen

    @SuppressWarnings("this-escape")
    CarriedRenderer(EntityRendererProvider.Context context, EntityDefinition definition) {
        super(context, new CarriedModel(Faces.all(definition, false)), definition.scenery() ? 0 : definition.width() / 2);
        this.definition = definition;
        this.textures = definition.variants().stream().map(v -> definition.id().withPath(p -> "textures/entity/" + v.file(definition.id()) + ".png")).toArray(Identifier[]::new);
        if (definition.rig().fades()) addLayer(new DepthLayer(this));
        if (definition.variants().stream().anyMatch(v -> !v.glowing().isEmpty())) addLayer(new GlowLayer(this, definition));
    }

    @Override
    public Identifier getTextureLocation(CarriedMob entity) {
        return textures[entity.variant()];
    }

    @Override
    public void render(CarriedMob entity, float yaw, float partialTick, PoseStack stack, MultiBufferSource buffers, int light) {
        Faces faces = model.faces = model.variants[entity.variant()];
        faces.pose = entity.drawn(partialTick);
        faces.hidden = null;
        seen = faces.pose.rig.seen(faces.pose);
        if (!definition.visibleWhen().isEmpty()) {
            Set<String> flags = entity.flags();
            faces.hidden = new boolean[definition.rig().bones.size()];
            for (int i = 0; i < faces.hidden.length; i++) {
                faces.hidden[i] = !definition.isBoneVisible(definition.rig().bones.get(i).name(), flags);
            }
        }
        // Its own death clip shows dying: no vanilla tipping over, and red only for the blow itself. A thing never has either
        int dying = entity.deathTime;
        if (!definition.deaths().isEmpty() || !definition.alive()) entity.deathTime = 0;
        try {
            super.render(entity, yaw, partialTick, stack, buffers, light);
        } finally {
            entity.deathTime = dying;
        }
    }

    /** What fades is drawn as glass is. */
    @Override
    protected RenderType getRenderType(CarriedMob entity, boolean visible, boolean ghost, boolean glowing) {
        return visible && fades() ? RenderTypes.entityTranslucent(getTextureLocation(entity)) : super.getRenderType(entity, visible, ghost, glowing);
    }

    boolean fades() {
        return seen < Faces.SOLID;
    }

    @Override
    protected float getShadowRadius(CarriedMob entity) {
        return super.getShadowRadius(entity) * seen;
    }

    /** Free physics turn the whole picture around its middle, before anything else. */
    @Override
    protected void setupRotations(CarriedMob entity, PoseStack stack, float age, float bodyRot, float partialTick, float scale) {
        Quaternionf turn = definition.turnsFreely() ? entity.turn(partialTick) : null;
        if (turn != null) {
            float half = definition.height() / 2;
            stack.translate(0, half, 0);
            stack.mulPose(turn);
            stack.translate(0, -half, 0);
        }
        super.setupRotations(entity, stack, age, bodyRot, partialTick, scale);
        float flinch = definition.flinch() * Jolt.at(entity.hurtTime - partialTick);
        if (flinch != 0) stack.mulPose(Axis.XP.rotationDegrees(flinch));
        Sway sway = entity.sway();
        if (sway == null) return;
        stack.translate(0, sway.middle(), 0);
        stack.mulPose(Axis.ZP.rotationDegrees(-sway.roll()));            // here its right is at +x, in the model at -x
        stack.mulPose(Axis.XP.rotationDegrees(sway.pitch()));
        stack.translate(0, -sway.middle(), 0);
        stack.scale(1 + sway.press() / 2, 1 - sway.press(), 1 + sway.press() / 2);
    }

    /** The picture is larger than the hitbox: a wing can be in view while the body is not. */
    @Override
    public boolean shouldRender(CarriedMob entity, Frustum view, double x, double y, double z) {
        return super.shouldRender(entity, view, x, y, z)
                || entity.shouldRender(x, y, z) && view.isVisible(entity.getBoundingBoxForCulling().inflate(definition.reach() * entity.getScale()));
    }
}
