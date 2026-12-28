package mcforall.runtime.client;

import net.minecraft.client.Camera;
import net.minecraft.client.particle.Particle;
import net.minecraft.world.phys.Vec3;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Iterator;
import java.util.List;
import java.util.Queue;

/**
 * The game draws particles in the order in which they began. A light that is just born then shines through the smoke before it, and is gone when the next puff comes: it flickers. So ours are drawn from
 * far to near, after those of the game, and what lies on the ground comes first.
 */
public final class FarFirst {
    private record Far(EffectParticle particle, double much) {}

    private FarFirst() {}

    public static <P extends Particle> Iterator<P> of(Queue<P> all, Camera camera, float partialTick) {
        boolean any = false;
        for (P p : all) any |= p instanceof EffectParticle;
        if (!any) return all.iterator();
        List<P> out = new ArrayList<>(all.size());
        List<Far> ours = new ArrayList<>();
        Vec3 eye = camera.position();
        for (P p : all) {
            if (p instanceof EffectParticle e) ours.add(new Far(e, e.far(eye, partialTick)));
            else out.add(p);
        }
        for (Far f : sorted(ours)) {
            @SuppressWarnings("unchecked") P p = (P) f.particle;
            out.add(p);
        }
        return out.iterator();
    }

    /** What is equally far stays in the order in which it began. */
    private static Far[] sorted(List<Far> ours) {
        Far[] all = ours.toArray(Far[]::new);
        Arrays.sort(all, (a, b) -> Double.compare(b.much, a.much));
        return all;
    }
}
