package mcforall.runtime;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import mcforall.runtime.behavior.Names;
import mcforall.runtime.fx.EffectDefinition;
import mcforall.runtime.fx.Effects;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.sounds.SoundEvent;
import net.minecraft.sounds.SoundSource;
import net.minecraft.world.effect.MobEffect;
import net.minecraft.world.effect.MobEffectInstance;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntitySpawnReason;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.Mob;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.entity.projectile.Projectile;
import net.minecraft.world.level.ClipContext;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.HitResult;
import net.minecraft.world.phys.Vec3;

import java.util.ArrayList;
import java.util.List;
import java.util.Set;

/**
 * Something that somebody does at one moment, made of whatever was asked for: an effect, a blow on one or on everyone around, a push, a thing that is thrown or called, a jump
 * through space. A player does it with an item (item.on in Python), a creature in an attack (behavior.at), with the same words.
 */
public record Deed(Identifier effect, String at, Identifier ray, SoundEvent sound, float damage, float heal, float burn, List<Inflict> inflict, double push, double lift, Identifier toss, double speed,
                   double spread, Identifier summon, int count, int most, boolean teleport, String run, double radius) {
    private static final int AROUND = 32;
    private static final Vec3 UP = new Vec3(0, 1, 0);
    private static final double RAY = 0.8, RAY_SPEED = 60;          // blocks between its effects, as in the checker, and blocks per second

    /** A status effect of a mod or of the game. {@code ticks}: 0 takes it away. {@code level}: 1 is the lowest. */
    public record Inflict(Identifier id, int ticks, int level) {
        public static List<Inflict> of(JsonObject o) {
            List<Inflict> all = new ArrayList<>();
            if (o.has("inflict")) for (JsonElement e : o.getAsJsonArray("inflict")) {
                JsonArray a = e.getAsJsonArray();
                all.add(new Inflict(Identifier.parse(a.get(0).getAsString()), Math.round(a.get(1).getAsFloat() * 20), a.get(2).getAsInt()));
            }
            return List.copyOf(all);
        }

        public void on(LivingEntity e, LivingEntity by) {
            Statuses.Kind own = Statuses.kind(id);
            if (own != null) {
                Statuses.give(e, own, ticks, level);
                return;
            }
            MobEffect effect = Names.value(BuiltInRegistries.MOB_EFFECT, id, "effect");
            if (effect == null) return;
            if (ticks <= 0) e.removeEffect(BuiltInRegistries.MOB_EFFECT.wrapAsHolder(effect));
            else e.addEffect(new MobEffectInstance(BuiltInRegistries.MOB_EFFECT.wrapAsHolder(effect), ticks, level - 1), by);
        }
    }

    /** What it is about: a place, the way it goes, and who is there, or null. {@code place}: the name of the locator of {@code who} that it is, or null. */
    public record Aim(Vec3 at, Vec3 way, LivingEntity who, String place) {
        public Aim(Vec3 at, Vec3 way, LivingEntity who) {
            this(at, way, who, null);
        }
    }

    /** Whom a deed with a radius reaches. {@code from}: everyone along the line from there to its place, or null for around its place. {@code cover}: not who is behind a block. {@code way,
     * degrees}: only who is that way, within half so many degrees to each side; 0 is all around. {@code least}: a ring that runs out over the ground, which is that far now: not who is nearer, and not
     * who is above it. Below 0 is no ring. */
    public record Reach(Vec3 from, boolean cover, Vec3 way, double degrees, double least) {
        private static final double HIGH = 0.4, STEEP = 5;     // blocks off the ground that are enough to jump over it, and how far up and down a hill it goes

        private boolean has(ServerLevel level, LivingEntity e, Vec3 middle, double radius) {
            Vec3 to = e.position().subtract(middle).multiply(1, 0, 1);
            if (degrees > 0 && to.length() > 0.5 && way != null) {
                Vec3 flat = way.multiply(1, 0, 1).normalize();
                if (to.normalize().dot(flat) < Math.cos(Math.toRadians(degrees / 2))) return false;
            }
            if (least < 0) return true;
            double far = to.length(), wide = e.getBbWidth() / 2;
            if (far + wide < least || far - wide > radius || Math.abs(e.getY() - middle.y) > STEEP) return false;
            BlockHitResult floor = level.clip(new ClipContext(e.position().add(0, 0.1, 0), e.position().add(0, -HIGH, 0), ClipContext.Block.COLLIDER, ClipContext.Fluid.NONE, e));
            return floor.getType() == HitResult.Type.BLOCK;
        }
    }

    public static Deed of(JsonObject o) {
        return new Deed(id(o, "effect"), text(o, "at"), id(o, "ray"), Life.sound(o.get("sound")), (float) number(o, "damage"), (float) number(o, "heal"), (float) number(o, "burn"), Inflict.of(o),
                number(o, "push") / 20, number(o, "lift") / 20, id(o, "throw"), number(o, "speed") / 20, number(o, "spread"), id(o, "summon"), (int) number(o, "count"), (int) number(o, "most"),
                o.get("teleport").getAsBoolean(), text(o, "run"), number(o, "radius"));
    }

    /** The same, but weaker. */
    Deed times(float share) {
        return new Deed(effect, at, ray, sound, damage * share, heal * share, burn * share, inflict, push * share, lift * share, toss, speed * share, spread, summon, count, most, teleport, run, radius * share);
    }

    /** The same, but nobody feels it. */
    public Deed harmless() {
        return new Deed(effect, at, ray, sound, 0, 0, 0, List.of(), 0, 0, toss, speed, spread, summon, count, most, teleport, run, radius);
    }

    /** The same where there is no ground to do it on: nothing shows there, and only who is on the way feels it. */
    public Deed nowhere() {
        return new Deed("spot".equals(at) ? null : effect, at, ray, sound, damage, heal, burn, inflict, push, lift, toss, speed, spread, null, count, most, false, null, radius);
    }

    /** What it does to those whom it reaches, and nothing else, with another radius. */
    public Deed ring(double radius) {
        return new Deed(null, at, null, null, damage, heal, burn, inflict, push, lift, null, speed, spread, null, count, most, false, null, radius);
    }

    /** What a status effect does at a higher level. */
    Deed level(int n) {
        return new Deed(effect, at, ray, sound, damage * n, heal * n, burn, inflict, push, lift, toss, speed, spread, summon, count, most, teleport, run, radius);
    }

    public static String text(JsonObject o, String key) {
        return !o.has(key) || o.get(key).isJsonNull() ? null : o.get(key).getAsString();
    }

    public static Identifier id(JsonObject o, String key) {
        String s = text(o, key);
        return s == null ? null : Identifier.parse(s);
    }

    public static double number(JsonObject o, String key) {
        double v = o.get(key).getAsDouble();
        if (!Double.isFinite(v)) throw new IllegalArgumentException(key + " is not a number");
        return v;
    }

    /** The first creature or block that somebody looks at, or null. */
    public static Aim look(LivingEntity by, double reach) {
        Vec3 from = by.getEyePosition(), look = by.getLookAngle(), to = from.add(look.scale(reach));
        BlockHitResult wall = by.level().clip(new ClipContext(from, to, ClipContext.Block.COLLIDER, ClipContext.Fluid.NONE, by));
        if (wall.getType() == HitResult.Type.BLOCK) to = wall.getLocation();
        LivingEntity who = null;
        double nearest = Double.MAX_VALUE;
        Vec3 at = to;
        for (Entity e : by.level().getEntities(by, new AABB(from, to).inflate(1), e -> e.isPickable() && !e.isSpectator() && e != by.getVehicle())) {
            LivingEntity body = e instanceof LivingEntity l ? l : e instanceof BodyPart part ? part.parent : null;
            if (body == null || !body.isAlive() || body == by.getVehicle()) continue;
            Vec3 hit = e.getBoundingBox().inflate(0.25).contains(from) ? from : e.getBoundingBox().inflate(0.25).clip(from, to).orElse(null);
            if (hit == null || hit.distanceToSqr(from) >= nearest) continue;
            nearest = hit.distanceToSqr(from);
            who = body;
            at = hit;
        }
        if (who == null && wall.getType() != HitResult.Type.BLOCK) return null;
        return new Aim(at, who != null ? look : Vec3.atLowerCornerOf(wall.getDirection().getUnitVec3i()), who);
    }

    /** Whether it does something to those whom it reaches, and not only to the world. */
    public boolean touches() {
        return damage > 0 || heal > 0 || burn > 0 || push != 0 || lift != 0 || !inflict.isEmpty();
    }

    /** All of it. {@code doer}: null for a block. {@code aim}: what it is for, which may be the doer itself. {@code hand}: where things and rays leave from, and which way it looks.
     * {@code done}: see touch. */
    public void run(LivingEntity doer, ServerLevel level, Aim aim, Aim hand, Set<LivingEntity> done) {
        run(doer, level, aim, hand, done, null);
    }

    /** {@code reach}: whom it touches, or null for everyone around its place. */
    public void run(LivingEntity doer, ServerLevel level, Aim aim, Aim hand, Set<LivingEntity> done, Reach reach) {
        Vec3 at = aim.at(), look = hand.way();
        LivingEntity who = aim.who();
        boolean self = who != null && who == doer;
        if (effect != null) {
            switch (this.at) {
                case "feet" -> Effects.play(level, effect, who == null ? at : who.position().add(0, 0.05, 0), UP, 1f, doer);
                case "spot" -> {
                    // A rule does it at a player, and nobody else is it about: it goes along with them
                    LivingEntity on = doer == null && hand.who() != null && at.equals(hand.who().getBoundingBox().getCenter()) ? hand.who() : null;
                    EffectDefinition d = on == null ? null : Effects.get(effect);
                    if (d == null) Effects.play(level, effect, at, aim.way(), 1f, doer);
                    else Effects.play(level, d, at, aim.way(), 0, 1f, null, null, on, d.length());
                }
                default -> {
                    EffectDefinition d = hand.place() == null ? null : Effects.get(effect);
                    if (d != null) Effects.out(level, d, hand.at(), look, null, doer, hand.place());
                    else Effects.play(level, effect, hand.at(), look, 1f, doer);
                }
            }
        }
        if (ray != null) ray(doer, level, hand, at);
        if (sound != null) {
            mcforall.runtime.fx.Sounds.play(level, sound, at, doer == null ? SoundSource.BLOCKS : doer instanceof Player ? SoundSource.PLAYERS : SoundSource.HOSTILE, 1f, 0.95f + level.getRandom().nextFloat() * 0.1f, p -> true);
        }
        if (touches()) touch(doer, level, aim, look, done, reach);
        for (int i = 0; toss != null && i < count; i++) toss(doer, level, hand, self ? null : aim);
        if (summon != null) call(doer, level, self ? doer.position().add(new Vec3(look.x, 0, look.z).normalize().scale(doer.getBbWidth() / 2 + 1.7)) : at);
        if (teleport) go(doer, level, aim, look);
        if (run != null) command(doer, level, aim);
    }

    /** Its command alone. Whether it did something: a condition that does not hold, a creature that does not fit or a block that is there already is nothing.
     * A function without return gives no answer, just as a condition that does not hold, so what ends in one counts as done. */
    boolean command(LivingEntity doer, ServerLevel level, Aim aim) {
        LivingEntity who = aim.who();
        int[] said = {0, 0};
        if (doer instanceof CarriedMob m) m.looks();
        level.getServer().getCommands().performPrefixedCommand(level.getServer().createCommandSourceStack().withEntity(doer != null ? doer : who).withLevel(level)
                .withPosition(who != null && who == doer ? doer.position() : aim.at()).withRotation(doer == null ? net.minecraft.world.phys.Vec2.ZERO : doer.getRotationVector()).withSuppressedOutput()
                .withCallback((ok, n) -> said[ok ? 1 : 0]++), run);
        if (doer instanceof CarriedMob m) m.turned();
        return said[1] > 0 || said[0] == 0 && (!run.startsWith("execute ") || run.contains(" run function "));
    }

    /** Whether a command is all of it. */
    boolean commands() {
        return run != null && effect == null && ray == null && sound == null && !touches() && toss == null && summon == null && !teleport;
    }

    /** The same without its command. */
    Deed quiet() {
        return new Deed(effect, at, ray, sound, damage, heal, burn, inflict, push, lift, toss, speed, spread, summon, count, most, teleport, null, radius);
    }

    /** What it does to whom it is for, or to everyone around that place. {@code done}: who had it already and is left out, or null. */
    public void touch(LivingEntity doer, ServerLevel level, Aim aim, Vec3 look, Set<LivingEntity> done, Reach reach) {
        Vec3 middle = aim.at(), from = reach == null || reach.from() == null ? middle : reach.from();
        List<LivingEntity> to = radius <= 0 ? aim.who() == null ? List.of() : List.of(aim.who())
                : level.getEntitiesOfClass(LivingEntity.class, new AABB(from, middle).inflate(radius),
                        e -> e != doer && e.isAlive() && !e.isSpectator() && !(e instanceof CarriedMob m && m.definition().scenery())
                                && (from != middle ? along(e.getBoundingBox(), from, middle) : reach != null && reach.least() >= 0 || e.getBoundingBox().distanceToSqr(middle) <= radius * radius)
                                && (reach == null || reach.has(level, e, middle, radius))
                                && (reach == null || !reach.cover() || seen(level, doer, from == middle ? middle.add(0, 0.3, 0) : nearest(e.getBoundingBox().getCenter(), from, middle), e)));
        for (LivingEntity e : to) if (done == null || done.add(e)) touch(doer, level, e, look);
    }

    /** Whether a box is that near to a line. */
    private boolean along(AABB box, Vec3 from, Vec3 to) {
        AABB wide = box.inflate(radius);
        if (!wide.contains(from) && !wide.contains(to) && wide.clip(from, to).isEmpty()) return false;
        double steps = Math.ceil(from.distanceTo(to) / 0.25);                     // the corners of the wide box are further away than that
        for (int i = 0; i <= steps; i++) if (box.distanceToSqr(from.lerp(to, i / Math.max(1, steps))) <= radius * radius) return true;
        return false;
    }

    private static Vec3 nearest(Vec3 p, Vec3 from, Vec3 to) {
        Vec3 way = to.subtract(from);
        return from.add(way.scale(Math.clamp(p.subtract(from).dot(way) / Math.max(1e-6, way.lengthSqr()), 0, 1)));
    }

    /** Whether no block is between a place and the feet, the middle or the head of somebody. */
    private static boolean seen(ServerLevel level, LivingEntity doer, Vec3 from, LivingEntity e) {
        for (double high : new double[]{0.1, 0.5, 0.95}) {
            Vec3 to = e.position().add(0, e.getBbHeight() * high, 0);
            if (level.clip(new ClipContext(from, to, ClipContext.Block.COLLIDER, ClipContext.Fluid.NONE, doer == null ? e : doer)).getType() == HitResult.Type.MISS) return true;
        }
        return false;
    }

    private void touch(LivingEntity doer, ServerLevel level, LivingEntity e, Vec3 look) {
        boolean self = e == doer;
        if (heal > 0 && (self || doer == null || doer instanceof Player || kin(doer, e))) e.heal(heal);
        if (!self && spares(doer, e)) return;
        if (damage > 0) e.hurtServer(level, doer == null ? level.damageSources().magic() : doer instanceof Player ? level.damageSources().indirectMagic(doer, doer) : level.damageSources().mobAttack(doer), damage);
        if (burn > 0) e.igniteForSeconds(burn);
        for (Inflict i : inflict) i.on(e, doer);
        if (push == 0 && lift == 0) return;
        Vec3 flat = look.multiply(1, 0, 1), way = doer == null ? flat : e.position().subtract(doer.position()).multiply(1, 0, 1);
        way = self ? doer instanceof Player ? look : flat : way.lengthSqr() < 1e-4 ? flat : way.normalize();
        if (self) e.resetFallDistance();
        e.push(way.x * push, way.y * push + lift, way.z * push);
        e.hurtMarked = true;                               // tell its client, or nothing happens to a player
    }

    /** Whether it does nobody harm: a friend, a rider, somebody of its own kind that it is not fighting. */
    public static boolean spares(LivingEntity doer, LivingEntity e) {
        if (doer instanceof CarriedMob m) return m.rides(e) || m.trusts(e) || kin(m, e) && m.getTarget() != e;
        if (!(doer instanceof Player p)) return false;
        return e instanceof CarriedMob m ? m.trusts(p) : e instanceof Player other && !p.canHarmPlayer(other);
    }

    /** Creatures of the same mod belong together, unless one of them is somebody's. */
    private static boolean kin(LivingEntity a, LivingEntity b) {
        return a instanceof CarriedMob x && b instanceof CarriedMob y && java.util.Objects.equals(x.owner(), y.owner()) && x.definition().id().getNamespace().equals(y.definition().id().getNamespace());
    }

    /** What was made to go from one place to another does so at once. Of anything else a row, one after the other: it seems to fly. */
    private void ray(LivingEntity doer, ServerLevel level, Aim hand, Vec3 to) {
        EffectDefinition d = Effects.get(ray);
        Vec3 from = hand.at();
        if (d != null && d.reach() > 0) {                  // it is a line by itself
            if (hand.place() != null) Effects.out(level, d, from, hand.way(), to, doer, hand.place());
            else Effects.aim(level, d, from, to, 1f, doer, null);
            return;
        }
        Vec3 way = to.subtract(from);
        double far = way.length();
        for (double at = 0; at < far; at += RAY) {
            Vec3 spot = from.add(way.scale(at / far));
            Effects.later(level, (float) (at / RAY_SPEED), () -> Effects.play(level, ray, spot, way, 1f, doer));
        }
    }

    /** Something flies out of the hand, to a place or, without one, straight ahead. */
    private void toss(LivingEntity doer, ServerLevel level, Aim hand, Aim to) {
        boolean itself = toss.equals(OwnItems.ITSELF);
        EntityType<?> type = Names.value(BuiltInRegistries.ENTITY_TYPE, itself ? Identifier.withDefaultNamespace("snowball") : toss, "entity");
        Entity e = type == null ? null : type.create(level, EntitySpawnReason.TRIGGERED);
        if (e == null) return;
        mcforall.runtime.behavior.Body body = e instanceof CarriedMob m ? m.body() : null;
        Vec3 v = hand.way().normalize().scale(speed);
        if (to != null) {
            Vec3 middle = to.who() == null ? to.at() : to.who().getBoundingBox().getCenter();
            v = arc(hand.at(), middle, to.who() == null ? Vec3.ZERO : to.who().getKnownMovement().multiply(1, 0, 1), speed, body != null ? body.gravity() : e.getGravity());
        }
        double off = Math.toRadians(spread) * v.length();
        if (off > 0) v = v.add((doer.getRandom().nextDouble() * 2 - 1) * off, (doer.getRandom().nextDouble() * 2 - 1) * off, (doer.getRandom().nextDouble() * 2 - 1) * off);
        e.snapTo(hand.at().x, hand.at().y - e.getBbHeight() / 2, hand.at().z, doer.getYRot(), doer.getXRot());
        if (e instanceof Projectile shot) shot.setOwner(doer);
        OwnItems.flies(e, itself);
        if (body != null) body.thrownBy(doer);
        e.setDeltaMovement(v);
        level.addFreshEntity(e);
    }

    /** The low arc that ends at a place, a little ahead of who walks there. Out of reach it throws as hard as it takes. In blocks per tick. */
    public static Vec3 arc(Vec3 from, Vec3 to, Vec3 walks, double speed, double g) {
        Vec3 aim = to, v = Vec3.ZERO;
        for (int i = 0; i < 2; i++) {
            Vec3 way = aim.subtract(from);
            double d = Math.max(0.1, way.horizontalDistance()), h = way.y, s = speed;
            double needed = Math.sqrt(g * (h + Math.sqrt(h * h + d * d)));
            if (s < needed * 1.02) s = needed * 1.02;
            double root = Math.sqrt(Math.max(0, s * s * s * s - g * (g * d * d + 2 * h * s * s)));
            double angle = g < 1e-6 ? Math.atan2(h, d) : Math.atan2(s * s - root, g * d);
            double flat = s * Math.cos(angle);
            v = new Vec3(way.x / d * flat, s * Math.sin(angle), way.z / d * flat);
            aim = to.add(walks.scale(Math.min(d / Math.max(flat, 1e-3), 30) * 0.7));
        }
        return v;
    }

    private void call(LivingEntity doer, ServerLevel level, Vec3 at) {
        EntityType<?> type = Names.value(BuiltInRegistries.ENTITY_TYPE, summon, "entity");
        if (type == null) return;
        int there = level.getEntities(type, new AABB(at, at).inflate(AROUND), Entity::isAlive).size();
        for (int i = 0; i < Math.min(count, most - there); i++) {
            Entity e = type.create(level, EntitySpawnReason.MOB_SUMMONED);
            if (e == null) return;
            double turn = i * 2.4, far = i == 0 ? 0 : 0.6 * Math.sqrt(i) + e.getBbWidth() / 2;
            e.snapTo(at.x + Math.cos(turn) * far, at.y + 0.05, at.z + Math.sin(turn) * far, doer == null ? level.getRandom().nextFloat() * 360 : doer.getYRot() + (doer instanceof Player ? 180 : 0), 0);
            if (doer != null && !level.noCollision(e)) e.snapTo(doer.getX(), doer.getY() + 0.1, doer.getZ(), e.getYRot(), 0);
            if (doer != null && e instanceof CarriedMob m) {
                if (doer instanceof CarriedMob by) m.owner(by.owner());
                else if (m.definition().has("mcforall:tame") || m.definition().has("mcforall:ride")) m.owner(doer.getUUID());
            }
            level.addFreshEntity(e);
            if (doer instanceof Mob by && e instanceof Mob m && by.getTarget() != null) m.setTarget(by.getTarget());      // they fight along
        }
    }

    /** Through space, to a place where it fits: in front of a block, and beside a creature, behind it when there is room. */
    private static void go(LivingEntity doer, ServerLevel level, Aim aim, Vec3 look) {
        LivingEntity who = aim.who();
        List<Vec3> spots = new ArrayList<>();
        if (doer instanceof ServerPlayer) {
            spots.add(who != null ? aim.at().subtract(look.scale(1.2)) : aim.at().add(aim.way().scale(0.35)).add(0, aim.way().y < 0 ? -doer.getBbHeight() : 0, 0));
        } else if (who == null) {
            spots.add(aim.at().add(0, 0.05, 0));
        } else {
            Vec3 on = look.multiply(1, 0, 1).normalize().scale((who.getBbWidth() + doer.getBbWidth()) / 2 + 0.8);
            for (Vec3 off : List.of(on, on.scale(-1), new Vec3(on.z, 0, -on.x), new Vec3(-on.z, 0, on.x))) spots.add(who.position().add(off).add(0, 0.05, 0));
        }
        for (Vec3 spot : spots) {
            if (!level.noCollision(doer, doer.getBoundingBox().move(spot.subtract(doer.position())))) continue;
            doer.teleportTo(spot.x, spot.y, spot.z);
            doer.resetFallDistance();
            return;
        }
    }
}
