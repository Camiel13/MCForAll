package mcforall.runtime;

import mcforall.runtime.behavior.Attack;
import mcforall.runtime.behavior.Behavior;
import mcforall.runtime.behavior.Behaviors;
import mcforall.runtime.behavior.Fight;
import mcforall.runtime.behavior.Flight;
import mcforall.runtime.fx.EffectDefinition;
import mcforall.runtime.fx.Effects;
import mcforall.runtime.fx.LightSpots;
import mcforall.runtime.fx.Rubble;
import mcforall.runtime.rig.Animator;
import mcforall.runtime.rig.Pose;
import mcforall.runtime.rig.Rig;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.HoverEvent;
import net.minecraft.network.protocol.Packet;
import net.minecraft.network.protocol.game.ClientGamePacketListener;
import net.minecraft.network.protocol.game.ClientboundAddEntityPacket;
import net.minecraft.server.level.ServerEntity;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.util.Mth;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.PathfinderMob;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.effect.MobEffectInstance;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.ai.goal.FloatGoal;
import net.minecraft.world.entity.ai.goal.Goal;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.level.storage.ValueInput;
import net.minecraft.world.level.storage.ValueOutput;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.entity.ai.goal.RandomLookAroundGoal;
import net.minecraft.world.entity.ai.goal.WaterAvoidingRandomStrollGoal;
import net.minecraft.world.level.Explosion;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.material.PushReaction;
import net.minecraft.world.phys.Vec3;
import org.joml.Quaternionf;
import org.joml.Quaternionfc;
import org.joml.Vector3f;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Set;
import java.util.function.Consumer;

/**
 * The entity behind every MCForAll creature, on the server and on Java clients. On the network it is a vanilla
 * {@link CarriedTypes#CARRIER}. It may not define synced data of its own: the carrier would not know it. Extra state
 * goes in attachments (Java) and entity properties (Bedrock).
 */
public class CarriedMob extends PathfinderMob {
    private static final double WALKING = 0.4;         // blocks per second
    private static final int STANDING_TICKS = 4;

    private Animator animator;
    private int base = -1;                             // a looping clip that someone chose, or -1 to follow its movement
    private int actionTicks;
    private int standing = STANDING_TICKS;
    private final List<Shining> shining = new ArrayList<>();

    // Made while the superclass is built (registerGoals), so these have no initial value of their own
    private List<Behavior> behaviors;
    private List<Attack> attacks;
    private Flight flight;
    private Behavior ride;
    private mcforall.runtime.behavior.Body body;
    private BodyPart[] parts;
    private boolean hitPart;
    private Scenery scenery;
    private Quaternionf turnOld, turnNow;                  // how it lies, on the client

    /** An effect of a clip that throws light until a tick. */
    private record Shining(EffectDefinition effect, String locator, int run, int until) {}

    private static Consumer<CarriedMob> beforeSent = m -> {};

    /** Called on the server thread before a player hears of an entity, so that others who read its packets know it in time. */
    public static void beforeSent(Consumer<CarriedMob> listener) {
        beforeSent = listener;
    }

    public CarriedMob(EntityType<? extends CarriedMob> type, Level level) {
        super(type, level);
    }

    public EntityDefinition definition() {
        return CarriedTypes.definition(getType());
    }

    @Override
    protected void registerGoals() {
        if (definition().scenery()) return;
        if (!definition().has("mcforall:body")) goalSelector.addGoal(0, new FloatGoal(this));
        behaviors = Behaviors.create(this, definition().behavior());
        if (behaviors.isEmpty()) {
            goalSelector.addGoal(5, new WaterAvoidingRandomStrollGoal(this, 1.0));
            goalSelector.addGoal(6, new RandomLookAroundGoal(this));
        }
        behaviors.forEach(b -> b.attach(this));
        attacks = behaviors.stream().filter(Attack.class::isInstance).map(Attack.class::cast).toList();
        if (!attacks.isEmpty()) goalSelector.addGoal(2, new Fight(this, attacks));
    }

    /** For behaviors: add a goal. Lower numbers go first. */
    public void goal(int priority, Goal goal) {
        goalSelector.addGoal(priority, goal);
    }

    /** For behaviors: add a goal that chooses a target. */
    public void targetGoal(int priority, Goal goal) {
        targetSelector.addGoal(priority, goal);
    }

    /** Its flight, when it has the behavior fly. Only on the server. */
    public Flight flight() {
        return flight;
    }

    public void flight(Flight f) {
        flight = f;
    }

    public void ride(Behavior r) {
        ride = r;
    }

    /** Its physics, when it has the behavior body. Only on the server. */
    public mcforall.runtime.behavior.Body body() {
        return body;
    }

    public void body(mcforall.runtime.behavior.Body b) {
        body = b;
    }

    // ---- scenery: there to be seen, and nothing else ----

    /** Whether it is a piece of scenery. Also works while the superclass is being built. */
    private boolean still() {
        return definition().scenery();
    }

    @Override
    public boolean isPickable() {
        return !still() && super.isPickable();
    }

    @Override
    public boolean isPushable() {
        return !still() && super.isPushable();
    }

    @Override
    public boolean canBeHitByProjectile() {
        return !still() && super.canBeHitByProjectile();
    }

    @Override
    public boolean isAttackable() {
        return !still() && super.isAttackable();
    }

    @Override
    public boolean attackable() {
        return !still() && super.attackable();
    }

    @Override
    public boolean canBeSeenAsEnemy() {
        return !still() && super.canBeSeenAsEnemy();
    }

    @Override
    public boolean addEffect(MobEffectInstance effect, Entity source) {
        return !still() && super.addEffect(effect, source);
    }

    @Override
    public boolean isPushedByFluid() {
        return !still() && super.isPushedByFluid();
    }

    @Override
    public boolean fireImmune() {
        return still() || super.fireImmune();
    }

    @Override
    public boolean ignoreExplosion(Explosion explosion) {
        return still() || super.ignoreExplosion(explosion);
    }

    @Override
    public PushReaction getPistonPushReaction() {
        return still() ? PushReaction.IGNORE : super.getPistonPushReaction();
    }

    @Override
    protected void pushEntities() {
        if (!still()) super.pushEntities();
    }

    @Override
    public void push(double x, double y, double z) {
        if (!still()) super.push(x, y, z);
    }

    @Override
    public void kill(ServerLevel level) {
        if (still()) discard();
        else super.kill(level);
    }

    // ---- free physics ----

    /** How it lies in the world, or null for upright. The body does this on the server. */
    public void turned(Quaternionf turn) {
        Quaternionfc old = getAttached(McForAll.TURN);
        if (old == null || Math.abs(old.x() * turn.x + old.y() * turn.y + old.z() * turn.z + old.w() * turn.w) < 0.999999f) setAttached(McForAll.TURN, turn);
    }

    /** How it lies at this moment, or null for upright. */
    public Quaternionf turn(float partialTick) {
        if (level().isClientSide() && turnNow != null) return new Quaternionf(turnOld).slerp(turnNow, partialTick);
        Quaternionfc t = getAttached(McForAll.TURN);
        return t == null ? null : new Quaternionf(t);
    }

    private void followTurn() {
        Quaternionfc aim = getAttached(McForAll.TURN);
        if (aim == null) return;
        if (turnNow == null) turnNow = new Quaternionf(aim);
        turnOld = new Quaternionf(turnNow);
        turnNow.slerp(aim, 0.6f);                      // its place comes a little late too
    }

    /** From its own space to the world, with the way that it lies. */
    private Vec3 toWorld(Vec3 local) {
        Vec3 p = Pose.toWorld(local, yBodyRot);
        Quaternionf t = definition().turnsFreely() ? turn(1f) : null;
        if (t == null) return p;
        float half = getBbHeight() / 2;
        Vector3f v = t.transform(new Vector3f((float) p.x, (float) p.y - half, (float) p.z));
        return new Vec3(v.x, v.y + half, v.z);
    }

    private Vec3 order;

    /** Ridden, fighting, sent somewhere or dying: wandering waits. */
    public boolean busy() {
        return isVehicle() || getTarget() != null || isDeadOrDying() || order != null;
    }

    /** Walk there, or fly there when it is in the air. Wandering waits until it arrives. */
    public boolean go(Vec3 place) {
        order = place;
        if (flight != null && flight.airborne()) flight.goTo(place, 1, 0);
        else getNavigation().moveTo(place.x, place.y, place.z, 1.0);
        return true;
    }

    private void followOrder() {
        if (order == null) return;
        if (flight != null && flight.state() == Flight.State.LANDING) {   // told to come down: passing that place must not stop it
            order = null;
            return;
        }
        boolean air = flight != null && flight.airborne();
        if (position().distanceToSqr(order) < (air ? 4 : 2.5) || !air && getNavigation().isDone() || isVehicle() || getTarget() != null) {
            order = null;
            if (air) flight.hover();
        }
    }

    /** Whether it would never attack this one: its owner. */
    public boolean trusts(LivingEntity e) {
        return ride instanceof mcforall.runtime.behavior.Ride r && r.trusts(e);
    }

    /** Start the attack that uses this clip, or else only the clip. */
    public void attack(String clip) {
        for (Attack a : attacks == null ? List.<Attack>of() : attacks) {
            if (a.clip().equals(clip)) {
                a.start(this);
                return;
            }
        }
        play(clip);
    }

    @Override
    public void travel(Vec3 input) {
        if (still()) {
            setDeltaMovement(Vec3.ZERO);
            return;
        }
        if (!level().isClientSide()) {
            if (body != null) {
                body.travel(this);
                return;
            }
            if (ride instanceof mcforall.runtime.behavior.Ride r && r.travel(this)) return;
            if (flight != null && flight.airborne()) {
                flight.travel();
                return;
            }
        }
        super.travel(input);
    }

    /** Walk as vanilla does, with gravity and steps. For behaviors that steer it themselves. */
    public void travelOnFoot(Vec3 input) {
        super.travel(input);
    }

    @Override
    protected InteractionResult mobInteract(Player player, InteractionHand hand) {
        if (ride instanceof mcforall.runtime.behavior.Ride r) {
            InteractionResult result = r.interact(this, player, hand);
            if (result != InteractionResult.PASS) return result;
        }
        return super.mobInteract(player, hand);
    }

    /** Riders sit on the seat locators, and move with the body. */
    @Override
    public Vec3 getPassengerRidingPosition(Entity passenger) {
        List<String> seats = definition().seats();
        int i = Math.max(0, getPassengers().indexOf(passenger));
        Vec3 seat = seats.isEmpty() ? null : locator(seats.get(Math.min(i, seats.size() - 1)));
        return seat != null ? seat : super.getPassengerRidingPosition(passenger);
    }

    @Override
    protected void removePassenger(Entity passenger) {
        super.removePassenger(passenger);
        if (!level().isClientSide() && ride instanceof mcforall.runtime.behavior.Ride r && passenger instanceof LivingEntity l) r.gotOff(this, l);
    }

    @Override
    public boolean causeFallDamage(double distance, float multiplier, DamageSource source) {
        return flight == null && body == null && super.causeFallDamage(distance, multiplier, source);
    }

    @Override
    public boolean hurtServer(ServerLevel level, DamageSource source, float amount) {
        if (still()) return false;
        if (source.getEntity() != null && (hasPassenger(source.getEntity()) || source.getEntity() == this)) return false;
        if (!hitPart && parts != null) {
            BodyPart p = partHitBy(source);
            if (p != null) amount *= p.damage;
        }
        boolean hurt = super.hurtServer(level, source, amount);
        EntityDefinition d = definition();
        if (hurt && isAlive() && d.hurtClip() >= 0 && action() == null) play(d.clips().get(d.hurtClip()).name());
        return hurt;
    }

    /** A hit on a body part: the same hit, times the damage of that part. */
    boolean hurtPart(ServerLevel level, BodyPart part, DamageSource source, float amount) {
        hitPart = true;
        try {
            return hurtServer(level, source, amount * part.damage);
        } finally {
            hitPart = false;
        }
    }

    /** Which part a blow on the whole body hit: along the attacker's view, or where the arrow is. Bedrock players hit this way. */
    private BodyPart partHitBy(DamageSource source) {
        Entity direct = source.getDirectEntity();
        if (direct == null) return null;
        Vec3 from, to;
        if (direct instanceof LivingEntity l) {
            from = l.getEyePosition();
            to = from.add(l.getViewVector(1f).scale(8));
        } else {
            from = direct.position().subtract(direct.getDeltaMovement());
            to = direct.position().add(direct.getDeltaMovement());
        }
        double best = getBoundingBox().clip(from, to).map(from::distanceToSqr).orElse(Double.MAX_VALUE);
        BodyPart hit = null;
        for (BodyPart p : parts) {
            double d = p.getBoundingBox().inflate(0.1).clip(from, to).map(from::distanceToSqr).orElse(Double.MAX_VALUE);
            if (d < best) {
                best = d;
                hit = p;
            }
        }
        return hit;
    }

    @Override
    public void die(DamageSource source) {
        super.die(source);
        EntityDefinition d = definition();
        if (d.deathClip() >= 0) play(d.clips().get(d.deathClip()).name());
    }

    /** With a death clip it lies there until the clip ends, then plays its on_death effect. */
    @Override
    protected void tickDeath() {
        EntityDefinition d = definition();
        if (d.deathClip() < 0) {
            super.tickDeath();
            if (isRemoved() && level() instanceof ServerLevel level && d.onDeath() != null) Effects.play(level, d.onDeath(), position(), new Vec3(0, 1, 0), 1f, this);
            return;
        }
        if (++deathTime == 1) ejectPassengers();
        if (deathTime >= d.clips().get(d.deathClip()).length() * 20 + 6 && level() instanceof ServerLevel level && !isRemoved()) {
            if (d.onDeath() != null) Effects.play(level, d.onDeath(), getBoundingBox().getCenter().subtract(0, getBbHeight() * 0.3, 0), new Vec3(0, 1, 0), 1f, this);
            else level.broadcastEntityEvent(this, (byte) 60);
            remove(RemovalReason.KILLED);
        }
    }

    @Override
    public void addAdditionalSaveData(ValueOutput out) {
        super.addAdditionalSaveData(out);
        if (behaviors != null) behaviors.forEach(b -> b.save(out));
        if (scenery != null) scenery.save(out);
    }

    @Override
    public void readAdditionalSaveData(ValueInput in) {
        super.readAdditionalSaveData(in);
        if (behaviors != null) behaviors.forEach(b -> b.load(in));
        if (still()) (scenery = new Scenery()).load(in);
    }

    /** Body parts follow the bones that they belong to, on server and client. */
    private void moveParts() {
        List<EntityDefinition.Part> shapes = definition().parts();
        if (shapes.isEmpty() || isRemoved()) return;
        if (parts == null) {
            parts = new BodyPart[shapes.size()];
            for (int i = 0; i < parts.length; i++) {
                parts[i] = new BodyPart(this, shapes.get(i), i);
                Parts.add(parts[i]);
            }
        }
        Pose pose = pose();
        for (BodyPart p : parts) {
            Vec3 at = toWorld(pose.point(p.shape.bone(), p.shape.x(), p.shape.y(), p.shape.z())).add(position());
            p.setOldPosAndRot();
            p.setPos(at.x, at.y - p.shape.height() / 2, at.z);
        }
    }

    /** The parts, for tests and the lab. */
    public List<BodyPart> parts() {
        return parts == null ? List.of() : List.of(parts);
    }

    //? if >=1.21.3
    @Override
    //? end
    public void onRemoval(RemovalReason reason) {
        super.onRemoval(reason);
        if (scenery != null && reason.shouldDestroy() && level() instanceof ServerLevel level) scenery.gone(level);
        if (parts != null) for (BodyPart p : parts) Parts.remove(p);
        parts = null;
    }

    @Override
    public Packet<ClientGamePacketListener> getAddEntityPacket(ServerEntity tracker) {
        beforeSent.accept(this);
        Vec3 at = tracker.getPositionBase();
        return new ClientboundAddEntityPacket(getId(), getUUID(), at.x, at.y, at.z, tracker.getLastSentXRot(),
                tracker.getLastSentYRot(), CarriedTypes.CARRIER, BuiltInRegistries.ENTITY_TYPE.getId(getType()),
                tracker.getLastSentMovement(), tracker.getLastSentYHeadRot());
    }

    /** Text about this entity (such as death messages) also goes to clients that do not know its type. */
    @Override
    protected HoverEvent createHoverEvent() {
        return new HoverEvent.ShowEntity(new HoverEvent.EntityTooltipInfo(CarriedTypes.CARRIER, getUUID(), getName()));
    }

    /** What it plays now; its default clip when nothing was started. */
    public ClipState clipState() {
        ClipState s = getAttached(McForAll.CLIP);
        return s != null ? s : new ClipState(definition().defaultClip(), -1, 0, -1f);
    }

    /**
     * Start a clip by name. A looping clip becomes the base until its default clip is played; any other clip plays on
     * top of the base, and "once" clips end by themselves.
     */
    public boolean play(String clip) {
        int i = definition().clip(clip);
        if (i < 0) return false;
        ClipState s = clipState();
        if (definition().clips().get(i).loops()) {
            base = i == definition().defaultClip() ? -1 : i;
            set((s.posed() ? s.act(-1, -1f) : s).withBase(i));
        } else {
            actionTicks = 0;
            set(s.act(i, -1f));
        }
        return true;
    }

    /** End the action that is playing. */
    public void stopAction() {
        ClipState s = clipState();
        if (s.action() >= 0) set(s.act(-1, -1f));
    }

    /** Freeze a clip at a second. */
    public boolean pose(String clip, float seconds) {
        int i = definition().clip(clip);
        if (i < 0) return false;
        set(clipState().act(i, Math.max(0f, seconds)));
        return true;
    }

    private void set(ClipState s) {
        if (!s.equals(clipState())) setAttached(McForAll.CLIP, s);
    }

    /** Name of the action that plays now, or null. */
    public String action() {
        ClipState s = clipState();
        return s.action() < 0 || s.posed() ? null : definition().clips().get(s.action()).name();
    }

    /** Active entity visibility flags, immutable. Empty by default. */
    public Set<String> flags() {
        List<String> list = getAttached(McForAll.FLAGS);
        return list == null || list.isEmpty() ? Set.of() : Set.copyOf(list);
    }

    /** Whether a named entity visibility flag is currently true. */
    public boolean flag(String name) {
        List<String> list = getAttached(McForAll.FLAGS);
        return list != null && list.contains(name);
    }

    /** Whether this creature does anything with a flag: a bone that it shows or hides, or its saddle. */
    public boolean knowsFlag(String name) {
        return definition().flags().contains(name) || ride != null && name.equals("saddled");
    }

    /** Set a named entity visibility flag, persisting and syncing it to Java clients and Bedrock players. */
    public void setFlag(String name, boolean value) {
        List<String> current = getAttached(McForAll.FLAGS);
        boolean has = current != null && current.contains(name);
        if (has == value) return;
        List<String> next = current == null ? new ArrayList<>() : new ArrayList<>(current);
        if (value) {
            next.add(name);
            Collections.sort(next);
        } else {
            next.remove(name);
        }
        setAttached(McForAll.FLAGS, List.copyOf(next));
    }

    @Override
    public void tick() {
        super.tick();
        if (level().isClientSide()) followTurn();
        else chooseClips();
        if (still() && level() instanceof ServerLevel level) {
            yBodyRot = yHeadRot = getYRot();
            if (scenery == null) scenery = new Scenery();
            scenery.tick(this, level);
        }
        animate(1f);
        moveParts();
        if (level() instanceof ServerLevel level) {
            playCues(level);
            if (tickCount <= 1 && body != null && getAttached(McForAll.TURN) instanceof Quaternionfc lay) body.lay(new Quaternionf(lay));
            if (behaviors != null) for (Behavior b : behaviors) b.tick(this);
            followOrder();
            carry(level);
        }
    }

    /** The lights and the fog that it always has. The picture of a light is an effect that clients play themselves. */
    private void carry(ServerLevel level) {
        EntityDefinition d = definition();
        if (d.attached().isEmpty() && d.fogs().isEmpty() || isRemoved()) return;
        Set<String> flags = flags();
        for (int i = 0; i < d.attached().size(); i++) {
            EntityDefinition.Attached a = d.attached().get(i);
            if (a.level() <= 0 || !EntityDefinition.holds(a.when(), flags)) continue;
            Vec3 at = locator(a.at());
            if (at == null) continue;
            int dim = 0;
            if (a.flicker() > 0) {                     // another strength every few ticks, the same for everyone
                long moment = (level.getGameTime() + getId() * 7L) / Math.max(4, d.lightEvery() * 2L);
                dim = Math.round(a.flicker() * 4 * Mth.frac((float) Math.sin(moment * 12.9898 + i * 78.233) * 43758.55f));
            }
            LightSpots.lamp(level, getId() * 64L + i, at, a.level() - dim, d.lightEvery());
        }
        if ((tickCount + getId()) % 5 != 0) return;
        for (int i = 0; i < d.fogs().size(); i++) {
            EntityDefinition.Fog f = d.fogs().get(i);
            if (EntityDefinition.holds(f.when(), flags)) {
                mcforall.runtime.fx.FogZones.around(level, getId() * 64L + i, f.fog(), getBoundingBox().getCenter(), f.radius());
            }
        }
    }

    /** Java clients with this mod play clips themselves. The server adds light for all, and sound for everyone else. */
    private void playCues(ServerLevel level) {
        cues(new Animator.Cues() {
            @Override
            public void sound(EffectDefinition.Cue cue) {
                Effects.sound(level, cue, position());
            }

            @Override
            public void effect(Rig.EffectCue cue, int run) {
                EffectDefinition d = Effects.get(cue.effect());
                if (d == null) return;
                for (EffectDefinition.Cue s : d.sounds()) Effects.later(level, s.at(), () -> Effects.sound(level, s, position()));
                Vec3 out = d.rubble() == null ? null : locator(cue.locator());
                if (out != null) Rubble.scatter(level, d.rubble(), out, locatorDirection(cue.locator()), 1f);
                if (d.glow() != null) shining.add(new Shining(d, cue.locator(), run, tickCount + Math.round((cue.end() - cue.start()) * 20)));
            }

            @Override
            public void mark(Rig.Clip clip, String name, int run) {
                if (behaviors != null) for (Behavior b : behaviors) b.mark(CarriedMob.this, clip, name);
            }
        });
        shining.removeIf(s -> tickCount >= s.until() || !plays(s.run()));
        if (tickCount % 3 != 0) return;
        for (Shining s : shining) {
            Vec3 at = locator(s.locator());
            if (at != null) LightSpots.shine(level, at.add(locatorDirection(s.locator()).scale(s.effect().glow().ahead())), s.effect().glow().level(), 5, false);
        }
    }

    /** Hand out the sounds and effects that its clips started since the last call. */
    public void cues(Animator.Cues out) {
        if (animator != null) animator.cues(out);
    }

    /** Whether the clip that a cue came from still plays. */
    public boolean plays(int run) {
        return animator != null && animator.plays(run);
    }

    private void chooseClips() {
        ClipState s = clipState();
        if (s.posed()) return;
        if (s.action() >= 0) {
            Rig.Clip clip = definition().clips().get(s.action());
            if (clip.loop().equals("once") && ++actionTicks >= clip.length() * 20) set(s = s.act(-1, -1f));
        }
        standing = walkingSpeed() > WALKING ? 0 : Math.min(standing + 1, STANDING_TICKS);
        set(s.withBase(base >= 0 ? base : definition().move(movement())));
    }

    /** How it moves now: idle, walk, fly or hover. */
    protected String movement() {
        if (body != null) return onGround() ? "walk" : "fly"; // the roll stands still when it does
        if (flight != null && flight.airborne()) return getDeltaMovement().horizontalDistance() > 0.16 ? "fly" : "hover";
        return standing < STANDING_TICKS ? "walk" : "idle";
    }

    /** Horizontal speed in blocks per second. */
    public double walkingSpeed() {
        return Math.hypot(getX() - xo, getZ() - zo) * 20;
    }

    /** Bring the skeleton to this moment and return it. The server does this once per tick, a client for every frame. */
    public Pose animate(float partialTick) {
        EntityDefinition d = definition();
        if (animator == null) animator = new Animator(d.rig(), d.look());
        float body = Mth.rotLerp(partialTick, yBodyRotO, yBodyRot);
        float head = Mth.wrapDegrees(Mth.rotLerp(partialTick, yHeadRotO, yHeadRot) - body);
        return animator.update(clipState(), (tickCount - 1 + partialTick) / 20.0, walkingSpeed(), head, getXRot(partialTick));
    }

    /** Where a locator of the model is in the world right now, or null when the model does not have it. */
    public Vec3 locator(String name) {
        Vec3 p = pose().locator(name);
        return p == null ? null : toWorld(p).add(position());
    }

    /** The way that a locator looks in the world, or null when the model does not have it. */
    public Vec3 locatorDirection(String name) {
        Vec3 d = pose().direction(name);
        if (d == null) return null;
        return toWorld(d).subtract(toWorld(Vec3.ZERO));
    }

    /** The skeleton as it was last brought up to date. */
    public Pose pose() {
        return animator != null ? animator.pose() : animate(1f);
    }

    @Override
    public boolean removeWhenFarAway(double distance) {
        return false;
    }
}
