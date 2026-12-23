package mcforall.runtime.rig;

/** The short jerk backwards of a creature that is hit, on top of whatever it does: no clip is broken off. Bedrock has the same formula in its pack, see {@code _jolt} in export/bedrock.py. */
public final class Jolt {
    private static final float RISES = 0.06f, FALLS = 0.11f;         // seconds: to its strongest, and in which it then loses two thirds

    private Jolt() {}

    /** From 0 to 1. {@code hurtTime}: the ticks that vanilla still counts down after a blow, from 10. */
    public static float at(float hurtTime) {
        if (!(hurtTime > 0)) return 0;
        float t = (10 - Math.min(10, hurtTime)) / 20;
        return t < RISES ? t / RISES : (float) Math.exp((RISES - t) / FALLS) * Math.min(1, hurtTime / 2);       // to 0 before the count is over
    }
}
