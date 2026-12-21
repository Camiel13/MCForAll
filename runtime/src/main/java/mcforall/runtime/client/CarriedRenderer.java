package mcforall.runtime.client;

import com.geckolib.animation.state.BoneSnapshot;
import com.geckolib.constant.dataticket.DataTicket;
import com.geckolib.renderer.GeoReplacedEntityRenderer;
import com.geckolib.renderer.base.BoneSnapshots;
import com.geckolib.renderer.base.GeoRenderState;
import com.geckolib.renderer.base.RenderPassInfo;
import com.mojang.blaze3d.vertex.PoseStack;
import mcforall.runtime.CarriedMob;
import mcforall.runtime.EntityDefinition;
import mcforall.runtime.rig.Pose;
import mcforall.runtime.rig.Rig;
import net.minecraft.client.renderer.entity.EntityRendererProvider;
import net.minecraft.client.renderer.entity.state.LivingEntityRenderState;
import net.minecraft.client.renderer.rendertype.RenderType;
import net.minecraft.client.renderer.rendertype.RenderTypes;
import net.minecraft.resources.Identifier;
import net.minecraft.util.Mth;
import net.minecraft.world.phys.AABB;
import org.joml.Quaternionf;

import java.util.Set;

/** Draws an MCForAll entity: GeckoLib has the model, the runtime's own skeleton has the pose. */
final class CarriedRenderer extends GeoReplacedEntityRenderer<CarriedAnimatable, CarriedMob, LivingEntityRenderState> {
    static final DataTicket<Pose> POSE = DataTicket.create("mcforall_pose", Pose.class);
    static final DataTicket<Quaternionf> TURN = DataTicket.create("mcforall_turn", Quaternionf.class);
    static final DataTicket<boolean[]> HIDDEN = DataTicket.create("mcforall_hidden", boolean[].class);

    private final EntityDefinition definition;

    @SuppressWarnings({"unchecked", "this-escape"})
    CarriedRenderer(EntityRendererProvider.Context context, EntityDefinition definition) {
        super(context, new CarriedGeoModel(definition.id()), new CarriedAnimatable());
        this.definition = definition;
        this.shadowRadius = definition.scenery() ? 0 : definition.width() / 2;
        if (!definition.glowing().isEmpty()) withRenderLayer(new GlowLayer(this, definition));
    }

    @Override
    public LivingEntityRenderState createRenderState(CarriedAnimatable animatable, CarriedMob entity) {
        return new LivingEntityRenderState();
    }

    @Override
    public void extractRenderState(CarriedMob entity, LivingEntityRenderState state, float partialTick) {
        // GeckoLib turns every render state into a GeoRenderState at run time, which the compiler cannot see
        GeoRenderState geo = (GeoRenderState) (Object) state;
        geo.addGeckolibData(POSE, entity.animate(partialTick).copy());
        Quaternionf turn = definition.turnsFreely() ? entity.turn(partialTick) : null;
        if (turn != null) geo.addGeckolibData(TURN, turn);
        if (!definition.visibleWhen().isEmpty()) {
            Set<String> flags = entity.flags();
            boolean[] hidden = new boolean[definition.rig().bones.size()];
            for (int i = 0; i < hidden.length; i++) {
                hidden[i] = !definition.isBoneVisible(definition.rig().bones.get(i).name(), flags);
            }
            geo.addGeckolibData(HIDDEN, hidden);
        }
        super.extractRenderState(entity, state, partialTick);
        if (entity.definition().deathClip() >= 0) {
            // Its own death clip shows dying: no vanilla tipping over, and red only for the blow itself
            state.deathTime = 0;
        }
    }

    /** Free physics turn the whole picture around its middle, before anything else. */
    @Override
    @SuppressWarnings({"rawtypes", "unchecked"}) // see extractRenderState
    protected void applyRotations(RenderPassInfo info, PoseStack stack, float scale) {
        Quaternionf turn = (Quaternionf) info.getGeckolibData(TURN);
        if (turn != null) {
            float half = definition.height() / 2;
            stack.translate(0, half, 0);
            stack.mulPose(turn);
            stack.translate(0, -half, 0);
        }
        super.applyRotations(info, stack, scale);
    }

    @Override
    @SuppressWarnings("rawtypes") // see extractRenderState
    public void adjustModelBonesForRender(RenderPassInfo info, BoneSnapshots bones) {
        Pose pose = (Pose) info.getGeckolibData(POSE);
        if (pose == null) return;
        boolean[] hidden = (boolean[]) info.getGeckolibData(HIDDEN);
        float[] v = pose.values;
        for (int i = 0; i < definition.rig().bones.size(); i++) {
            Rig.Bone bone = definition.rig().bones.get(i);
            BoneSnapshot s = bones.get(bone.name()).orElse(null);
            if (s == null) continue;
            int at = i * Rig.CHANNELS;
            // GeckoLib adds the rest pose itself, and turns X and Y the other way around than the file does
            s.setRotation(-v[at] * Mth.DEG_TO_RAD, -v[at + 1] * Mth.DEG_TO_RAD, v[at + 2] * Mth.DEG_TO_RAD);
            s.setTranslation(v[at + 3], v[at + 4], v[at + 5]);
            s.setScale(v[at + 6], v[at + 7], v[at + 8]);
            s.skipRender(hidden != null && hidden[i]);
        }
    }

    /** With its own death clip, red only shows for the blow itself, not all through dying. */
    @Override
    public int getPackedOverlay(CarriedAnimatable animatable, CarriedMob entity, float u, float partialTick) {
        if (entity.definition().deathClip() < 0) return super.getPackedOverlay(animatable, entity, u, partialTick);
        return net.minecraft.client.renderer.texture.OverlayTexture.pack(net.minecraft.client.renderer.texture.OverlayTexture.u(u),
                net.minecraft.client.renderer.texture.OverlayTexture.v(entity.hurtTime > 0));
    }

    /** The picture is larger than the hitbox: a wing can be in view while the body is not. */
    @Override
    protected AABB getBoundingBoxForCulling(CarriedMob entity) {
        return super.getBoundingBoxForCulling(entity).inflate(definition.reach());
    }

    @Override
    public RenderType getRenderType(LivingEntityRenderState state, Identifier texture) {
        return RenderTypes.entityCutout(texture); // a texel is there or not, as entity_alphatest on Bedrock
    }
}
