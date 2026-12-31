package mcforall.runtime.client;

import mcforall.runtime.CarriedMob;
import mcforall.runtime.EntityDefinition;
import mcforall.runtime.fx.EffectDefinition;
import mcforall.runtime.fx.EffectDefinition.Emitter;
import mcforall.runtime.fx.EffectFromPayload;
import mcforall.runtime.fx.EffectPayload;
import mcforall.runtime.fx.Effects;
import mcforall.runtime.fx.Piece;
import mcforall.runtime.fx.Sounds;
import mcforall.runtime.fx.Spots;
import mcforall.runtime.fx.Stage;
import mcforall.runtime.rig.Animator;
import mcforall.runtime.rig.Lively;
import mcforall.runtime.rig.Rig;
import net.minecraft.client.Minecraft;
import net.minecraft.client.multiplayer.ClientLevel;
import net.minecraft.resources.Identifier;
import net.minecraft.sounds.SoundEvent;
import net.minecraft.sounds.SoundSource;
import net.minecraft.util.RandomSource;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.phys.Vec3;

import java.util.ArrayList;
import java.util.Iterator;
import java.util.List;
import java.util.Map;
import java.util.WeakHashMap;

/** Plays effects on a Java client: those that the server sends, and those that belong to the clips of creatures. */
final class EffectPlayer {
    private static final double TICK = 0.05;
    private static final double FASTEST = 12;          // blocks in one tick; what goes further did not fly there
    private static final List<Running> RUNNING = new ArrayList<>();
    private static int started;
    private static final double CARRIED_SEEN = 72;
    private static final Map<CarriedMob, boolean[]> CARRIED = new WeakHashMap<>();
    private static ClientLevel world;

    /** Where an effect comes out of. A place of null means that it is over. */
    interface Source {
        Vec3 at();

        Vec3 forward();

        /** How many times as lively as usual it is. */
        default float livelier() {
            return 1;
        }
    }

    private static final class Running {
        final EffectDefinition effect;
        final Source source;
        final Entity entity;
        final float scale, length, reach;
        final float[] owed;
        final int seed;
        float ahead = Float.NaN;                       // see EffectPayload
        boolean loops, rises;                          // rises: what is lighter than air goes up
        Vec3 last, stood;
        double age, total;                             // seconds since it began, or since it last began again; and since it was made

        Running(EffectDefinition effect, Source source, Entity entity, float scale, float length, int seed, float reach) {
            this.seed = seed;
            this.effect = effect;
            this.source = source;
            this.entity = entity;
            this.scale = scale;
            this.length = length;
            this.reach = reach;
            this.owed = new float[effect.emitters().size()];
        }

        /** Whether what it comes out of teleported since the last tick. The tip of a wing goes much faster than the creature itself, and that is none. */
        boolean jumped() {
            if (entity == null) return false;
            Vec3 before = stood;
            stood = entity.position();
            return before != null && before.distanceToSqr(stood) > 16;
        }
    }

    private EffectPlayer() {}

    /** The server says out of what place of a creature it comes; here it comes out of there as it is drawn. A line still ends where it did. */
    static void receive(EffectFromPayload p) {
        ClientLevel level = Minecraft.getInstance().level;
        EffectPayload e = p.effect();
        Vec3 at = level != null && level.getEntity(p.whose()) instanceof CarriedMob m && !m.isRemoved() ? m.locator(p.place()) : null;
        if (at != null && Double.isFinite(at.lengthSqr())) {
            Vec3 way = e.reach() > 0 ? e.at().add(e.forward().scale(e.reach() * e.scale())).subtract(at) : e.forward();
            double far = way.length();
            if (far > 0.01) e = new EffectPayload(e.effect(), at, way.scale(1 / far), e.reach() > 0 ? (float) (far / e.scale()) : 0, e.scale(), e.length(), e.seed(), e.on(), e.ahead());
        }
        receive(e);
    }

    static void receive(EffectPayload p) {
        EffectDefinition d = Effects.get(p.effect());
        if (d == null) return;
        ClientLevel level = Minecraft.getInstance().level;
        Entity on = p.on() == 0 || level == null ? null : level.getEntity(p.on() - 1);
        Source here = new Source() {
            @Override
            public Vec3 at() {
                return on == null ? p.at() : on.isRemoved() ? null : Effects.middle(on);
            }

            @Override
            public Vec3 forward() {
                return p.forward();
            }
        };
        started++;
        Running r = new Running(d, here, on, p.scale(), p.length(), p.seed(), p.reach());
        r.ahead = p.ahead();
        RUNNING.add(r);
    }

    /** Out of the world: nothing of it stays behind. */
    static void clear() {
        RUNNING.clear();
        CARRIED.clear();
        world = null;
    }

    /** Once per tick, after the entities have moved. */
    static void tick(ClientLevel level) {
        Director.tick(level);
        if (level != world) {
            RUNNING.clear();
            CARRIED.clear();
            world = level;
        }
        if (!level.tickRateManager().runsNormally()) return;     // after /tick freeze its particles stand still, and so does what makes them
        for (Entity e : level.entitiesForRendering()) {
            if (e instanceof CarriedMob m) {
                m.cues(new ClipCues(m));
                carry(m);
            }
        }
        for (Iterator<Running> i = RUNNING.iterator(); i.hasNext(); ) {
            if (!step(level, i.next())) i.remove();
        }
    }

    /** Start whatever this creature always has. It stops by itself when the creature goes or its flag changes. */
    private static void carry(CarriedMob m) {
        List<EntityDefinition.Attached> all = m.definition().attached();
        if (all.isEmpty()) return;
        boolean[] on = CARRIED.computeIfAbsent(m, k -> new boolean[all.size()]);
        for (int i = 0; i < on.length; i++) {
            EntityDefinition.Attached a = all.get(i);
            EffectDefinition d = a.effect() == null ? null : Effects.get(a.effect());
            if (on[i] || d == null || !shows(m, a)) continue;
            on[i] = true;
            int which = i;
            Stage.Spot first = m.spot(a);
            if (first == null && a.ground()) {         // no ground there: perhaps later
                on[i] = false;
                continue;
            }
            Running r = new Running(d, new Source() {
                private Stage.Spot spot = first;
                private int seen = m.tickCount;
                private float livelier = 1;

                @Override
                public Vec3 at() {
                    if (!shows(m, a)) spot = null;
                    else if (!a.ground()) spot = m.spot(a);
                    else if (m.tickCount != seen && (m.tickCount % 10 == 0 || m.getDeltaMovement().lengthSqr() > 1e-4)) spot = m.spot(a);          // the ground does not change so often
                    if (m.tickCount != seen && !a.stirs().by().isEmpty()) livelier = Lively.stirred(livelier, m.wants(a.stirs()), 0.05f);
                    seen = m.tickCount;
                    if (spot != null) return spot.at();
                    on[which] = false;
                    return null;
                }

                @Override
                public Vec3 forward() {
                    return spot == null ? null : spot.way();
                }

                @Override
                public float livelier() {
                    return livelier;
                }
            }, m, 1f, d.length(), m.getId(), 0);
            r.loops = true;
            r.rises = a.rises();
            started++;
            RUNNING.add(r);
        }
    }

    private static boolean shows(CarriedMob m, EntityDefinition.Attached a) {
        var player = Minecraft.getInstance().player;
        return !m.isRemoved() && !m.isInvisible() && !m.gone(m.locator(a.at())) && EntityDefinition.holds(a.when(), m.flags()) && (player == null || player.distanceToSqr(m) < CARRIED_SEEN * CARRIED_SEEN);
    }

    private static boolean step(ClientLevel level, Running r) {
        Vec3 at = r.source.at(), forward = r.source.forward();
        if (at == null || forward == null) return false;
        Vec3 moved = r.last == null ? Vec3.ZERO : at.subtract(r.last);
        if (moved.lengthSqr() > (r.jumped() ? 0 : FASTEST * FASTEST)) moved = Vec3.ZERO;
        r.last = at;
        for (EffectDefinition.Cue s : r.effect.sounds()) {
            if (s.at() >= r.age - 1e-6 && s.at() < r.age + TICK - 1e-6) sound(s, at, r.entity);
        }
        boolean more = false;
        float many = many() * r.source.livelier();
        Vec3 looks = forward;
        for (int k = 0; k < r.owed.length; k++) {
            Emitter e = r.effect.emitters().get(k);
            forward = r.rises && e.more().rises() ? new Vec3(0, 1, 0) : looks;
            double end = e.start() + (e.length() < 0 ? r.length : e.length());
            if (e.paths().length > 0) {
                if (e.start() < r.age - 1e-6) continue;
                more = true;
                if (e.start() >= r.age + TICK - 1e-6) continue;
                for (Piece piece : Piece.of(e, r.seed + (int) Math.round(r.total * 20), at, forward, r.scale, r.reach)) add(new EffectParticle(level, r.effect, e, piece, r.scale));
            } else if (e.burst() > 0) {
                if (e.start() < r.age - 1e-6) continue;
                more = true;
                if (e.start() >= r.age + TICK - 1e-6) continue;
                if (e.more().spots() != null) {
                    Vec3 ahead = Float.isNaN(r.ahead) ? Spots.ahead(forward, null) : Vec3.directionFromRotation(0, r.ahead);
                    for (Vec3 spot : Spots.of(level, e, at, ahead, r.scale)) emit(level, r, e, spot, forward, moved, 0);
                    continue;
                }
                int n = e.burst() <= 2 ? e.burst() : Math.max(1, Math.round(e.burst() * many));
                for (int i = 0; i < n; i++) emit(level, r, e, from(r, e, at, forward), forward, moved, 0);
            } else if (r.age < end - 1e-6) {
                more = true;
                if (r.age < e.start() - 1e-6) continue;
                r.owed[k] += e.rate() * (float) TICK * (e.attach() ? r.source.livelier() : many); // a glow of few particles would flicker
                int n = (int) r.owed[k];
                r.owed[k] -= n;
                // Spread over the tick, so that a fast stream has no gaps
                for (int i = 0; i < n; i++) emit(level, r, e, from(r, e, at, forward), forward, moved, (i + level.getRandom().nextFloat()) / n);
            }
        }
        r.age += TICK;
        r.total += TICK;
        if (r.loops) {
            if (r.age >= r.length - 1e-6) r.age = 0;
            return true;
        }
        return more || r.effect.sounds().stream().anyMatch(s -> s.at() >= r.age - 1e-6);
    }

    /** The share of particles that the player asked for. */
    private static float many() {
        return switch (Minecraft.getInstance().options.particles().get()) {
            case ALL -> 1f;
            case DECREASED -> 0.6f;
            case MINIMAL -> 0.3f;
        };
    }

    private static Vec3 from(Running r, Emitter e, Vec3 at, Vec3 forward) {
        return e.more().there() ? at.add(forward.scale((r.reach > 0 ? r.reach : r.effect.reach()) * r.scale)) : at;
    }

    private static void emit(ClientLevel level, Running r, Emitter e, Vec3 at, Vec3 forward, Vec3 moved, float back) {
        emit(level, r.effect, e, at, forward, moved, back, r.scale, r.source, r.total);
    }

    /** What a particle leaves where it is: on its way, or when it is over. It goes up. {@code speed}: of that particle, in blocks per second. */
    static void leave(ClientLevel level, EffectDefinition effect, Emitter e, Vec3 at, Vec3 speed, float scale) {
        int n = e.burst() <= 2 ? Math.max(1, e.burst()) : Math.max(1, Math.round(e.burst() * many()));
        for (int i = 0; i < n; i++) emit(level, effect, e, at, new Vec3(0, 1, 0), speed.scale(TICK), 0, scale, null, 0);
    }

    /** {@code back}: which part of the last tick ago it came out. {@code total}: seconds since the effect was made. */
    private static void emit(ClientLevel level, EffectDefinition effect, Emitter e, Vec3 at, Vec3 forward, Vec3 moved, float back, float scale, Source source, double total) {
        RandomSource random = level.getRandom();
        if (e.more().upward()) forward = new Vec3(0, 1, 0);
        Vec3 way, side = Piece.side(forward), up = forward.cross(side);
        if (e.flat()) {
            double a = random.nextDouble() * Math.PI * 2;
            way = new Vec3(Math.cos(a), 0.06, Math.sin(a));
        } else {
            double a = random.nextDouble() * Math.PI * 2, cos = 1 - random.nextDouble() * (1 - Math.cos(Math.toRadians(e.spread()))),
                    sin = Math.sqrt(Math.max(0, 1 - cos * cos));
            way = forward.scale(cos).add(side.scale(Math.cos(a) * sin)).add(up.scale(Math.sin(a) * sin));
        }
        Vec3 start = (e.attach() ? at : at.subtract(moved.scale(back))).add((e.facing().equals("level") ? new Vec3(0, 1, 0) : forward).scale(e.ahead() * scale));
        if (e.height() >= 0) {
            start = start.add((random.nextDouble() * 2 - 1) * e.area() * scale, random.nextDouble() * e.height() * scale, (random.nextDouble() * 2 - 1) * e.area() * scale);
        } else if (e.area() > 0) {
            Vec3 d = new Vec3(random.nextGaussian(), random.nextGaussian(), random.nextGaussian()).normalize();
            start = start.add(d.scale(e.area() * scale * Math.cbrt(random.nextDouble())));
        }
        if (e.orbit() != null) {
            add(new EffectParticle(level, effect, e, start, scale, (float) (back * TICK), Circle.of(e.orbit(), side, up, forward, total - back * TICK, random),
                    e.attach() ? source : null, side, up));
            return;
        }
        double speed = (e.speedLow() + (e.speedHigh() - e.speedLow()) * random.nextDouble()) * scale, late = back * TICK;
        Vec3 v = way.scale(speed).add(moved.scale(e.inherit() / TICK));
        add(new EffectParticle(level, effect, e, start.add(v.scale(late)), v, scale, (float) late, null, e.attach() ? source : null, side, up));
    }

    /** Around what a particle with an orbit goes: two ways across and the axis, and the angle in degrees where it begins. */
    record Circle(EffectDefinition.Orbit orbit, Vec3 a, Vec3 b, Vec3 axis, double first) {
        static Circle of(EffectDefinition.Orbit o, Vec3 side, Vec3 up, Vec3 forward, double age, RandomSource random) {
            double first = o.arms() > 0 ? random.nextInt(o.arms()) * 360.0 / o.arms() + o.sweep() * age : random.nextDouble() * 360;
            if (o.around().equals("up")) return new Circle(o, new Vec3(1, 0, 0), new Vec3(0, 0, 1), new Vec3(0, 1, 0), first);
            if (o.around().equals("forward")) return new Circle(o, side, up, forward, first);
            double a = random.nextDouble() * Math.PI * 2, b = Math.acos(1 - 2 * random.nextDouble());
            Vec3 axis = new Vec3(Math.cos(a) * Math.sin(b), Math.cos(b), Math.sin(a) * Math.sin(b)), across = new Vec3(-Math.sin(a), 0, Math.cos(a));
            return new Circle(o, across, axis.cross(across), axis, first);
        }

        /** The same around something that looks another way now. */
        Circle along(Vec3 forward) {
            if (!orbit.around().equals("forward")) return this;
            Vec3 side = Piece.side(forward);
            return new Circle(orbit, side, forward.cross(side), forward, first);
        }

        /** Its place from the middle after so many seconds, at part {@code u} of its life. {@code more}: degrees that it went further than usual. */
        Vec3 place(double seconds, float u, double more) {
            double angle = Math.toRadians(first + orbit.turn() * seconds + more), far = Emitter.at(orbit.radius(), 1, 0, u);
            return a.scale(Math.cos(angle) * far).add(b.scale(Math.sin(angle) * far)).add(axis.scale(Emitter.at(orbit.rise(), 1, 0, u)));
        }
    }

    private static void add(EffectParticle p) {
        Minecraft.getInstance().particleEngine.add(p);
    }

    private static void sound(EffectDefinition.Cue s, Vec3 at, Entity entity) {
        Minecraft mc = Minecraft.getInstance();
        float pitch = Sounds.pitch(s.sound(), s.pitch(), world.getRandom().nextFloat());
        for (Sounds.Heard h : Sounds.heard(s.sound(), s.range(), s.volume(), Math.sqrt(mc.getSoundManager().getListenerTransform().position().distanceToSqr(at)))) {
            SoundEvent event = SoundEvent.createVariableRangeEvent(h.id());
            mc.getSoundManager().playDelayed(new Voice(event, SoundSource.NEUTRAL, h.volume(), pitch, at, entity, world.getRandom().nextLong()), h.delay());
        }
    }

    /** Sounds and effects of the clips of one creature. */
    private record ClipCues(CarriedMob mob) implements Animator.Cues {
        @Override
        public void sound(EffectDefinition.Cue cue) {
            EffectPlayer.sound(cue, mob.position(), mob);
        }

        @Override
        public void effect(Rig.EffectCue cue, int run) {
            EffectDefinition d = Effects.get(cue.effect());
            if (d == null) return;
            Rig.Gate gate = mob.gate();
            boolean stays = gate != null && gate.locator().equals(cue.locator()) && cue.start() >= gate.start();
            CarriedMob.Cut at = stays ? mob.cut() : null;                  // a gate stands still, whoever goes through it
            Vec3 way = at == null ? null : gate.out() ? at.way().scale(-1) : at.way();
            Source mouth = new Source() {
                @Override
                public Vec3 at() {
                    if (at != null) return mob.isRemoved() ? null : at.at();
                    return mob.isRemoved() || !mob.plays(run) ? null : mob.locator(cue.locator());
                }

                @Override
                public Vec3 forward() {
                    return at != null ? way : mob.locatorDirection(cue.locator());
                }
            };
            started++;
            RUNNING.add(new Running(d, mouth, mob, 1f, cue.end() - cue.start(), run, 0));
        }
    }

    /** For the test lab: how many effects have begun since the game started; a flash is over before anybody asks what is running. */
    static int started() {
        return started;
    }

    static int running() {
        return RUNNING.size();
    }

    static Identifier any() {
        return RUNNING.isEmpty() ? null : RUNNING.getFirst().effect.id();
    }
}
