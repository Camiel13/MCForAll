package mcforall.runtime.mixin.client;

import com.llamalad7.mixinextras.sugar.Local;
import mcforall.runtime.client.Director;
import mcforall.runtime.client.Shake;
import mcforall.runtime.fx.CameraPath;
import net.minecraft.client.Camera;
import net.minecraft.world.phys.Vec3;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

@Mixin(Camera.class)
abstract class CameraMixin {
    @Shadow private float xRot;
    @Shadow private float yRot;
    @Shadow private Vec3 position;

    @Shadow
    protected abstract void setRotation(float yRot, float xRot);

    @Shadow
    protected abstract void setPosition(Vec3 position);

    @Shadow
    protected abstract void move(float forward, float up, float side);

    @Inject(method = "alignWithEntity", at = @At("TAIL"))
    private void mcforall$direct(CallbackInfo info, @Local(argsOnly = true) float partialTick) {
        CameraPath.Pose pose = Director.camera(position, yRot, xRot, partialTick);
        if (pose != null) {
            setPosition(pose.at());
            setRotation(pose.yaw(), pose.pitch());
        }
        float[] shake = Shake.now();
        if (shake == null) return;
        setRotation(yRot + shake[0], Math.clamp(xRot + shake[1], -90f, 90f));
        move(0, shake[2], shake[3]);
    }
}
