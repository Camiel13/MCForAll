package mcforall.runtime.client;

import com.mojang.blaze3d.vertex.PoseStack;
import com.mojang.math.Axis;
import mcforall.runtime.CarriedMob;
import mcforall.runtime.EntityDefinition;
import mcforall.runtime.rig.Jolt;
import mcforall.runtime.rig.Sway;
import net.minecraft.client.renderer.entity.EntityRendererProvider;
import net.minecraft.client.renderer.entity.MobRenderer;
import net.minecraft.resources.Identifier;
import net.minecraft.world.phys.AABB;

import java.util.Set;

/** Draws an MCForAll entity: the runtime's own skeleton has the pose, vanilla does the shadow, name, fire and the like. */
final class CarriedRenderer extends MobRenderer<CarriedMob, CarriedState, CarriedModel> {
    private final EntityDefinition definition;
    private final Identifier[] textures;                 // one for each variant

    @SuppressWarnings("this-escape")
    CarriedRenderer(EntityRendererProvider.Context context, EntityDefinition definition) {
        super(context, new CarriedModel(Faces.all(definition, false)), definition.scenery() ? 0 : definition.width() / 2);
        this.definition = definition;
        this.textures = definition.variants().stream().map(v -> definition.id().withPath(p -> "textures/entity/" + v.file(definition.id()) + ".png")).toArray(Identifier[]::new);
        if (definition.variants().stream().anyMatch(v -> !v.glowing().isEmpty())) addLayer(new GlowLayer(this, definition));
    }

    @Override
    public CarriedState createRenderState() {
        return new CarriedState();
    }

    @Override
    public Identifier getTextureLocation(CarriedState state) {
        return textures[state.variant];
    }

    @Override
    public void extractRenderState(CarriedMob entity, CarriedState state, float partialTick) {
        super.extractRenderState(entity, state, partialTick);
        state.pose = entity.animate(partialTick).copy();
        state.variant = entity.variant();
        state.turn = definition.turnsFreely() ? entity.turn(partialTick) : null;
        state.flinch = definition.flinch() * Jolt.at(entity.hurtTime - partialTick);
        Sway sway = entity.sway();
        state.roll = sway == null ? 0 : sway.roll();
        state.pitch = sway == null ? 0 : sway.pitch();
        state.press = sway == null ? 0 : sway.press();
        state.middle = sway == null ? 0 : sway.middle();
        state.hidden = null;
        if (!definition.visibleWhen().isEmpty()) {
            Set<String> flags = entity.flags();
            state.hidden = new boolean[definition.rig().bones.size()];
            for (int i = 0; i < state.hidden.length; i++) {
                state.hidden[i] = !definition.isBoneVisible(definition.rig().bones.get(i).name(), flags);
            }
        }
        if (!definition.deaths().isEmpty() || !definition.alive()) {
            // Its own death clip shows dying: no vanilla tipping over, and red only for the blow itself. A thing never has either
            state.deathTime = 0;
            state.hasRedOverlay = definition.alive() && entity.hurtTime > 0;
        }
    }

    /** Free physics turn the whole picture around its middle, before anything else. */
    @Override
    protected void setupRotations(CarriedState state, PoseStack stack, float bodyRot, float scale) {
        if (state.turn != null) {
            float half = definition.height() / 2;
            stack.translate(0, half, 0);
            stack.mulPose(state.turn);
            stack.translate(0, -half, 0);
        }
        super.setupRotations(state, stack, bodyRot, scale);
        if (state.flinch != 0) stack.mulPose(Axis.XP.rotationDegrees(state.flinch));
        if (state.roll == 0 && state.pitch == 0 && state.press == 0) return;
        stack.translate(0, state.middle, 0);
        stack.mulPose(Axis.ZP.rotationDegrees(-state.roll));             // here its right is at +x, in the model at -x
        stack.mulPose(Axis.XP.rotationDegrees(state.pitch));
        stack.translate(0, -state.middle, 0);
        stack.scale(1 + state.press / 2, 1 - state.press, 1 + state.press / 2);
    }

    /** The picture is larger than the hitbox: a wing can be in view while the body is not. */
    @Override
    //? if >=26.3
    //~ protected AABB getBoundingBoxForCulling(CarriedMob entity, float partialTick) {
        //~ return super.getBoundingBoxForCulling(entity, partialTick).inflate(definition.reach() * entity.getScale());
    //? else
    protected AABB getBoundingBoxForCulling(CarriedMob entity) {
        return super.getBoundingBoxForCulling(entity).inflate(definition.reach() * entity.getScale());
    //? end
    }
}
