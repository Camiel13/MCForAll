package mcforall.runtime;

import mcforall.runtime.behavior.Attack;
import mcforall.api.Mcfa;
import mcforall.runtime.behavior.Behavior;
import mcforall.runtime.behavior.Behaviors;
import mcforall.runtime.behavior.Fight;
import mcforall.runtime.behavior.Flight;
import mcforall.runtime.behavior.Swim;
import mcforall.runtime.behavior.Names;
import mcforall.runtime.fx.EffectDefinition;
import mcforall.runtime.fx.Effects;
import mcforall.runtime.fx.LightSpots;
import mcforall.runtime.fx.PlacesPayload;
import mcforall.runtime.fx.Stage;
import mcforall.runtime.rig.Animator;
import mcforall.runtime.fx.Surface;
import mcforall.runtime.rig.Pose;
import mcforall.runtime.rig.Rig;
import mcforall.runtime.rig.Lively;
import mcforall.runtime.rig.Sway;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.network.chat.Component;
import net.minecraft.network.chat.HoverEvent;
import net.minecraft.network.protocol.Packet;
import net.minecraft.network.protocol.game.ClientGamePacketListener;
import net.minecraft.network.protocol.game.ClientboundAddEntityPacket;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerEntity;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.sounds.SoundEvent;
import net.minecraft.util.Mth;
import net.minecraft.world.Difficulty;
import net.minecraft.world.DifficultyInstance;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.PathfinderMob;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.effect.MobEffectInstance;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntitySpawnReason;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.SpawnGroupData;
import net.minecraft.world.entity.ai.goal.FloatGoal;
import net.minecraft.world.entity.ai.goal.Goal;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.enchantment.EnchantmentHelper;
import net.minecraft.world.item.enchantment.Enchantments;
import net.minecraft.world.level.LevelReader;
import net.minecraft.world.level.ServerLevelAccessor;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.storage.ValueInput;
import net.minecraft.world.level.storage.ValueOutput;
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
import java.util.UUID;
import java.util.function.Consumer;
import java.util.function.Supplier;

/**
 * The entity behind every MCForAll creature, on the server and on Java clients. On the network it is a vanilla
 * {@link CarriedTypes#CARRIER}. It may not define synced data of its own: the carrier would not know it. Extra state
 * goes in attachments (Java) and entity properties (Bedrock).
 */
public class CarriedMob extends PathfinderMob {
    private static final double WALKING = 0.4;         // blocks per second
    private static final int ALOFT_TICKS = 12;          // that it keeps to one way of flying: a beat that stops halfway looks like a jerk
    private static final int STANDING_TICKS = 4;
    private static final int AHEAD = 3;                // places of its body that may wait on a client

    private Animator animator;
    private int base = -1;                             // a looping clip that someone chose, or -1 to follow its movement
    private int actionTicks;
    private int standing = STANDING_TICKS;
    private double pace;                               // blocks per second on foot, for its size, over the last ticks
    private boolean running;
    private boolean slow;                              // in the air, and hardly on its way
    private String aloft;                              // fly, glide or hover, and for how many ticks
    private int aloftTicks;

    // Made while the superclass is built (registerGoals), so these have no initial value of their own
    private List<Behavior> behaviors;
    private Attack striking;                              // the attack whose clip plays now
    private String stays;                                 // the clip that it stands still for
    private List<Attack> attacks;
    private Flight flight;
    private Swim swim;
    private mcforall.runtime.behavior.Ride ride;
    private mcforall.runtime.behavior.Body body;
    private mcforall.runtime.behavior.Home home;
    private mcforall.runtime.behavior.Herd herd;
    private mcforall.runtime.behavior.Crowd crowd;
    private mcforall.runtime.behavior.Peace peace;
    private mcforall.runtime.behavior.Toughen tough;
    private mcforall.runtime.behavior.Might might;
    private mcforall.runtime.behavior.Memory memory;       // made when it is asked for
    private BodyPart[] parts;
    private boolean hitPart;
    private Scenery scenery;
    private EndFight fight;                                // when it comes instead of the ender dragon
    private UUID owner;
    private boolean wild;                                  // it appeared by itself
    private UUID served;                                   // the player whose main hand just did something here
    private boolean grips;                                 // that clip is for as long as it holds somebody
    private String resting;                                // a looping clip while it stands still
    private int rests;                                     // a thing: the tick from which it feels a blow again, how hard the last one was, and what it still has to lose
    private float hardest, worn;
    private final java.util.ArrayDeque<PlacesPayload.Place> coming = new java.util.ArrayDeque<>();     // on the client, from here to hangs
    private PlacesPayload.Place before, now;
    private int silent;                                    // ticks since a place came
    private boolean hangs = true;                          // it waits for a place to spare, so that one that comes late does not stop it
    private float steering;                                // degrees that it turned in the last tick, to the right
    private int steered;                                   // the tick in which that was
    private Sway sway;
    private Cut cut;                                       // where it goes through a gate now, or null
    private int cutRun;
    private Lively[] lively;
    private Vec3 push = Vec3.ZERO;                         // what its feet add to its speed in this tick
    private float lean, leanO;                             // degrees that it leans up now, and a tick ago
    private Quaternionfc sent;                             // how it lay when the game last told where it was

    private static Consumer<CarriedMob> beforeSent = m -> {};

    /** Called on the server thread before a player hears of an entity, so that others who read its packets know it in time. */
    public static void beforeSent(Consumer<CarriedMob> listener) {
        beforeSent = listener;
    }

    public CarriedMob(EntityType<? extends CarriedMob> type, Level level) {
        super(type, level);
        carries = definition().carries();
        moveControl = new mcforall.runtime.behavior.Steps(this);
        if (Live.on()) refreshDimensions();
        if (level.isClientSide()) return;
        EntityDefinition d = definition();                 // what it was before comes over this when it is loaded
        look();
        if (d.replaces() != null) fight = new EndFight();
        if (d.smallest() != 1 || d.largest() != 1) size(d.smallest() + getRandom().nextFloat() * (d.largest() - d.smallest()));
    }

    @Override
    protected net.minecraft.world.entity.EntityDimensions getDefaultDimensions(net.minecraft.world.entity.Pose pose) {
        return Live.on() ? CarriedTypes.size(definition()) : super.getDefaultDimensions(pose);
    }

    /** Its part in the fight of the End, or null when it does not come instead of the dragon. */
    EndFight fight() {
        return fight;
    }

    /** The dragon of the End does not leave through a gateway either. */
    @Override
    public boolean canUsePortal(boolean passenger) {
        return fight == null && super.canUsePortal(passenger);
    }

    /** Choose a variant when it has none. */
    private void look() {
        List<EntityDefinition.Variant> all = definition().variants();
        if (all.size() > 1 && !hasAttached(McForAll.VARIANT)) setAttached(McForAll.VARIANT, pick(all));
    }

    private int pick(List<EntityDefinition.Variant> all) {
        double at = getRandom().nextDouble() * all.stream().mapToDouble(EntityDefinition.Variant::weight).sum();
        for (int i = 0; i < all.size(); i++) if ((at -= all.get(i).weight()) < 0) return i;
        return 0;
    }

    /** Which of its variants it is. */
    public int variant() {
        Integer v = getAttached(McForAll.VARIANT);
        return v == null || v < 0 || v >= definition().variants().size() ? 0 : v;
    }

    public void variant(int v) {
        if (v != variant() && v >= 0 && v < definition().variants().size()) setAttached(McForAll.VARIANT, v);
    }

    private float size = 1, grown = 1;

    /** How large this one is when it is grown up, against its model. */
    public float size() {
        return size;
    }

    public void size(float s) {
        size = Math.clamp(s, 0.1f, 10f);
        resize();
    }

    /** How large it is now against that: below 1 while it is young. */
    public void grown(float share) {
        if (Math.abs(share - grown) < 0.01f && share != 1 || share == grown) return;
        grown = share;
        resize();
    }

    private void resize() {
        var scale = getAttribute(net.minecraft.world.entity.ai.attributes.Attributes.SCALE);
        if (scale != null) scale.setBaseValue(size * grown);
    }

    public EntityDefinition definition() {
        return CarriedTypes.definition(getType());
    }

    @Override
    protected void registerGoals() {
        behaviors = Behaviors.create(this, definition().behavior());
        if (definition().scenery()) return;
        if (!thing() && swim == null) goalSelector.addGoal(0, new FloatGoal(this));
        if (behaviors.isEmpty() && !thing()) {
            goalSelector.addGoal(5, new WaterAvoidingRandomStrollGoal(this, 1.0));
            goalSelector.addGoal(6, new RandomLookAroundGoal(this));
        }
        behaviors.forEach(b -> b.attach(this));
        attacks = behaviors.stream().filter(Attack.class::isInstance).map(Attack.class::cast).toList();
        if (!attacks.isEmpty()) goalSelector.addGoal(2, new Fight(this, attacks));
    }

    /** The first of its behaviors of this kind, or null. Only on the server. */
    public <T extends Behavior> T behavior(Class<T> kind) {
        return behaviors == null ? null : behaviors.stream().filter(kind::isInstance).map(kind::cast).findFirst().orElse(null);
    }

    /** All of its behaviors of this kind. */
    public <T extends Behavior> List<T> behaviors(Class<T> kind) {
        return behaviors == null ? List.of() : behaviors.stream().filter(kind::isInstance).map(kind::cast).toList();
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

    /** Where it belongs, when it has the behavior home. Only on the server. */
    public mcforall.runtime.behavior.Home home() {
        return home;
    }

    public void home(mcforall.runtime.behavior.Home h) {
        home = h;
    }

    /** Who it lives with, when it has the behavior herd. Only on the server. */
    public mcforall.runtime.behavior.Herd herd() {
        return herd;
    }

    public void herd(mcforall.runtime.behavior.Herd h) {
        herd = h;
    }

    /** Grows stronger with the players around it, when it has the behavior crowd. Only on the server. */
    public void crowd(mcforall.runtime.behavior.Crowd c) {
        crowd = c;
    }

    /** The numbers that it remembers. Only on the server. */
    public mcforall.runtime.behavior.Memory memory() {
        if (memory == null) memory = new mcforall.runtime.behavior.Memory();
        return memory;
    }

    /** Not too far from its home, and not one of its own herd. */
    @Override
    public boolean canAttack(LivingEntity e) {
        return (home == null || home.minds(e)) && (herd == null || !herd.mate(e)) && super.canAttack(e);
    }

    /** Its swimming, when it has the behavior swim. Only on the server. */
    public Swim swim() {
        return swim;
    }

    public void swim(Swim s) {
        swim = s;
    }

    /** In water, where the server moves it in every direction. */
    public boolean swimming() {
        return swim != null && swim.swimming();
    }

    /** Go to a place the way that fits where it is: through the air, through water or on foot. {@code speed}: times its walking speed. */
    public void head(Vec3 place, double speed) {
        if (flight != null && flight.airborne()) flight.goTo(place, 1, flight.low());
        else if (swimming()) swim.goTo(place, speed);
        else getNavigation().moveTo(place.x, place.y, place.z, speed);
    }

    /** Stay here. */
    public void halt() {
        getNavigation().stop();
        if (flight != null && flight.state() == Flight.State.AIR) flight.hover();
        if (swim != null) swim.rest();
    }

    public void ride(mcforall.runtime.behavior.Ride r) {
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

    /** Whether it is a thing, such as a chair or a rock, or scenery: nothing happens to it that only happens to what lives. */
    private boolean thing() {
        return !definition().alive();
    }

    @Override
    public boolean isPickable() {
        return (!still() || definition().clickable()) && super.isPickable();
    }

    /** Solid scenery stands in its own barriers: a little larger, and players still aim at it. What flies and can be sent back is easy to hit, as the fire ball of a ghast. */
    @Override
    public float getPickRadius() {
        return definition().returns() ? 1 : still() && definition().solid() != null ? 0.05f : super.getPickRadius();
    }

    /** Something to stand on, as a boat is. */
    //? if >=1.21.6
    @Override
    public boolean canBeCollidedWith(Entity other) {
        return carries && isAlive();
    }
    //? else
    //~ @Override
    //~ public boolean canBeCollidedWith() {
    //~     return carries && isAlive();
    //~ }
    //? end

    public boolean carries() {
        return carries;
    }

    /** On the server, after it moved: whoever stands on it goes along. */
    public void takeAlong(ServerLevel level) {
        Vec3 way = went();
        if (carries) Carried.take(level, this, way);
    }

    /** How far it went since the last time that somebody asked. Nothing when it was put somewhere else. */
    public Vec3 went() {
        Vec3 before = asked;
        asked = position();
        return before == null || now == null && before.distanceToSqr(asked) > LEAP ? Vec3.ZERO : asked.subtract(before);
    }

    @Override
    public boolean isPushable() {
        return !thing() && super.isPushable();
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
        return !thing() && super.attackable();
    }

    @Override
    public boolean canBeSeenAsEnemy() {
        return !thing() && super.canBeSeenAsEnemy();
    }

    @Override
    public boolean addEffect(MobEffectInstance effect, Entity source) {
        return !thing() && super.addEffect(effect, source);
    }

    @Override
    public boolean isAffectedByPotions() {
        return !thing() && super.isAffectedByPotions();
    }

    @Override
    public boolean canFreeze() {
        return !thing() && super.canFreeze();
    }

    @Override
    public boolean canBeLeashed() {
        return !thing() && super.canBeLeashed();
    }

    @Override
    public boolean isPushedByFluid() {
        return !still() && !swimming() && super.isPushedByFluid();
    }

    @Override
    public boolean fireImmune() {
        return thing() && !definition().breaks() || definition().life().takes().getOrDefault("#minecraft:is_fire", 1.0) <= 0 || super.fireImmune();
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
        if (!thing()) super.pushEntities();
    }

    @Override
    public void push(double x, double y, double z) {
        if (!thing() || body != null) super.push(x, y, z);
    }

    /** A thing only moves when it has a body, which works that out by itself. */
    @Override
    //? if >=26.2
    public void knockback(double power, double x, double z, DamageSource source, float damage, boolean flat) {
        if (!thing()) super.knockback(power, x, z, source, damage, flat);
    //? else
    //~ public void knockback(double power, double x, double z) {
        //~ if (!thing()) super.knockback(power, x, z);
    //? end
    }

    /** Things that obey physics touch each other as the shapes that they are. Their hitboxes only lie around those. */
    @Override
    public void push(Entity other) {
        if (!thing() && !(rigid(this) && rigid(other)) && !thrown(other)) super.push(other);
    }

    @Override
    protected void doPush(Entity other) {
        if (!thrown(other)) super.doPush(other);
    }

    /** Whom it held a moment ago flies right through its body, and would be pushed off its way by that. On the client too: there a player moves. */
    private boolean thrown(Entity other) {
        return other == heldLast && tickCount - heldAt < THROWN;
    }

    private static boolean rigid(Entity e) {
        return e instanceof CarriedMob m && m.body() != null && m.body().rigid() != null;
    }

    @Override
    public void kill(ServerLevel level) {
        if (still()) discard();
        else super.kill(level);
    }

    // ---- free physics ----

    /** How it lies in the world. The body does this on the server. {@code last}: it lies still now, and clients hear it from the game as well. */
    public void turned(Quaternionf turn, boolean last) {
        Quaternionfc old = getAttached(McForAll.TURN);
        if (old == null || last || Math.abs(old.x() * turn.x + old.y() * turn.y + old.z() * turn.z + old.w() * turn.w) < 0.999999f) setAttached(McForAll.TURN, turn);
    }

    /** Lean this many degrees up, or down below 0, whichever way it looks. It travels as the turn of one that looks at yaw 0, which is what Bedrock needs. */
    public void lean(float degrees) {
        Quaternionfc old = getAttached(McForAll.TURN);
        if (Math.abs(leanOf(old) - degrees) > 0.4f || degrees == 0 && old != null && leanOf(old) != 0) setAttached(McForAll.TURN, new Quaternionf().rotateX(-degrees * Mth.DEG_TO_RAD));
    }

    private static float leanOf(Quaternionfc turn) {
        return turn == null ? 0 : (float) Math.toDegrees(2 * Math.atan2(-turn.x(), turn.w()));
    }

    /** How it lies at this moment, or null for upright. */
    public Quaternionf turn(float partialTick) {
        if (definition().leans()) {
            float up = Mth.lerp(partialTick, leanO, lean), yaw = Mth.rotLerp(partialTick, yBodyRotO, yBodyRot) * Mth.DEG_TO_RAD;
            return Math.abs(up) < 0.05f ? null : new Quaternionf().rotateAxis(up * Mth.DEG_TO_RAD, -Mth.cos(yaw), 0, -Mth.sin(yaw));
        }
        if (now != null) return new Quaternionf(before.turn()).slerp(now.turn(), partialTick);
        Quaternionfc t = getAttached(McForAll.TURN);
        return t == null ? null : new Quaternionf(t);
    }

    /** Whether its body is on the move, on the server. */
    public boolean moves() {
        return body != null && body.moves();
    }

    /** How it lay at the place that the game told last: for Bedrock, where the two go apart. */
    public Quaternionfc sentTurn() {
        return sent;
    }

    @Override
    public void startSeenByPlayer(ServerPlayer player) {
        super.startSeenByPlayer(player);
        if (body != null && body.anchor() != null) body.tellAgain();         // the game tells only where it hangs
    }

    /** What the game tells clients. */
    @Override
    public Vec3 trackingPosition() {
        Vec3 anchor = body == null || level().isClientSide() ? null : body.anchor();
        return anchor == null ? super.trackingPosition() : anchor;
    }

    /** On a client: where it is after the next tick of the server. */
    public void place(PlacesPayload.Place p) {
        coming.add(p);
        silent = 0;
    }

    /** Goes from place to place exactly as the server did, one per tick, a tick or two later. */
    private void followPlaces() {
        silent++;
        if (coming.isEmpty() || coming.size() == 1 && hangs && !coming.getFirst().last() && silent < 3) {
            hangs = true;
            if (now == null) return;
            if (silent > 10 && !definition().hangs() && position().distanceToSqr(now.at()) > 0.0025) {     // something else moves it now
                before = now = null;
                return;
            }
            before = now;
        } else {
            hangs = false;
            Vec3 from = now == null ? null : now.at();
            PlacesPayload.Place next;
            do {                                         // after a hitch many at once: only the last ones are shown, but it did go all that way
                next = coming.removeFirst();
                if (from != null && from.distanceToSqr(next.at()) > LEAP) asked = null;
                from = next.at();
            } while (coming.size() >= AHEAD);
            before = now == null || now.at().distanceToSqr(next.at()) > 64 ? next : now;
            now = next;
        }
        setPos(now.at());
        xo = xOld = before.at().x;
        yo = yOld = before.at().y;
        zo = zOld = before.at().z;
    }

    /** From its own space to the world, with the way that it lies. */
    private Vec3 toWorld(Vec3 local) {
        return toWorld(local, yBodyRot);
    }

    private Vec3 toWorld(Vec3 local, float yaw) {
        Vec3 p = Pose.toWorld(sway() == null ? local : sway.place(local), yaw);
        Quaternionf t = definition().turnsFreely() ? turn(1f) : null;
        float half = definition().height() / 2, scale = getScale();
        if (t == null) return scale == 1 ? p : p.scale(scale);
        Vector3f v = t.transform(new Vector3f((float) p.x, (float) p.y - half, (float) p.z));
        return new Vec3(v.x, v.y + half, v.z).scale(scale);
    }

    private static final double DEEP = 2;                // blocks: further up or down makes no difference to who falls there
    private Rig.Clip dies;                               // how it dies, once that is so
    private Vec3 order;
    private int ordered;                                 // the tick in which it was sent there
    private boolean carries;                             // others can stand on it; no initial value, for the game asks before the constructor is done
    private Vec3 asked;                                  // where it was when went() was called
    private static final double LEAP = 16;               // blocks in one tick, squared: nothing goes that fast, so it was put there

    /** Ridden, fighting, sent somewhere or dying: wandering waits. */
    public boolean busy() {
        return ridden() || getTarget() != null || isDeadOrDying() || order != null || resting != null;
    }

    /** Walk there, or fly there when it is in the air. Wandering waits until it arrives. */
    public boolean go(Vec3 place) {
        if (!place.equals(order)) ordered = tickCount;
        order = place;
        goOn();
        return true;
    }

    /** Go on to where it was sent, if it was: after it went into the water or came out. */
    public void goOn() {
        if (order == null) return;
        if (flight != null && flight.airborne()) flight.goTo(order, 1, 0);
        else head(order, 1);
    }

    private void followOrder() {
        if (order == null) return;
        if (flight != null && flight.state() == Flight.State.LANDING) {   // told to come down: passing that place must not stop it
            order = null;
            return;
        }
        boolean fresh = tickCount - ordered <= 2;          // what it was doing ends only now, and stands still at its end: say it again
        if (fresh) goOn();
        boolean air = flight != null && flight.airborne(), there = !fresh && (swimming() ? swim.arrived() : !air && getNavigation().isDone());
        if (position().distanceToSqr(order) < (air ? 4 : 2.5) || there || ridden() || getTarget() != null) {
            order = null;
            if (air || swimming()) halt();
        }
    }

    /** Whose it is, or null. */
    public UUID owner() {
        return owner;
    }

    public void owner(UUID player) {
        owner = player;
    }

    /** Whether it would never attack this one: its owner, who has the same owner, and whom it has peace with. */
    public boolean trusts(LivingEntity e) {
        return e != null && (owner != null && (owner.equals(e.getUUID()) || e instanceof CarriedMob m && owner.equals(m.owner)) || peace(e));
    }

    /** Has the behavior peace. Only on the server. */
    public void peace(mcforall.runtime.behavior.Peace p) {
        peace = p;
    }

    /** Whether this one leaves it alone, and it that one, whatever happens. */
    public boolean peace(Entity e) {
        return peace != null && peace.with(this, e);
    }

    /** Has the behavior toughen. Only on the server. */
    public void tough(mcforall.runtime.behavior.Toughen t) {
        tough = t;
    }

    /** Has the behavior might. Only on the server. */
    public void might(mcforall.runtime.behavior.Might m) {
        might = m;
    }

    /** How hard all that comes from it lands, or null for as hard as anything. */
    public mcforall.runtime.behavior.Might might() {
        return might;
    }

    // ---- holding somebody ----

    private static final int HOLDS = 20 * 15;            // ticks after which it lets go by itself
    private int holds;                                   // the tick in which it took hold

    /** Whom it has in its claws or its mouth, or null. Not a rider: who is held cannot get off and steers nothing. */
    public LivingEntity held() {
        Held h = getAttached(McForAll.HELD);
        if (h == null) return null;
        for (Entity e : getPassengers()) if (e.getId() == h.who()) return (LivingEntity) e;
        return null;
    }

    /** Somebody sits on it, and is not only held. */
    public boolean ridden() {
        LivingEntity h = isVehicle() ? held() : null;
        return isVehicle() && (h == null || getPassengers().size() > 1);
    }

    /** Whether this one rides it. */
    public boolean rides(Entity e) {
        return hasPassenger(e) && e != held();
    }

    private static final double SIGHT = 0.75;            // of how far it reaches: so far away all of it is in view

    /** From how far a player whom it holds sees it, or 0 through their own eyes. */
    public float sight() {
        Held h = getAttached(McForAll.HELD);
        return h == null ? 0 : h.sight();
    }

    /** Take somebody along at this locator. One at a time, and nobody who rides something of their own accord comes off that way. {@code sight}: see {@link Held}; below 0 is what fits its size. */
    public boolean hold(LivingEntity who, String locator, double sight) {
        if (level().isClientSide() || isVehicle() || who == this || !who.isAlive() || who.isSpectator() || who.isVehicle() || hasIndirectPassenger(who)) return false;
        who.stopRiding();
        setAttached(McForAll.HELD, new Held(who.getId(), locator, (float) (sight < 0 ? Math.clamp(definition().reach() * getScale() * SIGHT, 4, 32) : sight)));
        //? if >=1.21.9
        boolean on = who.startRiding(this, true, true);
        //? else
        //~ boolean on = who.startRiding(this, true);
        //? end
        if (!on) {
            removeAttached(McForAll.HELD);
            return false;
        }
        holds = tickCount;
        // The game tells them how to get off, and that does not go here
        if (who instanceof ServerPlayer p) p.connection.send(new net.minecraft.network.protocol.game.ClientboundSetActionBarTextPacket(net.minecraft.network.chat.Component.empty()));
        return true;
    }

    /** Let go of whom it holds. {@code to}: where they come down, or null for right here, as fast as it goes itself. {@code high}: blocks that they go up on their way, above the highest of both places. */
    public boolean letGo(Vec3 to, double high) {
        LivingEntity who = held();
        if (who == null) return false;
        Vec3 at = who.position();
        who.stopRiding();
        who.resetFallDistance();
        who.setDeltaMovement(to == null ? getDeltaMovement() : mcforall.runtime.behavior.Steps.toss(at, to, high, who.getGravity()));
        who.hurtMarked = true;
        return true;
    }

    private boolean spills;                              // it held somebody when it was saved, and does not know any more whom

    private void holdOn() {
        if (spills) ejectPassengers();
        spills = false;
        if (!hasAttached(McForAll.HELD)) return;
        LivingEntity who = held();
        if (who == null) removeAttached(McForAll.HELD);
        else if (tickCount - holds > HOLDS) letGo(null, 0);
        else {
            who.resetFallDistance();
            if (tickCount % 2 == 0) mcforall.runtime.fx.Effects.hangs(this, who, true);
        }
    }

    /** The game takes what a player rides out of the world together with them. Not what holds them. */
    @Override
    public boolean hasExactlyOnePlayerPassenger() {
        return ridden() && super.hasExactlyOnePlayerPassenger();
    }

    /** Who is held falls from where they hang, and does not step down beside it. */
    @Override
    public Vec3 getDismountLocationForPassenger(LivingEntity passenger) {
        return passenger == letsGo ? passenger.position() : super.getDismountLocationForPassenger(passenger);
    }

    /** Whether players can ride it. */
    public boolean rideable() {
        return ride != null;
    }

    /** How it puts its feet. */
    public mcforall.runtime.behavior.Steps steps() {
        return (mcforall.runtime.behavior.Steps) moveControl;
    }

    /** Degrees that its body turns in one tick at most: something small is quick, something large takes its time. */
    public float turning() {
        double w = definition().width() * getScale(), h = definition().height() * getScale();
        return (float) Math.clamp(22 / Math.sqrt(w * h + 0.3), 3.5, 24);
    }

    /**
     * The way that it looks after this tick when it turns from {@code from} to {@code to}, at most so many degrees. It gets up to that speed in a few ticks, and something behind it does
     * not make it doubt about left or right: it goes on the way that it was turning.
     */
    public float steer(float from, float to, float most) {
        steering = mcforall.runtime.behavior.Steps.turn(Mth.wrapDegrees(to - from), tickCount - steered > 5 ? 0 : steering, most, mcforall.runtime.behavior.Steps.quick(most, definition().heavy() * getScale()));
        steered = tickCount;
        return from + steering;
    }

    /** What it is doing, as a word for a condition: "is.busy" while an attack or another clip of its own plays, "is.flying", "is.swimming" and "is.fighting". */
    private boolean is(String what) {
        return switch (what) {
            case "is.busy" -> action() != null;
            case "is.flying" -> flight != null && flight.airborne();
            case "is.swimming" -> swimming();
            case "is.fighting" -> getTarget() != null;
            default -> flag(what);
        };
    }

    /** Its attacks. Only on the server. */
    public List<Attack> attacks() {
        return attacks == null ? List.of() : attacks;
    }

    /** Where every bone turns, in the world. */
    public List<Vec3> bones() {
        Pose pose = pose();
        org.joml.Matrix4f[] all = pose.matrices();
        List<Vec3> out = new ArrayList<>(all.length);
        for (int i = 0; i < all.length; i++) {
            Rig.Bone b = pose.rig.bones.get(i);
            Vector3f p = all[i].transformPosition(new Vector3f(b.px(), b.py(), b.pz()));
            out.add(toWorld(new Vec3(p.x / 16.0, p.y / 16.0, -p.z / 16.0)).add(position()));
        }
        return out;
    }

    /** Whether it has attacks. */
    public boolean fights() {
        return attacks != null && !attacks.isEmpty();
    }

    /** Whether a condition holds, on its flags and on what it remembers: "flag", "!flag", "fed>=3", some of those with "&", or null for always. */
    public boolean holds(String when) {
        return holds(when, null);
    }

    /** The same while a player does something, for what it remembers of them ("player.visits>=3"). */
    public boolean holds(String when, Player player) {
        return when == null || mcforall.runtime.behavior.Memory.holds(when, this::is, name -> number(name, player));
    }

    /** A number that it remembers, of itself or of a player, or one of a player, a team or the world, see {@link Scores}. */
    public int number(String name, Player player) {
        return Scores.is(name) ? Scores.get(level().getServer(), name, player) : memory().get(name, player == null ? null : player.getUUID());
    }

    /** Sets such a number. */
    public void number(String name, int value, Player player) {
        if (Scores.is(name)) Scores.set(level().getServer(), name, value, player);
        else memory().set(name, value, player == null ? null : player.getUUID());
    }

    /** Stay where it is with this looping clip, until this is called with null. */
    public void rest(String clip) {
        if (java.util.Objects.equals(clip, resting)) return;
        resting = clip;
        base = clip == null ? -1 : definition().clip(clip);
    }

    // ---- its place in the world ----

    @Override
    protected Component getTypeName() {
        return PlacingItem.name(definition());
    }

    private Life.Voice voice() {
        return definition().life().voice();
    }

    private boolean silent(String what) {
        return voice() != null && voice().silent().contains(what);
    }

    @Override
    protected SoundEvent getAmbientSound() {
        return voice() == null ? super.getAmbientSound() : voice().ambient();
    }

    @Override
    protected SoundEvent getHurtSound(DamageSource source) {
        return voice() == null || voice().hurt() == null ? thing() || silent("hurt") ? null : super.getHurtSound(source) : voice().hurt();
    }

    @Override
    protected SoundEvent getDeathSound() {
        return voice() == null || voice().death() == null ? thing() || silent("death") ? null : super.getDeathSound() : voice().death();
    }

    @Override
    protected void playStepSound(BlockPos pos, BlockState state) {
        if (silent("step")) return;
        if (voice() == null || voice().step() == null) super.playStepSound(pos, state);
        else playSound(voice().step(), voice().volume(), getVoicePitch());
    }

    @Override
    public int getAmbientSoundInterval() {
        return voice() == null ? super.getAmbientSoundInterval() : voice().every();
    }

    @Override
    protected float getSoundVolume() {
        return voice() == null ? super.getSoundVolume() : voice().volume();
    }

    @Override
    public float getVoicePitch() {
        return super.getVoicePitch() * (voice() == null ? 1 : voice().pitch());
    }

    /** What it leaves behind. This is not a loot table, because the format of those differs between versions of the game. */
    @Override
    protected void dropCustomDeathLoot(ServerLevel level, DamageSource source, boolean byPlayer) {
        super.dropCustomDeathLoot(level, source, byPlayer);
        int looting = source.getEntity() instanceof LivingEntity killer ? EnchantmentHelper.getEnchantmentLevel(
                level.registryAccess().lookupOrThrow(Registries.ENCHANTMENT).getOrThrow(Enchantments.LOOTING), killer) : 0;
        for (Life.Drop d : definition().life().drops()) drop(level, d, looting);
    }

    public void drop(ServerLevel level, Life.Drop d, int looting) {
        if (getRandom().nextFloat() >= d.chance()) return;
        boolean own = OwnItems.all().containsKey(d.item());
        Item item = own ? null : Names.value(BuiltInRegistries.ITEM, d.item(), "item");
        int n = d.least() + getRandom().nextInt(d.most() - d.least() + 1) + (looting > 0 && d.looting() > 0 ? getRandom().nextInt(looting * d.looting() + 1) : 0);
        while ((own || item != null) && n > 0) {
            ItemStack stack = own ? OwnItems.stack(d.item(), n, level.registryAccess()) : new ItemStack(item, Math.min(n, 64));
            n -= Math.max(1, stack.getCount());
            spawnAtLocation(level, stack);
        }
    }

    @Override
    protected int getBaseExperienceReward(ServerLevel level) {
        return definition().life().xp();
    }

    @Override
    public SpawnGroupData finalizeSpawn(ServerLevelAccessor level, DifficultyInstance difficulty, EntitySpawnReason reason, SpawnGroupData group) {
        wild = reason == EntitySpawnReason.NATURAL || reason == EntitySpawnReason.CHUNK_GENERATION;
        return super.finalizeSpawn(level, difficulty, reason, group);
    }

    /** The game refuses every place with water in it, except for creatures that say it is theirs. */
    @Override
    public boolean checkSpawnObstruction(LevelReader level) {
        Life.Wild w = definition().life().wild();
        return w != null && w.wet() ? level.isUnobstructed(this) : super.checkSpawnObstruction(level);
    }

    /** A monster that came by itself also goes by itself, and so do fish. All others stay. */
    private boolean passing() {
        Life.Wild w = definition().life().wild();
        return wild && w != null && !definition().scenery() && (w.monster() || w.wet()) && owner == null;
    }

    @Override
    public ItemStack getPickResult() {
        return PlacingItem.of(definition());
    }

    /** Turn into another creature, at the same place and with the same owner and name. {@code keep}: the numbers that go along, or null for all of them. */
    public void become(ServerLevel level, Identifier other, java.util.Set<String> keep) {
        EntityType<?> type = CarriedTypes.type(other);
        if (type == null || !(type.create(level, EntitySpawnReason.CONVERSION) instanceof CarriedMob m)) return;
        m.snapTo(getX(), getY(), getZ(), getYRot(), getXRot());
        m.setYBodyRot(yBodyRot);
        m.setYHeadRot(getYHeadRot());
        m.owner = owner;
        m.wild = wild;
        if (owner != null) m.setFlag("tame", true);
        m.memory().read(memory().write());
        if (keep != null) m.memory().only(keep);
        m.variant(m.definition().variant(definition().variants().get(variant()).name()));
        if (definition().sized() && m.definition().sized()) m.size(size);
        if (home != null && m.home != null && home.place() != null) m.home.place(home.place());
        m.setCustomName(getCustomName());
        m.setTarget(getTarget());
        discard();
        level.addFreshEntity(m);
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
            if (ride != null && ride.travel(this)) return;
            if (flight != null && flight.airborne()) {
                flight.travel();
                return;
            }
            if (swim != null && swim.leaping() && !isDeadOrDying()) {
                swim.fly();
                return;
            }
            if (swimming() && !isDeadOrDying()) {
                swim.travel();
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
        // The game of the player does not know that this creature does something, so it offers the other hand as well
        if (hand == InteractionHand.OFF_HAND && player.getUUID().equals(served)) return InteractionResult.PASS;
        InteractionResult result = answer(player, hand);
        if (hand == InteractionHand.MAIN_HAND) served = result.consumesAction() ? player.getUUID() : null;
        return result;
    }

    private InteractionResult answer(Player player, InteractionHand hand) {
        if (behaviors != null && !player.isSpectator() && !isDeadOrDying()) {
            ItemStack stack = player.getItemInHand(hand);
            for (Behavior b : behaviors) {
                if (b.used(this, player, hand, stack)) return InteractionResult.SUCCESS_SERVER;   // the client did not know that this does something
            }
        }
        if (ride != null) {
            InteractionResult result = ride.interact(this, player, hand);
            if (result != InteractionResult.PASS) return result;
        }
        return super.mobInteract(player, hand);
    }

    /** Riders sit on the seat locators, and move with the body. */
    @Override
    public Vec3 getPassengerRidingPosition(Entity passenger) {
        Held h = getAttached(McForAll.HELD);
        if (h != null && h.who() == passenger.getId()) {
            Vec3 at = locator(h.at());
            if (at != null) return at.add(passenger.getVehicleAttachmentPoint(this)).subtract(0, passenger.getBbHeight() * HANGS, 0);
        }
        List<String> seats = definition().seats();
        int i = Math.max(0, getPassengers().indexOf(passenger));
        Vec3 seat = seats.isEmpty() ? null : locator(seats.get(Math.min(i, seats.size() - 1)));
        return seat != null ? seat : super.getPassengerRidingPosition(passenger);
    }

    @Override
    protected void removePassenger(Entity passenger) {
        boolean held = passenger == held();
        super.removePassenger(passenger);
        if (level().isClientSide()) return;
        letsGo = held ? passenger : null;
        if (held) {
            removeAttached(McForAll.HELD);
            mcforall.runtime.fx.Effects.hangs(this, passenger, false);
        }
        else if (ride != null && passenger instanceof LivingEntity l) ride.gotOff(this, l);
    }

    private static final double HANGS = 0.8;             // of the height of who is held is below the locator
    private static final int THROWN = 30;                // ticks in which it does not touch whom it threw
    private Entity letsGo;                               // who was held until just now
    private Entity heldLast;                             // the same, on both sides, for a while
    private int heldAt;

    @Override
    public boolean causeFallDamage(double distance, float multiplier, DamageSource source) {
        return flight == null && body == null && super.causeFallDamage(distance, multiplier, source);
    }

    @Override
    public boolean hurtServer(ServerLevel level, DamageSource source, float amount) {
        if (still()) return false;
        if (source.getEntity() != null && (rides(source.getEntity()) || source.getEntity() == this || source.getEntity() instanceof LivingEntity by && peace(by))) return false;
        double share = definition().life().share(source) * (tough == null ? 1 : tough.share(this, source));
        if (share <= 0) return false;
        amount *= (float) share;
        if (!hitPart && parts != null) {
            BodyPart p = partHitBy(source);
            if (p != null) amount *= p.damage;
        }
        boolean hurt = thing() ? struck(level, source, amount) : crowd == null ? super.hurtServer(level, source, amount) : shared(level, source, amount);
        EntityDefinition d = definition();
        if (hurt && isAlive() && !d.hurts().isEmpty() && action() == null) play(d.clips().get(d.hurts().get(getRandom().nextInt(d.hurts().size())).clip()).name());
        if (hurt && isAlive() && behaviors != null) for (Behavior b : behaviors) b.hurt(this, source, amount);
        return hurt;
    }

    /** A blow on what grows stronger with the players around it. Each of them has a pause of their own between two blows, so for this one the pause of the game is theirs. */
    private boolean shared(ServerLevel level, DamageSource source, float amount) {
        amount /= (float) crowd.strength();
        if (!(source.getEntity() instanceof net.minecraft.world.entity.player.Player by)) return super.hurtServer(level, source, amount);
        mcforall.runtime.behavior.Crowd.Blow last = crowd.last(by);
        int pause = pause();
        float hard = lastHurt;
        pause(last == null ? 0 : Math.max(0, last.until() - tickCount));
        lastHurt = last == null ? 0 : last.amount();
        boolean hurt = super.hurtServer(level, source, amount);
        crowd.struck(this, by, new mcforall.runtime.behavior.Crowd.Blow(tickCount + pause(), lastHurt));
        if (pause() < pause) {
            pause(pause);
            lastHurt = hard;
        }
        return hurt;
    }

    /** Ticks in which the game does not let another blow through. */
    private int pause() {
        //? if >=26.3
        //~ return getInvulnerableTime();
        //? else
        return invulnerableTime;
        //? end
    }

    private void pause(int ticks) {
        //? if >=26.3
        //~ setInvulnerableTime(ticks);
        //? else
        invulnerableTime = ticks;
        //? end
    }

    /** A blow on a thing. It moves when it has a body that is light enough, and wears down when it can break. */
    private boolean struck(ServerLevel level, DamageSource source, float amount) {
        if (source.is(net.minecraft.tags.DamageTypeTags.BYPASSES_INVULNERABILITY)) return super.hurtServer(level, source, amount);
        if (isRemoved() || isDeadOrDying() || isInvulnerable() || tickCount < rests && amount <= hardest) return false;
        rests = tickCount + 10;
        hardest = amount;
        if (body != null) body.struck(source);
        wear();                                        // or two blows in one tick could take its last health without killing it
        float had = getHealth();
        if (!definition().breaks()) return true;
        if (!super.hurtServer(level, source, amount)) return false;
        if (isAlive()) {                               // a tick later: for what is gone at once a player sees hearts fly
            worn += had - getHealth();
            setHealth(had);
        }
        return true;
    }

    /** Take off what the last blow did. That is always less than it has. */
    private void wear() {
        if (worn > 0) setHealth(getHealth() - worn);
        worn = 0;
    }

    /** Whether the blow that takes its last health kills it: not when one of its reactions waits for that. */
    boolean falls(DamageSource source) {
        if (behaviors == null || isRemoved() || source.is(net.minecraft.tags.DamageTypeTags.BYPASSES_INVULNERABILITY)) return true;
        for (Behavior b : behaviors) if (b.dying(this, source)) return false;
        return true;
    }

    /** Its body hit something, this fast in blocks per second. */
    public void hit(double speed) {
        if (behaviors != null) for (Behavior b : behaviors) b.hit(this, speed);
    }

    //? if >=1.21.10
    @Override
    public boolean killedEntity(ServerLevel level, LivingEntity victim, DamageSource source) {
        if (behaviors != null) for (Behavior b : behaviors) b.killed(this, victim);
        return super.killedEntity(level, victim, source);
    }
    //? else
    //~ @Override
    //~ public boolean killedEntity(ServerLevel level, LivingEntity victim) {
    //~     if (behaviors != null) for (Behavior b : behaviors) b.killed(this, victim);
    //~     return super.killedEntity(level, victim);
    //~ }
    //? end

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
        if (fight != null && !isRemoved() && !dead) fight.dies(this, source);
        super.die(source);
        EntityDefinition d = definition();
        if (d.deaths().isEmpty()) return;
        lingers();
        if (flight != null && flight.plunge()) {           // first it comes down
            letsAllGo();
            stopAction();
            base = -1;
            return;
        }
        liesDown();
    }

    /**
     * Bedrock lets a creature without health fall over and takes it away within a second, whatever it still has to do. So who dies in a clip of its own keeps a little in what is told to players, and
     * {@link #getHealth} says that there is none. The message that it dies goes only to Java, see {@code ServerLevelMixin}.
     */
    private void lingers() {
        if (level().isClientSide()) return;
        setPose(net.minecraft.world.entity.Pose.DYING);
        setHealth(1);
    }

    /** Whether it dies in a clip of its own. */
    public boolean diesSlowly() {
        return !definition().deaths().isEmpty();
    }

    @Override
    public float getHealth() {
        return getPose() == net.minecraft.world.entity.Pose.DYING ? 0 : super.getHealth();
    }

    /** It is where it dies: the clip for that. */
    public void liesDown() {
        EntityDefinition d = definition();
        if (d.deaths().isEmpty() || isRemoved()) return;
        List<EntityDefinition.Take> fit = EntityDefinition.fitting(d.deaths(), d.deaths().size() > 1 ? sides() : new double[4]);
        dies = d.clips().get(fit.get(getRandom().nextInt(fit.size())).clip());
        play(dies.name());
    }

    /** How much higher or lower the ground is in front of it, behind it, left and right. */
    private double[] sides() {
        double[] out = new double[4];
        Vec3[] ways = {new Vec3(0, 0, 1), new Vec3(0, 0, -1), new Vec3(1, 0, 0), new Vec3(-1, 0, 0)};
        for (int i = 0; i < 4; i++) {
            Surface ground = Surface.under(level(), position().add(Pose.toWorld(ways[i], yBodyRot)).add(0, 1.45, 0), 2, true);
            out[i] = ground == null ? -DEEP : Math.clamp(ground.floor() - getY(), -DEEP, DEEP);
        }
        return out;
    }

    private void letsAllGo() {
        LivingEntity who = held();
        if (who instanceof Player) who.addEffect(new net.minecraft.world.effect.MobEffectInstance(net.minecraft.world.effect.MobEffects.SLOW_FALLING, 100, 0, false, false));       // it won, and does not fall to their death with it
        letGo(null, 0);
        ejectPassengers();
    }

    /** With a death clip it lies there until the clip ends, then plays its on_death effect. A thing without one is gone at once. */
    @Override
    protected void tickDeath() {
        EntityDefinition d = definition();
        if (d.deaths().isEmpty() && !thing()) {
            super.tickDeath();
            if (fight != null && isRemoved() && level() instanceof ServerLevel level) fight.dead(this, level);
            if (isRemoved() && level() instanceof ServerLevel level && d.onDeath() != null) Effects.play(level, d.onDeath(), position(), new Vec3(0, 1, 0), 1f, this);
            return;
        }
        if (!d.deaths().isEmpty() && getPose() != net.minecraft.world.entity.Pose.DYING) lingers();       // it was dying when the world was saved
        if (flight != null && flight.comesDown()) return;
        if (++deathTime == 1) letsAllGo();
        Rig.Clip last = d.deaths().isEmpty() ? null : dies == null ? d.clips().get(d.deaths().getFirst().clip()) : dies;
        float ends = last == null ? 0 : last.length() * 20 + 6;
        if (fight != null && level() instanceof ServerLevel level && !isRemoved()) fight.dying(this, level, Mth.ceil(last == null || !last.marks().containsKey(EndFight.PORTAL) ? ends : last.marks().get(EndFight.PORTAL) * 20) - deathTime);
        if (deathTime >= ends && level() instanceof ServerLevel level && !isRemoved()) {
            if (d.onDeath() != null) Effects.play(level, d.onDeath(), getBoundingBox().getCenter().subtract(0, getBbHeight() * 0.3, 0), new Vec3(0, 1, 0), 1f, this);
            else level.broadcastEntityEvent(this, (byte) 60);
            remove(RemovalReason.KILLED);
            if (fight != null) fight.dead(this, level);
        }
    }

    @Override
    public void addAdditionalSaveData(ValueOutput out) {
        super.addAdditionalSaveData(out);
        if (behaviors != null) behaviors.forEach(b -> b.save(out));
        if (held() != null && !(held() instanceof Player)) out.putBoolean("mcforall_holds", true);
        if (scenery != null) scenery.save(out);
        if (owner != null) out.putString("mcforall_owner", owner.toString());
        if (wild) out.putBoolean("mcforall_wild", true);
        if (fight != null && fight.ours()) out.putBoolean("mcforall_fight", true);
        if (fight != null && fight.over()) out.putBoolean("mcforall_fight_over", true);
        String known = memory().write();
        if (!known.isEmpty()) out.putString("mcforall_memory", known);
        if (definition().sized()) out.putFloat("mcforall_size", size);
    }

    @Override
    public void readAdditionalSaveData(ValueInput in) {
        super.readAdditionalSaveData(in);
        spills = in.getBooleanOr("mcforall_holds", false);
        ClipState s = getAttached(McForAll.CLIP);
        int clips = definition().clips().size();
        if (s != null && (s.base() >= clips || s.action() >= clips)) setAttached(McForAll.CLIP, new ClipState(definition().defaultClip(), -1, s.sequence(), -1f));     // saved by a version of the mod with more clips
        if (!level().isClientSide()) look();               // an older Fabric API takes away what it had when nothing was saved, as for /summon
        if (behaviors != null) behaviors.forEach(b -> b.load(in));
        if (still()) (scenery = new Scenery()).load(in);
        wild = in.getBooleanOr("mcforall_wild", false);
        if (fight != null) {
            fight.ours(in.getBooleanOr("mcforall_fight", false));
            fight.over(in.getBooleanOr("mcforall_fight_over", false));
        }
        memory().read(in.getStringOr("mcforall_memory", ""));
        if (definition().sized()) size(in.getFloatOr("mcforall_size", size));
        owner = in.getString("mcforall_owner").map(raw -> {
            try {
                return UUID.fromString(raw);
            } catch (IllegalArgumentException e) {
                McForAll.LOGGER.warn("[MCForAll] Ignoring invalid mcforall_owner UUID '{}'", raw);
                return null;
            }
        }).orElse(null);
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
        Sway leans = sway();
        for (BodyPart p : parts) {
            Vec3 local = pose.point(p.shape.bone(), p.shape.x(), p.shape.y(), p.shape.z()), at = toWorld(local).add(position());
            p.leans(leans == null ? Vec3.ZERO : Pose.toWorld(leans.place(local).subtract(local), yBodyRot).scale(getScale()));
            p.setOldPosAndRot();
            p.fit(getScale());
            p.setPos(at.x, at.y - p.getBbHeight() / 2, at.z);
            Parts.moved(p);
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
        if (behaviors != null) for (Behavior b : behaviors) b.removed(this);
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
            grips = base >= 0 && held() != null;
            set((s.posed() ? s.act(-1, -1f) : s).withBase(i));
        } else {
            actionTicks = 0;
            set(s.act(i, -1f).from(level().getGameTime()));
            striking = behaviors == null ? null : Attack.of(this, behaviors, clip);
            if (stays != null) stay(null);
        }
        return true;
    }

    /** Whether this attack is the one that goes on: two of them can have the same clip, such as one for when it is angry. */
    public boolean mine(Attack attack) {
        return striking == null || striking == attack;
    }

    public void striking(Attack attack) {
        striking = attack;
    }

    /** Stay where it is for as long as this clip plays. */
    public void stay(String clip) {
        stays = clip;
        updateControlFlags();
    }

    @Override
    protected void updateControlFlags() {
        super.updateControlFlags();
        if (stays == null) return;
        goalSelector.setControlFlag(Goal.Flag.MOVE, false);
        goalSelector.setControlFlag(Goal.Flag.JUMP, false);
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

    private List<String> flagged;                          // the list that flags was made from. No initial values: a behavior can ask before the constructor is done
    private Set<String> flags;

    /** Active entity visibility flags, immutable. Empty by default. */
    public Set<String> flags() {
        List<String> list = getAttached(McForAll.FLAGS);
        if (list != flagged) {                                     // that list never changes: another one takes its place
            flagged = list;
            flags = list == null ? null : Set.copyOf(list);
        }
        return flags == null ? Set.of() : flags;
    }

    /** Whether a named entity visibility flag is currently true. */
    public boolean flag(String name) {
        List<String> list = getAttached(McForAll.FLAGS);
        return list != null && list.contains(name);
    }

    /** Whether this creature does anything with a flag: a bone that it shows or hides, or something in its behavior. */
    public boolean knowsFlag(String name) {
        return definition().flags().contains(name) || definition().life().states().contains(name);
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

    public static final byte TURNED = 101;                 // a message of our own, only for Java
    private float bodyTurns, bodyOwes;                     // degrees that its body turned in the last tick, and those that it still has to go
    private float looked = Float.NaN;                      // the way it looked when it was last asked, NaN before its first tick
    private int turns;                                     // client: ticks in which its body goes along with it

    /** Whether something else than itself turned it, such as a command: then its body looks that way at once, or its clip, its effects and a camera on it would go the old way. */
    public void turned() {
        if (level().isClientSide() || body != null || still() || isPassenger() || ridden()) return;
        float now = getYRot();
        if (!Float.isNaN(looked) && Math.abs(Mth.wrapDegrees(now - looked)) < 0.5f) return;
        boolean first = Float.isNaN(looked);
        looked = yBodyRot = yBodyRotO = yHeadRot = yHeadRotO = now;
        if (!first) level().broadcastEntityEvent(this, TURNED);
    }

    /** From here on a turn is not its own, until {@link #turned}. */
    public void looks() {
        if (!Float.isNaN(looked)) looked = getYRot();
    }

    @Override
    public void handleEntityEvent(byte id) {
        if (id == TURNED) turns = 5;                       // it hears the new way in the same tick, and goes there in three
        else super.handleEntityEvent(id);
    }

    @Override
    public void tick() {
        turned();
        super.tick();
        looked = getYRot();
        if (isVehicle() && held() instanceof LivingEntity who) {
            heldLast = who;
            heldAt = tickCount;
        } else if (heldLast != null && tickCount - heldAt >= THROWN) heldLast = null;
        if (turns > 0 && level().isClientSide()) {
            turns--;
            yBodyRot = yBodyRotO = getYRot();
        }
        if (passing() && definition().life().wild().monster() && level().getDifficulty() == Difficulty.PEACEFUL && !level().isClientSide()) discard();
        if (level().isClientSide()) {
            if (definition().turnsFreely() && !definition().leans()) followPlaces();
        } else {
            sent = getAttached(McForAll.TURN);
            holdOn();
            chooseClips();
            if (stays != null && !stays.equals(action())) stay(null);
        }
        wear();
        if (thing()) setAirSupply(getMaxAirSupply());
        if (still() && level() instanceof ServerLevel level) {
            yBodyRot = yHeadRot = getYRot();
            if (scenery == null) scenery = new Scenery();
            scenery.tick(this, level);
        }
        // The game lets a body jump to where it looks. Not when something put it there: then it looks that way at once
        float turns = onGround() ? turning() : turning() * 2;                    // in the air and in water it has a speed of its own for that, and its body goes along with it
        float off = Mth.wrapDegrees(yBodyRot - yBodyRotO);
        if (!thing() && !still() && body == null && !ridden() && tickCount > 3 && position().distanceToSqr(xo, yo, zo) < LEAP) {
            boolean stands = onGround() && Mth.square(getX() - xo) + Mth.square(getZ() - zo) < 2.5e-7;          // then the game only turns it now and then, and it still has some to go
            if (stands) off = Math.abs(off) > 0.01f ? Math.clamp(off, -1.5f * turns, 1.5f * turns) : bodyOwes;
            bodyTurns = mcforall.runtime.behavior.Steps.follow(off, bodyTurns, turns, mcforall.runtime.behavior.Steps.quick(turns, definition().heavy() * getScale()));
            bodyOwes = off - bodyTurns;
            yBodyRot = yBodyRotO + bodyTurns;
        } else {
            bodyTurns = off;
            bodyOwes = 0;
        }
        leanO = lean;
        if (definition().leans()) lean = leanOf(getAttached(McForAll.TURN));
        go(level().isClientSide() ? 0f : 1f);          // a client is at the beginning of this tick: a pose does not go back, so after its end every picture in between would be the same
        moveParts();
        if (level() instanceof ServerLevel level) {
            if (fight != null) fight.tick(this, level);
            if (isRemoved()) return;
            playCues(level);
            if (tickCount <= 1 && body != null && getAttached(McForAll.TURN) instanceof Quaternionfc lay) body.lay(new Quaternionf(lay));
            if (behaviors != null) for (Behavior b : behaviors) {
                b.tick(this);
                if (isRemoved()) return;                    // it became something else, or went away
            }
            followOrder();
            carry(level);
        }
        looked = getYRot();
    }

    /** Where one of the things that it always has comes out, and which way that goes. Null when there is no such place. */
    public Stage.Spot spot(EntityDefinition.Attached a) {
        Vec3 at = isRemoved() ? null : locator(a.at());
        if (at != null && a.ground()) at = mcforall.runtime.fx.Ground.at(level(), at);
        return at == null ? null : new Stage.Spot(at, a.ground() ? new Vec3(0, 1, 0) : locatorDirection(a.at()));
    }

    private static final Set<String> TOLD = java.util.concurrent.ConcurrentHashMap.newKeySet();

    /** Says once when something that stands still has an effect that nobody can see come out of anything. */
    private void hidden(EntityDefinition d) {
        for (EntityDefinition.Attached a : d.attached()) {
            Vec3 at = a.effect() == null ? null : locator(a.at());
            if (at == null) continue;
            String wrong = a.ground() ? spot(a) == null ? "finds no ground within 16 blocks" : null : mcforall.runtime.fx.Ground.buried(level(), at) ? "is inside a block, so nobody sees where it comes from; let it look for the ground with fx.loop(..., on=\"ground\")" : null;
            if (wrong != null && TOLD.add(d.id() + " " + a.at())) {
                McForAll.LOGGER.warn("[MCForAll] {}: its effect {} at {} ({} {} {}) {}", d.id(), a.effect(), a.at(), Mth.floor(at.x), Mth.floor(at.y), Mth.floor(at.z), wrong);
            }
        }
    }

    /** How lively something on it should be now. */
    public float wants(Lively.Stirs stirs) {
        return stirs.wants(flags(), !isDeadOrDying(), hurtTime > 0, animator != null && animator.acts() != null, (float) (walkingSpeed() / getScale() / definition().brisk()));
    }

    /** The lights and the fog that it always has. The picture of a light is an effect that clients play themselves. */
    private void carry(ServerLevel level) {
        EntityDefinition d = definition();
        if (d.attached().isEmpty() && d.fogs().isEmpty() || isRemoved()) return;
        if (tickCount == 40 && thing()) hidden(d);
        if (level.players().isEmpty()) return;
        Set<String> flags = flags();
        for (int i = 0; i < d.attached().size(); i++) {
            EntityDefinition.Attached a = d.attached().get(i);
            if (!EntityDefinition.holds(a.when(), flags)) continue;
            EffectDefinition has = a.effect() == null ? null : Effects.get(a.effect());
            if (has != null && (tickCount + getId()) % Math.max(2, Math.round(has.length() * 20)) == 0) {
                java.util.function.Supplier<Stage.Spot> where = () -> spot(a);
                Effects.lines(level, has, where);
                Stage.play(level, has.quiet(), where, true, 1f, has.length(), this, this, p -> false, p -> true);
                Stage.Spot out = a.ground() ? where.get() : null;
                if (out != null) Effects.play(level, has.bare(), out.at(), out.way(), 0, 1f, null, p -> !Effects.plays(p), null, has.length());      // no animation of Bedrock can look for the ground
                for (EffectDefinition.Cue s : has.sounds()) {
                    Effects.later(level, s.at(), () -> {
                        if (!isRemoved()) Effects.sound(level, s, position());
                    });
                }
            }
            if (a.level() <= 0 || (tickCount + getId()) % Math.clamp(d.lightEvery(), 1, 5) != 0) continue;           // it goes no faster than that
            Stage.Spot there = spot(a);
            if (there == null) continue;
            Vec3 at = there.at();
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
                mcforall.runtime.fx.FogDefinition look = mcforall.runtime.fx.FogZones.get(f.fog());
                if (fight != null && look != null && fight.clears(look.blend())) continue;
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
                Supplier<Stage.Spot> where = () -> {
                    Vec3 at = isRemoved() || !plays(run) ? null : locator(cue.locator());
                    return at == null ? null : new Stage.Spot(at, locatorDirection(cue.locator()));
                };
                Effects.lines(level, d, where);
                Stage.play(level, d, where, true, 1f, cue.end() - cue.start(), CarriedMob.this, CarriedMob.this, p -> Effects.about(p, CarriedMob.this), p -> true);
            }

            @Override
            public void mark(Rig.Clip clip, String name, int run) {
                if (behaviors != null) for (Behavior b : behaviors) if (!(b instanceof Attack a) || mine(a)) b.mark(CarriedMob.this, clip, name);
                Mcfa.MARK.invoker().reached(CarriedMob.this, clip.name(), name);
            }
        });
    }

    @Override
    public void playSound(SoundEvent sound, float volume, float pitch) {
        if (isSilent()) return;
        if (level() instanceof ServerLevel level && mcforall.runtime.fx.Sounds.special(sound)) {
            mcforall.runtime.fx.Sounds.play(level, sound, position(), getSoundSource(), volume, pitch, p -> true);
        } else {
            super.playSound(sound, volume, pitch);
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
        if (grips && held() == null) {                     // however it lost them: its claws do not stay closed around nobody
            grips = false;
            base = -1;
        }
        if (s.posed()) return;
        if (s.action() >= 0) {
            Rig.Clip clip = definition().clips().get(s.action());
            if (clip.loop().equals("once") && ++actionTicks >= clip.length() * 20) set(s = s.act(-1, -1f));
        }
        standing = walkingSpeed() > WALKING ? 0 : Math.min(standing + 1, STANDING_TICKS);
        set(s.withBase(base >= 0 ? base : definition().move(movement())));
    }

    /** How it moves now: idle, walk, run, fly, glide, hover, narrow, plunge, swim or float. */
    protected String movement() {
        if (body != null) return onGround() ? "walk" : "fly"; // the roll stands still when it does
        if (flight != null && flight.plunges()) return "plunge";
        if (flight != null && flight.tucks()) return "narrow";
        if (flight != null && flight.airborne()) {
            slow = getDeltaMovement().horizontalDistance() < (slow ? 0.2 : 0.13);                // two borders, or it would go to and fro between the two
            String now = flight.glides() ? "glide" : slow ? "hover" : "fly";
            if (++aloftTicks >= ALOFT_TICKS || aloft == null || aloft.equals("glide") && !now.equals("glide")) {          // a beat never comes too late
                if (!now.equals(aloft)) aloftTicks = 0;
                aloft = now;
            }
            return aloft;
        }
        aloft = null;
        if (swimming()) return getDeltaMovement().multiply(1, definition().floats() ? 0 : 1, 1).length() > 0.03 ? "swim" : "float";
        if (standing >= STANDING_TICKS) {
            pace = 0;
            running = false;
            return "idle";
        }
        // Over a few ticks, and with some room between the two, or in every bend it would change its legs
        pace += (walkingSpeed() / getScale() - pace) * 0.3;
        double from = definition().runsFrom();
        running = from > 0 && pace > from * (running ? 0.85 : 1.1);
        return running ? "run" : "walk";
    }

    /** Horizontal speed in blocks per second. */
    public double walkingSpeed() {
        return Math.hypot(getX() - xo, getZ() - zo) * 20;
    }

    /** Bring the skeleton to this moment and return it, for a picture. */
    public Pose animate(float partialTick) {
        go(partialTick);
        return animator.pose();
    }

    /** Bring what it plays to this moment, once per tick. The skeleton follows when somebody asks for it. */
    private void go(float partialTick) {
        EntityDefinition d = definition();
        boolean fresh = animator == null;
        if (fresh) animator = new Animator(d.rig(), d.look());
        float body = Mth.rotLerp(partialTick, yBodyRotO, yBodyRot);
        float head = Mth.wrapDegrees(Mth.rotLerp(partialTick, yHeadRotO, yHeadRot) - body);
        double now = (tickCount - 1 + partialTick) / 20.0, speed = walkingSpeed() / getScale();
        ClipState s = clipState();
        if (fresh && s.action() >= 0 && s.began() >= 0) animator.joins((level().getGameTime() - s.began()) / 20.0);
        if (d.sway() == null || s.posed()) {
            animator.go(s, now, speed, head, getXRot(partialTick), null, false, false);
            enliven(now, partialTick, body, s.posed());
            return;
        }
        if (sway == null) sway = new Sway(d.sway(), d.rig());
        boolean dead = isDeadOrDying();
        sway.update(now, dead ? 0 : Mth.wrapDegrees(yBodyRot - yBodyRotO) * 20, dead ? 0 : speed, (getY() - yo) * 20 / getScale(), !onGround(), sway.calms(animator.acts()), sway.aims(animator.acts()));
        animator.go(s, now, speed, head, getXRot(partialTick), sway, s.base() >= 0 && (s.base() == d.move("fly") || s.base() == d.move("hover") || s.base() == d.move("glide") || s.base() == d.move("narrow")),
                s.base() == d.move("glide") && d.moves("glide"));
        enliven(now, partialTick, body, false);
    }

    /** Whatever moves by itself on it, on top of its clips. That goes on from where it was, so it needs every pose. */
    private void enliven(double now, float partialTick, float yaw, boolean posed) {
        List<Lively.Shape> all = definition().lively();
        if (all.isEmpty() || posed) return;
        if (lively == null || lively.length != all.size()) {
            lively = new Lively[all.size()];
            for (int i = 0; i < lively.length; i++) lively[i] = new Lively(all.get(i), definition().rig(), Mth.frac(getId() * 0.618f + i * 0.37f) * 20);
        }
        Vec3 at = getPosition(partialTick);
        Pose pose = animator.pose();
        for (Lively one : lively) one.move(pose, now, at.x, at.y, at.z, yaw, getScale(), wants(one.stirs()));
    }

    /** The pose for a picture of it on the screen. */
    public Pose drawn(float partialTick) {
        Pose pose = animate(partialTick);
        mcforall.runtime.lab.Frames.drawn(this, partialTick, pose);
        return pose;
    }

    /** A plane in the world: what is past it, the way that it looks, is not there. */
    public record Cut(Vec3 at, Vec3 way) {
        public boolean hides(Vec3 p) {
            return p.subtract(at).dot(way) > 0;
        }
    }

    /** The gate of the clip that it plays, or null. */
    public Rig.Gate gate() {
        Rig.Clip c = animator == null ? null : animator.acts();
        return c == null ? null : c.gate();
    }

    /** The gate that it goes through at the moment of the last pose, or null. It stands where its locator was when it opened: who comes to see it after that does not know where, and sees all of it. Only clients ask for it. */
    public Cut cut() {
        Rig.Gate g = gate();
        if (g == null || animator.joined() > g.start() || animator.actionTime() < g.start() || animator.actionTime() > g.end()) return cut = null;
        if (cut != null && cutRun == animator.run()) return cut;
        Vec3 at = pose().locator(g.locator()), way = pose().direction(g.locator());
        if (at == null || way == null || way.lengthSqr() < 1e-6) return cut = null;
        // The way that it goes, not as it leans into its bend now or as its body still comes after that: far ahead a few degrees are many blocks
        at = Pose.toWorld(at, getYRot()).scale(getScale()).add(position());
        way = Pose.toWorld(way, getYRot());
        cutRun = animator.run();
        return cut = new Cut(at, way.normalize().scale(g.out() ? -1 : 1));
    }

    /** Whether a place on it is past its gate, or it cannot be seen at all while it goes through one: then nothing comes out of there. */
    public boolean gone(Vec3 place) {
        if (gate() == null) return false;
        Cut now = cut();
        return now != null && place != null && now.hides(place) || animator.pose().rig.seen(animator.pose()) < 0.02f;
    }

    /** How its body answers to its real movement at the moment of the last pose, or null. */
    public Sway sway() {
        return clipState().posed() ? null : sway;
    }

    /** Something heavy gets going and halts in its own time: it pushes itself off a little harder every tick, and a little less when it is there. */
    @Override
    public void moveRelative(float speed, Vec3 input) {
        float ticks = definition().heavy() * getScale();
        if (ticks < 1.2f || !onGround() || ridden() || isInWater() || isInLava() || isDeadOrDying()) {
            push = Vec3.ZERO;
            super.moveRelative(speed, input);
            return;
        }
        push = mcforall.runtime.behavior.Steps.push(push, input, speed, getYRot(), getAttributeValue(net.minecraft.world.entity.ai.attributes.Attributes.MOVEMENT_SPEED), ticks);
        if (input.lengthSqr() < 1e-7 && push.lengthSqr() > 1e-7) {           // it does not slide off an edge where it wanted to halt
            Vec3 next = push.scale(2.2).add(getDeltaMovement().multiply(1, 0, 1));
            if (level().noCollision(this, getBoundingBox().move(next.x, -maxUpStep() - 0.5, next.z))) {
                push = Vec3.ZERO;
                setDeltaMovement(getDeltaMovement().multiply(0, 1, 0));
            }
        }
        setDeltaMovement(getDeltaMovement().add(push));
    }

    /** It comes out of a dash or a leap with this speed, and goes on from there. */
    public void carryOn() {
        push = definition().heavy() * getScale() < 1.2f ? Vec3.ZERO : getDeltaMovement().multiply(0.4, 0, 0.4);
    }

    /** How much faster or slower something of its weight gets in one tick when it flies or swims, for one that goes {@code speed} blocks per tick. */
    public double gains(double speed) {
        double ticks = definition().heavy() * getScale();
        return ticks < 1.2 ? Double.MAX_VALUE : speed / (ticks * 1.5);
    }

    /** The same for a dive or a dash through the air, where something light is there at once: {@code most} at most. */
    public double nimble(double most) {
        return Math.clamp(nimble() * 1.5, 0.2, most);
    }

    /** The part of the way to another speed that something of its weight gets in one tick, for a dash. */
    public double nimble() {
        return 1 / Math.max(1, definition().heavy() * getScale() * 0.5);
    }

    /** Where a locator of the model is in the world right now, or null when the model does not have it. */
    public Vec3 locator(String name) {
        Vec3 p = pose().locator(name);
        return p == null ? null : toWorld(p).add(position());
    }

    /** The same as somebody sees it now, between two ticks. {@code name}: null is the middle of its body. */
    public Vec3 shown(String name, float partial) {
        Vec3 p = name == null ? null : pose().locator(name);
        return getPosition(partial).add(p == null ? new Vec3(0, getBbHeight() / 2, 0) : toWorld(p, Mth.rotLerp(partial, yBodyRotO, yBodyRot)));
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
        return passing();
    }
}
