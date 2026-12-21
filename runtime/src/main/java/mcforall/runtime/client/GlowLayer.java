package mcforall.runtime.client;

import com.geckolib.cache.model.GeoBone;
import com.geckolib.renderer.base.RenderPassInfo;
import com.geckolib.renderer.layer.GeoRenderLayer;
import com.geckolib.util.RenderUtil;
import com.mojang.blaze3d.vertex.PoseStack;
import com.mojang.blaze3d.vertex.VertexConsumer;
import mcforall.runtime.EntityDefinition;
import mcforall.runtime.rig.Pose;
import net.minecraft.client.renderer.SubmitNodeCollector;
import net.minecraft.client.renderer.rendertype.RenderType;

import java.util.HashSet;
import java.util.Set;

/** Draws the glowing bones once more as light on top, each as strong as its light is in the pose. */
@SuppressWarnings({"rawtypes", "unchecked"}) // render states only become GeoRenderStates at run time, through GeckoLib's mixin
final class GlowLayer extends GeoRenderLayer {
    private final EntityDefinition definition;
    private final RenderType type;
    private final Set<String> path = new HashSet<>(); // glowing bones and everything above them

    GlowLayer(CarriedRenderer renderer, EntityDefinition definition) {
        super(renderer);
        this.definition = definition;
        this.type = Light.of(definition.id().withPath(p -> "textures/entity/" + p + "_glow.png"));
        for (String name : definition.glowing()) {
            for (int b = definition.rig().bone(name); b >= 0; b = definition.rig().bones.get(b).parent()) {
                path.add(definition.rig().bones.get(b).name());
            }
        }
    }

    @Override
    public void submitRenderTask(RenderPassInfo info, SubmitNodeCollector collector) {
        Pose pose = (Pose) info.getGeckolibData(CarriedRenderer.POSE);
        if (!info.willRender() || pose == null) return;
        boolean[] hidden = (boolean[]) info.getGeckolibData(CarriedRenderer.HIDDEN);
        collector.order(1).submitCustomGeometry(info.poseStack(), type, (at, out) -> {
            PoseStack stack = info.poseStack();
            stack.pushPose();
            stack.last().set(at);
            info.renderPosed(() -> {
                for (GeoBone bone : info.model().topLevelBones()) draw(info, pose, hidden, bone, stack, out);
            });
            stack.popPose();
        });
    }

    private void draw(RenderPassInfo info, Pose pose, boolean[] hidden, GeoBone bone, PoseStack stack, VertexConsumer out) {
        if (!path.contains(bone.name())) return;
        stack.pushPose();
        RenderUtil.prepMatrixForBoneAndUpdateListeners(stack, bone, info);
        int index = definition.rig().bone(bone.name());
        if (definition.glowing().contains(bone.name()) && (hidden == null || index < 0 || !hidden[index])) {
            int light = definition.rig().bones.get(index).light();
            float strength = light < 0 ? 1f : pose.lights[light];
            if (strength > 0.01f) bone.render(info, stack, out, info.packedLight(), info.packedOverlay(), Light.color(strength));
        }
        for (GeoBone child : bone.children()) draw(info, pose, hidden, child, stack, out);
        stack.popPose();
    }
}
