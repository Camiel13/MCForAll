package mcforall.runtime.behavior;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonNull;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.google.gson.JsonPrimitive;
import mcforall.runtime.CarriedMob;
import mcforall.runtime.McForAll;
import mcforall.runtime.OwnItems;
import mcforall.runtime.Rules;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.Identifier;
import net.minecraft.tags.TagKey;
import net.minecraft.util.Mth;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.Mob;
import net.minecraft.world.entity.MobCategory;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.ClipContext;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.storage.ValueInput;
import net.minecraft.world.level.storage.ValueOutput;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.HitResult;
import net.minecraft.world.phys.Vec3;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.function.Predicate;

/**
 * A will of its own, written in Python: {@link Script} runs it, here is what it can ask and do, and {@link Orders} moves the creature. What there is stands in {@code mcforall/behavior/me.py}; a test keeps
 * the two equal.
 */
public final class Mind implements Behavior, Script.World {
    private static final int MOST_NEAR = 32, AGAIN = 40;   // creatures in a list; ticks after a mistake before it tries again
    private static final double LONG_AGO = 1000;
    private static final Set<String> TOLD = new HashSet<>();

    private record Heard(LivingEntity who, long at) {}

    private record Found(Vec3 place, int at) {}

    private final CarriedMob mob;
    private final Script script;
    private final Map<String, Object> memory = new TreeMap<>();
    private final Map<String, Heard> heard = new HashMap<>();
    private final Map<String, Found> found = new HashMap<>();
    private final List<Names.Kinds> kinds = new ArrayList<>();
    private final Map<String, Predicate<BlockPos>> blocks = new HashMap<>();
    private final List<Act> acts = new ArrayList<>();
    private final Map<String, String> numbers = new HashMap<>();
    private final String when, key;
    private final int every;
    private final boolean waits;
    private Orders orders;
    private int next;
    private boolean rests;                                 // told by a command to leave the creature alone
    private Attack asked;                                  // by a command: until that is over it has nothing to say
    private boolean on, told;                              // whether this is the mind that it uses now; whether it said how to move since it woke up
    private Vec3 born;
    private long hurtAt = Long.MIN_VALUE;
    private LivingEntity hurtBy;
    private static final int MOST_BLOWS = 128;
    private final java.util.ArrayDeque<Long> blows = new java.util.ArrayDeque<>();     // when it was hit, the last ones
    private String note;

    Mind(CarriedMob mob, Behaviors.Params p) {
        this.mob = mob;
        JsonObject json = p.json();
        when = p.text("when", null);
        key = "mcforall_mind_" + p.index();
        every = Math.max(1, (int) Math.round(Behaviors.clampFinite(p.number("every", 0), 0, 0, 60) * 20));
        waits = p.flag("waits", false);
        json.getAsJsonObject("remembers").entrySet().forEach(e -> memory.put(e.getKey(), Script.value(e.getValue())));
        if (json.has("whole")) json.getAsJsonObject("whole").entrySet().forEach(e -> numbers.put(e.getKey(), e.getValue().getAsString()));
        for (String k : Names.strings(json, "kinds")) {
            JsonObject one = new JsonObject();
            JsonArray list = new JsonArray();
            list.add(k);
            one.add("of", list);
            kinds.add(Names.kinds(one, "of"));
        }
        List<String> written = Names.strings(json, "named"), names = Names.strings(json, "blocks");
        for (int i = 0; i < names.size(); i++) blocks.put(written.get(i), block(names.get(i)));
        JsonArray steps = json.has("steps") && json.get("steps").isJsonArray() ? json.getAsJsonArray("steps") : new JsonArray();
        for (int i = 0; i < steps.size(); i++) acts.add(new Act(new Behaviors.Params(steps.get(i).getAsJsonObject(), i)));
        script = new Script(json.getAsJsonArray("functions"), memory, this);
    }

    private Predicate<BlockPos> block(String name) {
        if (name.startsWith("#")) {
            TagKey<Block> tag = TagKey.create(Registries.BLOCK, Identifier.parse(name.substring(1)));
            return p -> mob.level().getBlockState(p).is(tag);
        }
        Block b = Names.value(BuiltInRegistries.BLOCK, Identifier.parse(name), "block");
        return p -> b != null && mob.level().getBlockState(p).getBlock() == b;
    }

    @Override
    public void attach(CarriedMob mob) {
        for (Mind m : mob.behaviors(Mind.class)) if (m.orders != null) orders = m.orders;
        if (orders != null) return;
        orders = new Orders(mob);
        mob.goal(1, orders);
    }

    /** What it says that it is doing, or null. For who makes it. */
    public static String note(CarriedMob mob) {
        for (Mind m : mob.behaviors(Mind.class)) if (m.on) return m.note;
        return null;
    }

    /** Let it do nothing by itself, or give it its will back. False when it has none. */
    public static boolean rest(CarriedMob mob, boolean rests) {
        List<Mind> all = mob.behaviors(Mind.class);
        for (Mind m : all) {
            m.rests = rests;
            m.next = 0;
            m.on = false;
            m.script.restart();
            m.orders.look(null);
            m.orders.stay();
        }
        return !all.isEmpty();
    }

    /** Somebody else asks for this attack: it stays where it is for that, looks at its enemy, and then goes on with what it was doing. */
    static void asked(CarriedMob mob, Attack attack, LivingEntity enemy) {
        for (Mind m : mob.behaviors(Mind.class)) {
            m.asked = attack;
            m.orders.look(enemy);
            m.orders.stay();
            m.orders.began(attack);
        }
    }

    // ---- thinking ----

    @Override
    public void tick(CarriedMob mob) {
        if (born == null) born = mob.position();
        if (asked != null) {
            if (asked.running(mob)) return;
            asked = null;
            orders.look(null);
        }
        if (rests || mob.isDeadOrDying() || mob.isRemoved() || mob.ridden() || mob.isNoAi()) return;
        Mind now = null;
        for (Mind m : mob.behaviors(Mind.class)) if (now == null && mob.holds(m.when)) now = m;
        if (now != this) {
            if (on) script.restart();
            on = false;
            if (now == null) orders.usual();
            return;
        }
        if (!on) next = 0;
        on = true;
        if (mob.tickCount < next) return;
        LivingEntity target = mob.getTarget();
        if (target != null && (!target.isAlive() || target.isRemoved() || target.isSpectator())) mob.setTarget(null);
        memory.replaceAll((k, v) -> v instanceof Entity e && e.isRemoved() ? null : v);
        told = false;
        try {
            double wait = script.run();
            next = mob.tickCount + (script.waiting() ? Math.max(1, (int) Math.round(wait * 20)) : every);
            if (!waits && !told) {
                orders.look(null);
                orders.stay();
            }
        } catch (Script.Mistake e) {
            wrong(e.getMessage());
        } catch (RuntimeException e) {
            McForAll.LOGGER.error("[MCForAll] A mind", e);
            wrong(String.valueOf(e));
        }
    }

    private void wrong(String cause) {
        String said = script.where() + ": " + cause;
        if (TOLD.add(mob.definition().id() + said)) McForAll.LOGGER.error("[MCForAll] The mind of {} makes a mistake in {}. It does what is usual for a moment and then begins again", mob.definition().id(), said);
        note = "mistake in " + said;
        script.restart();
        orders.usual();
        next = mob.tickCount + AGAIN;
    }

    @Override
    public void hurt(CarriedMob mob, DamageSource source, float amount) {
        hurtAt = mob.level().getGameTime();
        blows.addLast(hurtAt);
        if (blows.size() > MOST_BLOWS) blows.removeFirst();
        if (source.getEntity() instanceof LivingEntity e) hurtBy = e;
    }

    // ---- what it knows ----

    @Override
    public Object me() {
        return mob;
    }

    @Override
    public void enemy(Object who) {
        if (who != null && !(who instanceof LivingEntity)) throw new Script.Mistake("an enemy is somebody, and not " + Script.what(who));
        LivingEntity e = (LivingEntity) who;
        mob.setTarget(e == null || e == mob || !e.isAlive() || mob.trusts(e) || !e.canBeSeenAsEnemy() || !mob.canAttack(e) ? null : e);
    }

    private static double seconds(long ticks) {
        return ticks < 0 || ticks > LONG_AGO * 20 ? LONG_AGO : ticks / 20.0;
    }

    private static String brief(Identifier id) {
        return id.getNamespace().equals("minecraft") ? id.getPath() : id.toString();
    }

    private static Vec3 way(LivingEntity e) {
        return new Vec3(e.getX() - e.xo, e.getY() - e.yo, e.getZ() - e.zo).scale(20);
    }

    /** Whether this one looks that way, within so many degrees. */
    private boolean looks(LivingEntity e, double degrees) {
        Vec3 to = mob.getBoundingBox().getCenter().subtract(e.getEyePosition());
        return to.lengthSqr() < 1e-6 || e.getViewVector(1).dot(to.normalize()) > Math.cos(Math.toRadians(degrees)) && e.hasLineOfSight(mob);
    }

    @Override
    public Object get(Object of, String name) {
        if (!(of instanceof LivingEntity e)) throw new Script.Mistake(Script.what(of) + " has no ." + name);
        boolean me = e == mob;
        return switch (name) {
            case "place" -> e.position();
            case "eyes" -> e.getEyePosition();
            case "look" -> e.getViewVector(1);
            case "way" -> way(e);
            case "speed" -> way(e).length();
            case "distance" -> me ? 0.0 : orders.gap(e);
            case "health" -> (double) Math.clamp(e.getHealth() / Math.max(1e-3f, e.getMaxHealth()), 0f, 1f);
            case "width" -> (double) e.getBbWidth();
            case "height" -> (double) e.getBbHeight();
            case "kind" -> brief(BuiltInRegistries.ENTITY_TYPE.getKey(e.getType()));
            case "name" -> e.getName().getString();
            case "player" -> e instanceof Player;
            case "alive" -> e.isAlive() && !e.isRemoved();
            case "ground" -> e.onGround() && !(e instanceof CarriedMob m && m.flight() != null && m.flight().airborne());         // on its way down it may touch it already
            case "flying" -> e instanceof CarriedMob m ? m.flight() != null && m.flight().airborne() : e.isFallFlying() || e instanceof Player p && p.getAbilities().flying;
            case "water" -> e.isInWater();
            case "lava" -> e.isInLava();
            case "swimming" -> e instanceof CarriedMob m ? m.swimming() : (e.isInWater() || e.isInLava()) && !e.onGround();
            case "depth" -> Math.max(0, surface(e.position()) - e.getY());
            case "burning" -> e.isOnFire();
            case "safe" -> e.isInvulnerable() || e instanceof Player p && (p.isCreative() || p.isSpectator());
            case "sneaking" -> e.isShiftKeyDown();
            case "sprinting" -> e.isSprinting();
            case "blocking" -> e.isBlocking();
            case "using" -> e.isUsingItem();
            case "item" -> {
                ItemStack s = e.getMainHandItem();
                OwnItems.Kind k = s.isEmpty() ? null : OwnItems.kind(s);
                yield s.isEmpty() ? null : k != null ? k.id().toString() : brief(BuiltInRegistries.ITEM.getKey(s.getItem()));
            }
            case "enemy" -> e instanceof Mob m ? m.getTarget() : e.tickCount - e.getLastHurtMobTimestamp() < 200 ? e.getLastHurtMob() : null;
            case "hurt" -> me ? seconds(hurtAt == Long.MIN_VALUE ? -1 : mob.level().getGameTime() - hurtAt) : e.getLastHurtByMob() == null ? LONG_AGO : seconds(e.tickCount - e.getLastHurtByMobTimestamp());
            case "sees_me" -> me || looks(e, 60);
            case "aims_at_me" -> me || looks(e, 4 + Math.toDegrees(Math.atan2(mob.getBbWidth() / 2 + 0.2, Math.max(1, e.distanceTo(mob)))));
            default -> me ? mine(name) : missing(name);
        };
    }

    private static Object missing(String name) {
        throw new Script.Mistake("only the creature itself has ." + name);
    }

    private Object mine(String name) {
        return switch (name) {
            case "owner" -> mob.owner() == null ? null : mob.level().getPlayerByUUID(mob.owner());
            case "home" -> mob.home() != null && mob.home().place() != null ? mob.home().place() : born;
            case "hurt_by" -> hurtBy != null && hurtBy.isAlive() && !hurtBy.isRemoved() ? hurtBy : null;
            case "busy" -> mob.action() != null;
            case "time" -> mob.level().getGameTime() / 20.0;
            case "day" -> Rules.day(mob.level());
            case "rain" -> mob.level().isRaining();
            case "light" -> (double) mob.level().getMaxLocalRawBrightness(mob.blockPosition());
            case "stuck" -> orders.stuck();
            case "holds" -> mob.held();
            default -> throw new Script.Mistake("this version of the runtime does not know me." + name);
        };
    }

    // ---- what it can ask and do ----

    private static LivingEntity somebody(Object o) {
        if (o instanceof LivingEntity e) return e;
        throw new Script.Mistake("this is for somebody, and not for " + Script.what(o));
    }

    private static double or(Object o, double otherwise) {
        return o == null ? otherwise : Script.number(o);
    }

    private Object moved(Runnable how) {
        if (!told) orders.look(null);
        told = true;
        how.run();
        return null;
    }

    @Override
    public Object call(String name, Object[] v) {
        return switch (name) {
            case "near" -> near(Script.list(v[0]), Script.number(v[1]));
            case "nearest" -> near(Script.list(v[0]), Script.number(v[1])).stream().findFirst().orElse(null);
            case "far" -> orders.gap(v[0]);
            case "sees" -> v[0] instanceof LivingEntity e ? (Object) mob.hasLineOfSight(e) : (Object) clear(mob.getEyePosition(), Orders.spot(v[0]));
            case "ready" -> attack(v[0]) != null;
            case "can" -> {
                Attack a = attack(v[0]);
                yield a != null && mob.getTarget() != null && a.possible(mob) && a.fits(mob, mob.getTarget());
            }
            case "flag" -> mob.flag((String) v[0]);
            case "number" -> (double) mob.number(numbers.getOrDefault((String) v[0], (String) v[0]), mob.getTarget() instanceof Player p ? p : null);
            case "heard" -> {
                Heard h = heard.get(Script.text(v[0]));
                yield h != null && h.who.isAlive() && !h.who.isRemoved() && mob.level().getGameTime() - h.at <= Script.number(v[1]) * 20 ? h.who : null;
            }
            case "ahead" -> beside(mob.position(), mob.yBodyRot, Script.number(v[0]), Script.number(v[1])).add(0, Script.number(v[2]), 0);
            case "around" -> {
                LivingEntity e = v[0] instanceof LivingEntity x ? x : null;
                double r = Math.toRadians(Script.number(v[2])), far = Script.number(v[1]);
                yield standing(beside(Orders.spot(v[0]), e == null ? 0 : e.getYHeadRot(), Math.cos(r) * far, Math.sin(r) * far));
            }
            case "ground" -> {
                Vec3 at = stand(Orders.spot(v[0]), 24);
                yield at == null ? Orders.spot(v[0]) : at;
            }
            case "free" -> free(Orders.spot(v[0]));
            case "block" -> {
                BlockPos p = BlockPos.containing(Orders.spot(v[0]));
                yield mob.level().hasChunkAt(p) ? brief(BuiltInRegistries.BLOCK.getKey(mob.level().getBlockState(p).getBlock())) : "air";
            }
            case "find" -> find(Script.list(v[0]), Script.number(v[1]));
            case "surface" -> {
                Vec3 at = Orders.spot(v[0]);
                yield new Vec3(at.x, surface(at), at.z);
            }
            case "shore" -> once("shore " + v[0], () -> shore((int) Math.clamp(Script.number(v[0]), 1, 24)));
            case "pool" -> {
                if (mob.swim() == null) throw new Script.Mistake("it cannot swim: give it behavior.swim(...)");
                yield once("pool " + v[0], () -> mob.swim().pool((int) Math.clamp(Script.number(v[0]), 1, 24)));
            }
            case "cover" -> cover(somebody(v[0]), Math.clamp(Script.number(v[1]), 2, 24));
            case "random" -> Script.number(v[0]) + mob.getRandom().nextDouble() * (Script.number(v[1]) - Script.number(v[0]));
            case "chance" -> mob.getRandom().nextDouble() < Script.number(v[0]);
            case "pick" -> Script.list(v[0]).isEmpty() ? null : Script.list(v[0]).get(mob.getRandom().nextInt(Script.list(v[0]).size()));
            case "go" -> {
                boolean[] there = {false};
                moved(() -> there[0] = orders.go(aim(v[0]), Script.number(v[1]), Script.number(v[2]), or(v[3], -1)));
                yield there[0];
            }
            case "away" -> moved(() -> orders.away(aim(v[0]), Script.number(v[1])));
            case "circle" -> moved(() -> orders.circle(aim(v[0]), Script.number(v[1]), Script.number(v[2]) < 0 ? -1 : 1, Script.number(v[3]), or(v[4], -1)));
            case "step" -> moved(() -> orders.step(Script.number(v[0]), Script.number(v[1]), Script.number(v[2])));
            case "stop" -> moved(orders::stay);
            case "usual" -> moved(orders::usual);
            case "look" -> {
                if (!told) orders.stay();
                told = true;
                orders.look(v[0] == null ? null : aim(v[0]));
                yield null;
            }
            case "jump" -> {
                if (mob.flight() == null || !mob.flight().airborne()) orders.jump(v[0] == null ? null : Orders.spot(v[0]));
                yield null;
            }
            case "rise" -> {
                if (mob.flight() == null) throw new Script.Mistake("it cannot fly: give it behavior.fly(...)");
                mob.flight().takeOff();
                yield null;
            }
            case "land" -> {
                if (mob.flight() != null && mob.flight().state() == Flight.State.AIR) mob.flight().land();
                yield null;
            }
            case "push" -> {
                orders.push(Orders.spot(v[0]).scale(0.05));
                yield null;
            }
            case "blows" -> {
                long since = mob.level().getGameTime() - Math.round(Script.number(v[0]) * 20);
                yield (double) blows.stream().filter(t -> t >= since).count();
            }
            case "clear" -> clears(v[1] == null ? mob.position() : Orders.spot(v[1]), Orders.spot(v[0]));
            case "let_go" -> mob.letGo(v[0] == null ? null : Orders.spot(v[0]), Math.clamp(Script.number(v[1]), 0, 32));
            case "teleport" -> {
                Vec3 at = Orders.spot(v[0]);
                if (!mob.level().hasChunkAt(BlockPos.containing(at)) || !free(at)) yield false;
                mob.getNavigation().stop();
                mob.teleportTo(at.x, at.y, at.z);
                mob.resetFallDistance();
                if (v[1] != null) {
                    Vec3 way = Orders.spot(v[1]).subtract(at), was = mob.getDeltaMovement();
                    float yaw = (float) Math.toDegrees(Math.atan2(-way.x, way.z));
                    mob.setYRot(yaw);
                    mob.turned();
                    mob.setDeltaMovement(Vec3.directionFromRotation(0, yaw).scale(was.horizontalDistance()).add(0, was.y, 0));       // as fast as it was, but ahead
                }
                yield true;
            }
            case "attack" -> {
                Attack a = attack(v[0]);
                if (a == null) yield false;
                a.start(mob);
                if (!a.running(mob)) yield false;
                orders.began(a);
                yield true;
            }
            case "call" -> {
                for (CarriedMob m : mob.level().getEntitiesOfClass(CarriedMob.class, mob.getBoundingBox().inflate(Math.clamp(Script.number(v[1]), 0, 128)), m -> m != mob && m.isAlive()
                        && m.definition().id().getNamespace().equals(mob.definition().id().getNamespace()))) {
                    for (Mind o : m.behaviors(Mind.class)) o.heard.put(Script.text(v[0]), new Heard(mob, mob.level().getGameTime()));
                }
                yield null;
            }
            case "note" -> {
                note = Script.text(v[0]);
                yield null;
            }
            default -> throw new Script.Mistake("this version of the runtime does not know me." + name + "()");
        };
    }

    @Override
    public void act(int which, Object who) {
        acts.get(which).run(mob, who instanceof Player p ? p : null);
    }

    private static Object aim(Object o) {
        return o instanceof LivingEntity ? o : Orders.spot(o);
    }

    /** An attack with this clip that may begin now, or null. */
    private Attack attack(Object clip) {
        boolean known = false;
        for (Attack a : mob.attacks()) {
            if (a.clip() == null || !a.clip().equals(clip)) continue;
            if (a.ready(mob)) return a;
            known = true;
        }
        if (!known) throw new Script.Mistake("it has no attack " + Script.what(clip));
        return null;
    }

    private List<LivingEntity> near(List<?> whom, double within) {
        if (whom.size() == 1 && "players".equals(whom.getFirst())) {        // there are few of those, so it can look as far as it likes
            return mob.level().players().stream().filter(p -> p.isAlive() && !p.isSpectator() && orders.gap(p) <= within)
                    .sorted(Comparator.comparingDouble(p -> p.distanceToSqr(mob))).limit(MOST_NEAR).map(p -> (LivingEntity) p).toList();
        }
        double far = Math.clamp(within, 0, 64);
        return mob.level().getEntitiesOfClass(LivingEntity.class, mob.getBoundingBox().inflate(far), e -> e != mob && e.isAlive() && !e.isSpectator() && is(e, whom) && orders.gap(e) <= far).stream()
                .sorted(Comparator.comparingDouble(e -> e.distanceToSqr(mob))).limit(MOST_NEAR).toList();
    }

    private boolean is(LivingEntity e, List<?> whom) {
        for (Object k : whom) {
            if (k instanceof Double i ? kinds.get((int) (double) i).has(e) : switch ((String) k) {
                case "any" -> true;
                case "players" -> e instanceof Player;
                case "own" -> e.getType() == mob.getType();
                case "monsters" -> e.getType().getCategory() == MobCategory.MONSTER;
                default -> !(e instanceof Player) && e.getType().getCategory().isFriendly() && e.getType().getCategory() != MobCategory.MISC;
            }) return true;
        }
        return false;
    }

    // ---- places ----

    private static Vec3 beside(Vec3 at, float yaw, double ahead, double right) {
        double r = Math.toRadians(yaw);
        return at.add(-Math.sin(r) * ahead - Math.cos(r) * right, 0, Math.cos(r) * ahead - Math.sin(r) * right);
    }

    private boolean clear(Vec3 from, Vec3 to) {
        return mob.level().clip(new ClipContext(from, to, ClipContext.Block.COLLIDER, ClipContext.Fluid.NONE, mob)).getType() == HitResult.Type.MISS;
    }

    /** Whether it can go from there to there in one straight line: with its wings when it flies, else with its body. */
    private boolean clears(Vec3 from, Vec3 to) {
        if (mob.flight() != null && mob.flight().airborne()) return mob.flight().fits(from, to);
        double far = from.distanceTo(to);
        for (double d = 0; d < far; d += 0.8) if (!free(from.lerp(to, d / far))) return false;
        return free(to);
    }

    private boolean free(Vec3 at) {
        double r = mob.getBbWidth() / 2 - 0.02;
        return mob.level().noCollision(mob, new AABB(at.x - r, at.y + 0.02, at.z - r, at.x + r, at.y + mob.getBbHeight(), at.z + r));
    }

    /** For who walks a place where it can stand; for who flies or swims any place is good. */
    private Vec3 standing(Vec3 at) {
        if (mob.flight() != null && mob.flight().airborne() || mob.swimming()) return at;
        Vec3 on = stand(at, 4);
        return on == null ? at : on;
    }

    private Vec3 stand(Vec3 at, int down) {
        if (!mob.level().hasChunkAt(BlockPos.containing(at))) return null;
        Vec3 best = null;
        for (int y = 3; y >= -down; y--) {
            BlockPos p = BlockPos.containing(at.x, at.y + 0.01 + y, at.z);
            var shape = mob.level().getBlockState(p.below()).getCollisionShape(mob.level(), p.below());
            if (shape.isEmpty()) continue;
            Vec3 on = new Vec3(at.x, p.getY() - 1 + shape.bounds().maxY, at.z);
            for (double up = 0; up < mob.getBbWidth() / 2 && !free(on); up++) on = on.add(0, 1, 0);        // on uneven land who is wide stands on the highest block below it
            if (!free(on) || best != null && Math.abs(on.y - at.y) >= Math.abs(best.y - at.y)) continue;
            best = on;
        }
        return best;
    }

    private Vec3 find(List<?> names, double within) {
        return once(names.toString(), () -> search(names, within));
    }

    private Vec3 search(List<?> names, double within) {
        int far = (int) Math.clamp(within, 1, 16), high = Math.min(far, 8);
        BlockPos here = mob.blockPosition(), best = null;
        List<Predicate<BlockPos>> any = names.stream().map(blocks::get).toList();
        for (BlockPos p : BlockPos.betweenClosed(here.offset(-far, -high, -far), here.offset(far, high, far))) {
            if (best != null && p.distSqr(here) >= best.distSqr(here) || p.distSqr(here) > far * far || !mob.level().hasChunkAt(p)) continue;
            for (Predicate<BlockPos> b : any) if (b.test(p)) best = p.immutable();
        }
        return best == null ? null : Vec3.atBottomCenterOf(best);
    }

    /** What it looks for among many blocks, once a second. */
    private Vec3 once(String what, java.util.function.Supplier<Vec3> look) {
        Found f = found.get(what);
        if (f == null || mob.tickCount - f.at >= 20) found.put(what, f = new Found(look.get(), mob.tickCount));
        return f.place;
    }

    /** Height at which the liquid at a place ends, or that of the place when it is dry. */
    private double surface(Vec3 at) {
        BlockPos.MutableBlockPos p = BlockPos.containing(at.x, at.y + 0.05, at.z).mutable();
        if (!mob.level().hasChunkAt(p) || mob.level().getFluidState(p).isEmpty()) return at.y;
        for (int i = 0; i < 64 && !mob.level().getFluidState(p.above()).isEmpty(); i++) p.move(0, 1, 0);
        return p.getY() + mob.level().getFluidState(p).getHeight(mob.level(), p);
    }

    /** The nearest place where it stands with dry feet. */
    private Vec3 shore(int far) {
        Vec3 from = mob.position(), best = null;
        double top = surface(from);
        BlockPos here = BlockPos.containing(from.x, top, from.z);
        for (BlockPos p : BlockPos.betweenClosed(here.offset(-far, -3, -far), here.offset(far, 4, far))) {
            Vec3 at = Vec3.atBottomCenterOf(p);
            double d = at.distanceToSqr(from.x, top, from.z);
            if (d > far * far || best != null && d >= best.distanceToSqr(from.x, top, from.z) || !mob.level().hasChunkAt(p)) continue;
            if (!mob.level().getFluidState(p).isEmpty() || !mob.level().getFluidState(p.below()).isEmpty() || mob.level().getBlockState(p.below()).getCollisionShape(mob.level(), p.below()).isEmpty() || !free(at)) continue;
            best = at;
        }
        return best;
    }

    /** The nearest of some places where they do not see its body. */
    private Vec3 cover(LivingEntity from, double within) {
        Vec3 best = null;
        for (int i = 0; i < 40; i++) {
            double a = mob.getRandom().nextDouble() * Math.PI * 2, r = 1 + mob.getRandom().nextDouble() * (within - 1);
            Vec3 at = stand(mob.position().add(Math.cos(a) * r, 0, Math.sin(a) * r), 4);
            if (at == null || best != null && at.distanceToSqr(mob.position()) >= best.distanceToSqr(mob.position())) continue;
            if (!clear(from.getEyePosition(), at.add(0, mob.getBbHeight() * 0.5, 0)) && !clear(from.getEyePosition(), at.add(0, mob.getBbHeight() * 0.95, 0))) best = at;
        }
        return best;
    }

    // ---- keeping it ----

    private static JsonElement json(Object v) {
        return switch (v) {
            case Boolean b -> new JsonPrimitive(b);
            case Double d -> new JsonPrimitive(d);
            case String s -> new JsonPrimitive(s);
            case Vec3 p -> json(List.of(p.x, p.y, p.z));
            case List<?> l -> {
                JsonArray out = new JsonArray();
                for (Object o : l) out.add(json(o));
                yield out;
            }
            case null, default -> JsonNull.INSTANCE;       // somebody: who that was is not known any more after loading
        };
    }

    @Override
    public void save(ValueOutput out) {
        JsonObject all = new JsonObject();
        memory.forEach((k, v) -> all.add(k, json(v)));
        if (born != null) all.add(".born", json(born));
        out.putString(key, all.toString());
    }

    @Override
    public void load(ValueInput in) {
        String s = in.getStringOr(key, "");
        if (s.isEmpty()) return;
        try {
            JsonObject all = JsonParser.parseString(s).getAsJsonObject();
            memory.replaceAll((k, v) -> all.has(k) ? Script.value(all.get(k)) : v);
            born = all.has(".born") ? Script.place(Script.value(all.get(".born"))) : null;
        } catch (RuntimeException e) {
            McForAll.LOGGER.warn("[MCForAll] Ignoring what a creature remembers: '{}'", s);
        }
        script.restart();
    }
}
