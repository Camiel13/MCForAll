package mcforall.runtime.rig;

import mcforall.runtime.ClipState;
import mcforall.runtime.fx.EffectDefinition;

import java.util.Arrays;

/**
 * Turns what an entity plays into a pose, the same way on server and client. The base clip moves the whole body, an
 * action takes over the bones that it moves, and the head turns towards its target on top of both. A bone never jumps:
 * when something else starts to move it, it fades over from where it was, in the time that belongs to the clip that it leaves. It does not halt for that either: it goes on the way that it
 * was going, slower and slower, while the new clip takes over.
 */
public final class Animator {
    public static final float BLEND = 0.25f;
    private static final double JOINS = 0.25;          // seconds
    private static final double UNSEEN = 0.5;          // seconds that who is gone from sight waits for what comes next
    private static final float CARRIES = 1 / 3f;       // of a fade
    private static final double RAISES = 0.35;         // seconds that wings which were held still go up before their first beat
    private static final int POSED = -2;
    private static final int ACTION = 100000;          // runs of actions are numbered from here, runs of bases from 0

    private final Rig rig;
    private final Look look;
    private final Pose plain; // without the turn of the head, so that a fade never starts from a turned neck
    private final Pose out;
    private final Pose target;
    private final Pose from;
    private final int[] source;
    private final double[] since;
    private final int[] lightSource;
    private final double[] lightSince;
    private final Fade[] fades;
    private final Fade[] lightFades;
    private final float[] speeds;                      // of every value of a bone, per second
    private final float[] drift;                       // the same at the moment that its fade began

    // The pose itself waits until somebody asks for it: most creatures on a server walk around while nobody does
    private boolean waits;                             // the last moment has no pose yet
    private boolean missed;                            // nor has the one before that, which is then the clips alone at these times
    private boolean settled;                           // nothing fades any more
    private double baseBefore, actionBefore;
    private double step;                               // seconds since the moment before
    private boolean first;
    private Sway sway;                                 // of that moment, or null

    private double last = Double.NaN;
    private int base = -1;
    private int baseRun;
    private double baseTime;
    private int sequence = -1;
    private int action = -1;
    private double actionTime;
    private int cueRun = -1;
    private double cueBase;
    private double joins;                              // the same for the first moment, see joins()
    private double joined;                             // seconds that its action had gone on for when this began to follow it: 0 for one that it saw begin
    private int cueSequence = -1;
    private int cueAction = -1;
    private double cueTime;
    private double baseFrom;                           // where the base began, when that was not at its start
    private boolean flew, held;                        // its base was a clip of flying; one with its wings held still
    private final Spring yaw = new Spring(0), pitch = new Spring(0), follow = new Spring(1);

    /** {@code bones} share a turn of the head by {@code weights}; {@code yaw} and {@code pitch} are the furthest it goes. {@code quick}: how quickly, per second. */
    public record Look(int[] bones, float[] weights, float yaw, float pitch, float quick) {
        public static final float QUICK = 14;
        private static final float BEHIND = 110, GIVES_UP = 50;       // degrees: from there it follows less and less, and so many further not at all
        public static final Look NONE = new Look(new int[0], new float[0], 0, 0, QUICK);

        /** How far it turns for something that is so many degrees beside it. What passes behind its back it lets go, or its head would swing from one side to the other in one go. */
        float turns(float off) {
            return Math.clamp(off, -yaw, yaw) * Math.clamp((BEHIND + GIVES_UP - Math.abs(off)) / GIVES_UP, 0f, 1f);
        }
    }

    /** A number that goes to another one without a jerk: slowly at first, and it does not go past it. The same at every length of a step. */
    private static final class Spring {
        private double at, speed;

        Spring(double at) {
            this.at = at;
        }

        void go(double to, double quick, double seconds) {
            double off = at - to, more = (speed + quick * off) * seconds, less = Math.exp(-quick * seconds);
            speed = (speed - quick * more) * less;
            at = to + (off + more) * less;
        }

        void set(double to) {
            at = to;
            speed = 0;
        }
    }

    public Animator(Rig rig, Look look) {
        this.rig = rig;
        this.look = look;
        this.plain = new Pose(rig);
        this.out = new Pose(rig);
        this.target = new Pose(rig);
        this.from = new Pose(rig);
        this.source = new int[rig.bones.size()];
        this.since = new double[rig.bones.size()];
        this.lightSource = new int[rig.lights.size()];
        this.lightSince = new double[rig.lights.size()];
        this.fades = new Fade[rig.bones.size()];
        this.lightFades = new Fade[rig.lights.size()];
        this.speeds = new float[plain.values.length];
        this.drift = new float[plain.values.length];
        Arrays.setAll(fades, i -> new Fade());
        Arrays.setAll(lightFades, i -> new Fade());
    }

    /** {@code now}: how long the fade that goes on takes. {@code next}: how long it takes to leave the clip that moves this bone. */
    private static final class Fade {
        float now = BLEND, next = BLEND;

        /** Another clip takes over. An action that begins comes over what is under it in a time of its own. */
        void turn(int from, int to, Rig.Clip clip) {
            now = from < ACTION && to >= ACTION && clip != null ? clip.enter() : next;
            next = clip == null ? BLEND : clip.blend();
        }
    }

    /** The pose at the moment of the last {@link #update} or {@link #go}. It is reused, so copy it to keep it. */
    public Pose pose() {
        if (!waits) return out;
        waits = false;
        if (missed) {
            clips(baseBefore, actionBefore);
            target.copyTo(plain);
            missed = false;
        }
        blend();
        return out;
    }

    /** Receives the sounds and effects that clips start. {@code run} says which start of which clip it was. */
    public interface Cues {
        void sound(EffectDefinition.Cue cue);

        void effect(Rig.EffectCue cue, int run);

        /** The clip passed a named moment, such as "hit". */
        default void mark(Rig.Clip clip, String name, int run) {}
    }

    /** Hand out everything that clips started since the last call. */
    public void cues(Cues out) {
        Rig.Clip ground = clip(base);
        if (cueRun != baseRun) {
            cueRun = baseRun;
            cueBase = baseFrom - 1e-4;
        }
        if (ground != null) {
            pass(ground, cueBase, baseTime, baseRun, out);
            cueBase = baseTime;
        }
        if (cueSequence != sequence) {
            cueSequence = sequence;
            cueAction = action;
            cueTime = joined > 0 ? joined : -1e-4;
            if (joined > 0) goingOn(clip(cueAction), out);
        }
        Rig.Clip over = clip(cueAction);
        if (over == null) return;
        double to = action == cueAction ? actionTime : over.length();
        pass(over, cueTime, to, ACTION + sequence, out);
        cueTime = to;
        if (action != cueAction) cueAction = -1;
    }

    /** What still comes out of a clip for who comes to see it halfway. Its gate stands somewhere else, and what is over is not made up for. */
    private void goingOn(Rig.Clip clip, Cues out) {
        if (clip == null || clip.loops()) return;
        for (Rig.EffectCue e : clip.effects()) {
            if (e.start() > joined || e.end() <= joined || clip.gate() != null && clip.gate().locator().equals(e.locator())) continue;
            out.effect(new Rig.EffectCue((float) joined, e.end(), e.effect(), e.locator()), ACTION + sequence);
        }
    }

    private static void pass(Rig.Clip clip, double from, double to, int run, Cues out) {
        if (clip.sounds().isEmpty() && clip.effects().isEmpty() && clip.marks().isEmpty()) return;
        int last = clip.loops() ? (int) (to / clip.length()) : 0;
        for (int k = clip.loops() ? (int) (Math.max(0, from) / clip.length()) : 0; k <= last; k++) {
            double start = k * (double) clip.length();
            for (EffectDefinition.Cue s : clip.sounds()) {
                if (start + s.at() > from && start + s.at() <= to) out.sound(s);
            }
            for (Rig.EffectCue e : clip.effects()) {
                if (start + e.start() > from && start + e.start() <= to) out.effect(e, run);
            }
            for (var m : clip.marks().entrySet()) {
                if (start + m.getValue() > from && start + m.getValue() <= to) out.mark(clip, m.getKey(), run);
            }
        }
    }

    /** Whether the clip that a cue came from still plays. */
    public boolean plays(int run) {
        return run == baseRun || action >= 0 && run == ACTION + sequence;
    }

    /** The action that plays, or null. */
    public Rig.Clip acts() {
        return clip(action);
    }

    /** Its action goes on for so many seconds already, before the first {@link #go}: somebody comes near, or it came near them. A moment is only the way of the message. */
    public void joins(double seconds) {
        joins = seconds < JOINS ? 0 : seconds;
    }

    /** How far its action was when this began to follow it, or 0 when it saw that begin. */
    public double joined() {
        return joined;
    }

    /** Which start of which clip its action is, as {@link Cues} counts them. */
    public int run() {
        return ACTION + sequence;
    }

    /** Seconds since the current action started, or -1 when there is none. */
    public double actionTime() {
        return action < 0 ? -1 : actionTime;
    }

    /** Seconds in the base clip. */
    public double baseTime() {
        return baseTime;
    }

    /**
     * Go to a moment. {@code now}: seconds on a clock that only goes forward. {@code speed}: how fast it walks, in
     * blocks per second. {@code lookYaw}, {@code lookPitch}: where the head wants to look, in degrees from the body.
     */
    public Pose update(ClipState s, double now, double speed, float lookYaw, float lookPitch) {
        return update(s, now, speed, lookYaw, lookPitch, null, false);
    }

    /** {@code sway}: how the body answers to its real movement, already brought to this moment, or null. {@code flying}: its base is a clip of flying. */
    public Pose update(ClipState s, double now, double speed, float lookYaw, float lookPitch, Sway sway, boolean flying) {
        go(s, now, speed, lookYaw, lookPitch, sway, flying, false);
        return pose();
    }

    /** The same without the pose: that is worked out when somebody asks for {@link #pose}. The poses that come later are the same whether anybody did or not. {@code still}: its wings are held still in that base. */
    public void go(ClipState s, double now, double speed, float lookYaw, float lookPitch, Sway sway, boolean flying, boolean still) {
        double passed = Double.isNaN(last) ? 0 : Math.clamp(now - last, 0.0, 0.5);
        Rig.Clip acting = clip(action);
        boolean ends = acting != null && over(acting, s, actionTime + passed);
        boolean change = ends || s.posed() || s.base() != base || s.sequence() != sequence;
        if (change || !settled) pose();                                     // a fade begins where it was, and goes on from there
        else missed = waits;
        if (change) settled = false;
        first = Double.isNaN(last);
        step = passed;
        last = first ? now : Math.max(now, last);
        baseBefore = baseTime;
        actionBefore = actionTime;
        this.sway = sway;

        if (s.posed()) {
            plain.rest();
            Rig.Clip frozen = clip(s.action()), under = clip(s.base());
            if (frozen != null) {
                if (!frozen.loops() && under != null) plain.apply(under, under.time(s.pose()));
                plain.apply(frozen, frozen.time(s.pose()));
            }
            plain.copyTo(out);
            Arrays.fill(source, POSED);
            Arrays.fill(lightSource, POSED);
            Arrays.fill(speeds, 0);
            for (Fade[] all : new Fade[][]{fades, lightFades}) for (Fade f : all) f.next = BLEND;
            sequence = s.sequence();
            action = -1;
            settled = false;
            return;
        }

        Rig.Clip ground = clip(s.base());
        if (s.base() != base) {
            // Steps and beats go on where they were: a wing that is up when it begins to hover is up in the other clip as well
            Rig.Clip old = clip(base);
            boolean same = old != null && ground != null && old.loops() && ground.loops() && (flying && flew || old.speed() > 0 && ground.speed() > 0);
            baseFrom = same ? old.time(baseTime) / old.length() * ground.length() : 0;
            // After a glide a beat has to come at once: from shortly before the wings are up, which is where a beat begins
            if (same && flying && held && !still) baseFrom = Math.max(0, ground.length() - RAISES);
            base = s.base();
            baseRun++;
            baseTime = baseFrom;
        } else if (ground != null) {
            baseTime += ground.speed() > 0 ? step * Math.clamp(speed / ground.speed(), 0.0, 3.0) : sway != null && flying ? step * sway.beat() : step;
        }
        flew = flying;
        held = still;
        if (s.sequence() != sequence) {
            sequence = s.sequence();
            action = s.action();
            actionTime = joined = first ? joins : 0;
        } else {
            actionTime += step;
        }
        Rig.Clip over = clip(action);
        if (over != null && over(over, s, actionTime)) {
            action = -1;
            over = null;
        }
        head(over != null ? over : ground, lookYaw, lookPitch);
        waits = true;
    }

    /**
     * Whether a clip is over. A clock here is often a tick ahead of the word that something else begins: who is gone from sight at the end of a clip then showed up for a moment, before it came out
     * somewhere else. So that one waits for the word.
     */
    private boolean over(Rig.Clip c, ClipState s, double time) {
        if (s.action() < 0) return true;
        if (!c.loop().equals("once") || time < c.length()) return false;
        if (!rig.fades() || time >= c.length() + UNSEEN) return true;
        target.rest();
        target.apply(c, c.length());
        return rig.seen(target) > 0.01f;
    }

    /** What the clips alone say, at so many seconds in each. */
    private void clips(double base, double acting) {
        Rig.Clip ground = clip(this.base), over = clip(action);
        target.rest();
        if (ground != null) target.apply(ground, ground.time(base));
        if (over != null) target.apply(over, over.time(acting));
    }

    private void blend() {
        Rig.Clip ground = clip(base), over = clip(action);
        clips(baseTime, actionTime);
        settled = true;
        for (int b = 0; b < source.length; b++) {
            int mine = over != null && over.moves()[b] ? ACTION + sequence : baseRun;
            if (mine != source[b]) {
                if (!first) System.arraycopy(plain.values, b * Rig.CHANNELS, from.values, b * Rig.CHANNELS, Rig.CHANNELS);
                System.arraycopy(speeds, b * Rig.CHANNELS, drift, b * Rig.CHANNELS, Rig.CHANNELS);
                since[b] = first ? Double.NEGATIVE_INFINITY : last - Math.min(step, 0.05);             // since the picture before this one, or it would stand still for one
                fades[b].turn(source[b], mine, mine >= ACTION ? over : ground);
                source[b] = mine;
            }
            float w = weight(since[b], fades[b].now), on = w >= 1f ? 0 : carried(last - since[b], fades[b].now);
            settled &= w >= 1f;
            for (int k = b * Rig.CHANNELS; k < (b + 1) * Rig.CHANNELS; k++) {
                float was = plain.values[k], left = from.values[k] + (k % Rig.CHANNELS < 6 ? drift[k] * on : 0);       // a size does not go on
                plain.values[k] = w >= 1f ? target.values[k] : left + (target.values[k] - left) * w;
                if (step > 1e-4) speeds[k] = first ? 0 : (float) ((plain.values[k] - was) / step);
            }
        }
        for (int l = 0; l < lightSource.length; l++) {
            int mine = over != null && lit(over, l) ? ACTION + sequence : baseRun;
            if (mine != lightSource[l]) {
                from.lights[l] = plain.lights[l];
                lightSince[l] = first ? Double.NEGATIVE_INFINITY : last;
                lightFades[l].turn(lightSource[l], mine, mine >= ACTION ? over : ground);
                lightSource[l] = mine;
            }
            float w = weight(lightSince[l], lightFades[l].now);
            settled &= w >= 1f;
            plain.lights[l] = from.lights[l] + (target.lights[l] - from.lights[l]) * w;
        }
        plain.copyTo(out);
        for (int i = 0; i < look.bones().length; i++) {
            float w = look.weights()[i] * (float) follow.at;
            out.turn(look.bones()[i], (float) pitch.at * w, (float) yaw.at * w, 0);
        }
        if (sway != null) sway.apply(out);
    }

    /** Where its head is on the way to where it wants to look. */
    private void head(Rig.Clip playing, float lookYaw, float lookPitch) {
        if (look.bones().length == 0) return;
        float much = playing != null ? playing.look() : 1f, side = look.turns(lookYaw), up = Math.clamp(lookPitch, -look.pitch(), look.pitch());
        if (first) {
            follow.set(much);
            yaw.set(side);
            pitch.set(up);
            return;
        }
        follow.go(much, look.quick(), step);
        yaw.go(side, look.quick(), step);
        pitch.go(up, look.quick(), step);
    }

    private Rig.Clip clip(int i) {
        return i < 0 || i >= rig.clips.size() ? null : rig.clips.get(i);
    }

    private static boolean lit(Rig.Clip clip, int light) {
        for (Rig.Track t : clip.lights()) if (t.bone() == light) return true;
        return false;
    }

    /** For how many seconds of its old speed something has gone on, so long after a fade began: ever slower, a third of the fade at most. */
    private static float carried(double since, float fade) {
        double slows = fade * CARRIES;
        return slows <= 0 || Double.isInfinite(since) ? 0 : (float) (slows * (1 - Math.exp(-since / slows)));
    }

    private float weight(double start, float fade) {
        float u = fade <= 0 ? 1 : (float) Math.clamp((last - start) / fade, 0.0, 1.0);
        return u * u * (3 - 2 * u);
    }
}
