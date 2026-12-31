package mcforall.runtime.client;

import mcforall.runtime.CarriedMob;
import mcforall.runtime.rig.Pose;
import net.minecraft.client.renderer.entity.state.LivingEntityRenderState;
import org.joml.Quaternionf;

/** What the renderer needs to know of one entity in one frame. */
final class CarriedState extends LivingEntityRenderState {
    Pose pose;
    int variant;
    boolean[] hidden;        // per bone, or null
    CarriedMob.Cut cut;      // the gate that it goes through, or null
    Quaternionf turn;        // for free physics, or null
    float flinch;            // degrees that it leans back from a blow
    float roll, pitch, press, middle;        // how its body answers to its movement, see Sway
}
