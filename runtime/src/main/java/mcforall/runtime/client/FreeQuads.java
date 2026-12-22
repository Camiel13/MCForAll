package mcforall.runtime.client;

//? if >=1.21.9
import net.minecraft.client.particle.SingleQuadParticle;

/** The game keeps particles as squares. This is for what has another shape, such as a picture that is cut to the blocks it lies on. */
public interface FreeQuads {
    /** {@code corners}: x, y, z, u and v of four corners, one after the other, and the color of each. */
    void mcforall$quad(SingleQuadParticle.Layer layer, float[] corners, int[] colors, int light);
}
//? end
