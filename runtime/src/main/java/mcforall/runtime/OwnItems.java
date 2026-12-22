package mcforall.runtime;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.mojang.serialization.JsonOps;
import mcforall.runtime.behavior.Names;
import mcforall.runtime.fx.Effects;
import net.fabricmc.fabric.api.entity.event.v1.ServerLivingEntityEvents;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;
import net.fabricmc.fabric.api.event.player.UseItemCallback;
import net.fabricmc.loader.api.FabricLoader;
import net.fabricmc.loader.api.ModContainer;
import net.minecraft.core.HolderLookup;
import net.minecraft.core.component.DataComponents;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.sounds.SoundEvent;
import net.minecraft.sounds.SoundSource;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.effect.MobEffect;
import net.minecraft.world.effect.MobEffectInstance;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntitySpawnReason;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.EquipmentSlot;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.entity.projectile.Projectile;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.component.CustomData;
import net.minecraft.world.level.ClipContext;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.HitResult;
import net.minecraft.world.phys.Vec3;

import java.io.IOException;
import java.io.Reader;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.stream.Stream;

/**
 * Items of the installed MCForAll mods. On the network and in chests each is an item of the game without a use of its own, with components that make it
 * ours and a note that says which one. What they do happens on the server, so it is the same for every client and for Bedrock players.
 */
public final class OwnItems {
    public static final int FORMAT = 1;
    private static final String NOTE = "mcforall_item";
    private static final int AROUND = 32;
    private static final Vec3 UP = new Vec3(0, 1, 0);
    private static final double RAY = 0.8, RAY_SPEED = 60;          // blocks between its effects, as in the checker, and blocks per second
    private static final Map<Identifier, Kind> ALL = new LinkedHashMap<>();
    /** When something of a player's item can happen again, in ticks of the game. */
    private static final Map<String, Long> READY = new HashMap<>();
    private static boolean busy;                       // what a hit does may hurt again, and that is not another hit

    private OwnItems() {}

    /** {@code stack}: one of them as the game writes it. {@code food}: points, or 0. {@code full}: points of saturation. */
    public record Kind(Identifier id, String title, JsonObject stack, boolean tool, int lasts, int most, int food, float full, boolean always, List<Act> does) {}

    private record Inflict(MobEffect effect, int ticks, int level) {}

    /** One thing that it does. See item.on in Python for the words. */
    public record Act(int index, String event, boolean aim, Identifier effect, String at, Identifier ray, SoundEvent sound, float damage, float heal, float burn, List<Inflict> inflict, double push, double lift,
                      Identifier toss, double speed, Identifier summon, int count, int most, boolean teleport, String run, double reach, double radius, double spread, int cooldown,
                      int every, double chance, int cost) {}

    /** What an act is about: a place, the way it goes, and who is there, or null. */
    private record Aim(Vec3 at, Vec3 way, LivingEntity who) {}

    public static Map<Identifier, Kind> all() {
        return Collections.unmodifiableMap(ALL);
    }

    /** Which of ours this is, or null. */
    public static Kind kind(ItemStack stack) {
        CustomData data = ALL.isEmpty() ? null : stack.get(DataComponents.CUSTOM_DATA);
        if (data == null) return null;
        CompoundTag in = data.copyTag();
        String id = in.getStringOr(NOTE, "");
        return id.isEmpty() ? null : ALL.get(Identifier.parse(id));
    }

    /** So many of them, or an empty stack when there is no such item. */
    public static ItemStack stack(Identifier id, int count, HolderLookup.Provider registries) {
        Kind k = ALL.get(id);
        if (k == null) return ItemStack.EMPTY;
        ItemStack out = ItemStack.CODEC.parse(registries.createSerializationContext(JsonOps.INSTANCE), k.stack())
                .getOrThrow(e -> new IllegalStateException("[MCForAll] item " + id + ": " + e));
        out.setCount(Math.min(count, out.getMaxStackSize()));
        return out;
    }

    static void load() {
        for (ModContainer mod : FabricLoader.getInstance().getAllMods()) {
            Path dir = mod.findPath("mcforall/items").orElse(null);
            if (dir == null) continue;
            try (Stream<Path> files = Files.list(dir)) {
                for (Path file : files.filter(f -> f.toString().endsWith(".json")).sorted().toList()) {
                    try (Reader in = Files.newBufferedReader(file)) {
                        Kind k = parse(JsonParser.parseReader(in).getAsJsonObject());
                        ALL.put(k.id(), k);
                    } catch (RuntimeException e) {
                        throw new IllegalStateException("[MCForAll] " + mod.getMetadata().getId() + ": " + file + ": " + e.getMessage(), e);
                    }
                }
            } catch (IOException e) {
                throw new IllegalStateException("[MCForAll] cannot read the items of " + mod.getMetadata().getId(), e);
            }
        }
    }

    static Kind parse(JsonObject o) {
        int format = o.get("format").getAsInt();
        if (format != FORMAT) throw new IllegalArgumentException("format " + format + ", but this runtime reads " + FORMAT + ": build the mod and the runtime with the same version of MCForAll");
        List<Act> does = new ArrayList<>();
        for (JsonElement e : o.getAsJsonArray("does")) does.add(act(does.size(), e.getAsJsonObject()));
        JsonArray food = o.get("food").isJsonNull() ? null : o.getAsJsonArray("food");
        return new Kind(Identifier.parse(o.get("id").getAsString()), o.get("title").getAsString(), o.getAsJsonObject("stack"), o.get("tool").getAsBoolean(), o.get("lasts").getAsInt(),
                o.get("most").getAsInt(), food == null ? 0 : food.get(0).getAsInt(), food == null ? 0 : food.get(1).getAsFloat(), food != null && food.get(2).getAsBoolean(), List.copyOf(does));
    }

    private static Act act(int index, JsonObject o) {
        List<Inflict> inflict = new ArrayList<>();
        for (JsonElement e : o.getAsJsonArray("inflict")) {
            JsonArray a = e.getAsJsonArray();
            inflict.add(new Inflict(Names.value(BuiltInRegistries.MOB_EFFECT, Identifier.parse(a.get(0).getAsString()), "effect"), Math.round(a.get(1).getAsFloat() * 20), a.get(2).getAsInt() - 1));
        }
        return new Act(index, text(o, "event"), "aim".equals(text(o, "to")), id(o, "effect"), text(o, "at"), id(o, "ray"), Life.sound(o.get("sound")), (float) number(o, "damage"), (float) number(o, "heal"),
                (float) number(o, "burn"), List.copyOf(inflict), number(o, "push") / 20, number(o, "lift") / 20, id(o, "throw"), number(o, "speed") / 20, id(o, "summon"),
                (int) number(o, "count"), (int) number(o, "most"), o.get("teleport").getAsBoolean(), text(o, "run"), number(o, "reach"), number(o, "radius"), number(o, "spread"),
                ticks(o, "cooldown"), Math.max(1, ticks(o, "every")), number(o, "chance"), o.get("cost").isJsonNull() ? -1 : o.get("cost").getAsInt());
    }

    private static String text(JsonObject o, String key) {
        return o.get(key).isJsonNull() ? null : o.get(key).getAsString();
    }

    private static Identifier id(JsonObject o, String key) {
        String s = text(o, key);
        return s == null ? null : Identifier.parse(s);
    }

    private static double number(JsonObject o, String key) {
        double v = o.get(key).getAsDouble();
        if (!Double.isFinite(v)) throw new IllegalArgumentException(key + " is not a number");
        return v;
    }

    private static int ticks(JsonObject o, String key) {
        return (int) Math.round(number(o, key) * 20);
    }

    static void register() {
        load();
        if (ALL.isEmpty()) return;
        //? if >=1.21.3
        UseItemCallback.EVENT.register((player, level, hand) -> used(player, hand) ? InteractionResult.SUCCESS : InteractionResult.PASS);
        //? else
        //~ UseItemCallback.EVENT.register((player, level, hand) -> used(player, hand)
        //~         ? net.minecraft.world.InteractionResultHolder.success(player.getItemInHand(hand)) : net.minecraft.world.InteractionResultHolder.pass(player.getItemInHand(hand)));
        //? end
        ServerLivingEntityEvents.AFTER_DAMAGE.register((victim, source, before, taken, blocked) -> {
            if (!blocked) hit(victim, source);
        });
        ServerLivingEntityEvents.AFTER_DEATH.register(OwnItems::hit);
        if (ALL.values().stream().anyMatch(k -> k.does().stream().anyMatch(a -> a.event().equals("held")))) ServerTickEvents.END_SERVER_TICK.register(server -> server.getPlayerList().getPlayers().forEach(OwnItems::held));
        ServerLifecycleEvents.SERVER_STOPPED.register(server -> READY.clear());
    }

    /** Whether something comes of it. What can be eaten goes on to the game as well. */
    private static boolean used(Player player, InteractionHand hand) {
        ItemStack stack = player.getItemInHand(hand);
        Kind k = kind(stack);
        if (k == null || player.isSpectator() || k.does().stream().noneMatch(a -> a.event().equals("used"))) return false;
        if (player instanceof ServerPlayer p) all(p, stack, k, "used", null, hand);
        return k.food() == 0;
    }

    private static void hit(LivingEntity victim, DamageSource source) {
        if (busy || !(source.getDirectEntity() instanceof ServerPlayer p) || source.getEntity() != p) return;
        ItemStack stack = p.getMainHandItem();
        Kind k = kind(stack);
        if (k == null) return;
        boolean acts = all(p, stack, k, "hit", victim, InteractionHand.MAIN_HAND);
        if (!acts && k.lasts() > 0) stack.hurtAndBreak(1, p, EquipmentSlot.MAINHAND);        // a blow wears it down as well
    }

    /** The game calls this when somebody has eaten it. */
    public static void eaten(ItemStack stack, LivingEntity who) {
        Kind k = who instanceof ServerPlayer ? kind(stack) : null;
        if (k != null) all((ServerPlayer) who, stack, k, "eaten", null, who.getUsedItemHand());
    }

    private static void held(ServerPlayer p) {
        for (InteractionHand hand : InteractionHand.values()) {
            ItemStack stack = p.getItemInHand(hand);
            Kind k = p.isSpectator() || !p.isAlive() ? null : kind(stack);
            if (k == null) continue;
            for (Act a : k.does()) if (a.event().equals("held") && p.tickCount % a.every() == 0) go(p, stack, k, a, null, hand);
        }
    }

    private static boolean all(ServerPlayer p, ItemStack stack, Kind k, String event, LivingEntity victim, InteractionHand hand) {
        boolean any = false;
        for (Act a : k.does()) if (a.event().equals(event) && !stack.isEmpty()) any |= go(p, stack, k, a, victim, hand);
        return any;
    }

    private static boolean go(ServerPlayer p, ItemStack stack, Kind k, Act a, LivingEntity victim, InteractionHand hand) {
        ServerLevel level = (ServerLevel) p.level();
        String key = p.getUUID() + " " + k.id() + " " + a.index();
        long now = level.getGameTime();
        if (a.cooldown() > 0 && READY.getOrDefault(key, Long.MIN_VALUE) > now) return false;
        Aim aim = !a.aim() ? hand(p, hand) : victim != null ? new Aim(victim.getBoundingBox().getCenter(), p.getLookAngle(), victim) : aim(p, a.reach());
        if (aim == null) return false;
        if (a.cooldown() > 0) {
            READY.put(key, now + a.cooldown());
            p.getCooldowns().addCooldown(stack, a.cooldown());
        }
        if (a.chance() < 1 && p.getRandom().nextDouble() >= a.chance()) return false;
        boolean was = busy;
        busy = true;
        try {
            run(p, level, a, aim, hand);
        } finally {
            busy = was;
        }
        int cost = a.cost() >= 0 ? a.cost() : k.lasts() > 0 ? 1 : 0;
        if (cost > 0 && k.lasts() > 0) stack.hurtAndBreak(cost, p, hand == InteractionHand.MAIN_HAND ? EquipmentSlot.MAINHAND : EquipmentSlot.OFFHAND);
        else if (cost > 0) stack.consume(cost, p);
        return true;
    }

    /** The hand that holds it, and where the player looks. */
    private static Aim hand(Player p, InteractionHand hand) {
        Vec3 look = p.getLookAngle();
        double yaw = Math.toRadians(p.getYRot());
        boolean right = (hand == InteractionHand.MAIN_HAND) == (p.getMainArm() == net.minecraft.world.entity.HumanoidArm.RIGHT);
        double side = right ? -0.35 : 0.35;
        return new Aim(p.getEyePosition().add(look.scale(1.1)).add(Math.cos(yaw) * side, -0.35, Math.sin(yaw) * side), look, p);
    }

    /** The first creature or block that the player looks at, or null. */
    private static Aim aim(Player p, double reach) {
        Vec3 from = p.getEyePosition(), look = p.getLookAngle(), to = from.add(look.scale(reach));
        BlockHitResult wall = p.level().clip(new ClipContext(from, to, ClipContext.Block.COLLIDER, ClipContext.Fluid.NONE, p));
        if (wall.getType() == HitResult.Type.BLOCK) to = wall.getLocation();
        LivingEntity who = null;
        double nearest = Double.MAX_VALUE;
        Vec3 at = to;
        for (Entity e : p.level().getEntities(p, new AABB(from, to).inflate(1), e -> e.isPickable() && !e.isSpectator() && e != p.getVehicle())) {
            LivingEntity body = e instanceof LivingEntity l ? l : e instanceof BodyPart part ? part.parent : null;
            Vec3 hit = body == null || !body.isAlive() ? null : e.getBoundingBox().inflate(0.25).contains(from) ? from : e.getBoundingBox().inflate(0.25).clip(from, to).orElse(null);
            if (hit == null || hit.distanceToSqr(from) >= nearest) continue;
            nearest = hit.distanceToSqr(from);
            who = body;
            at = hit;
        }
        if (who == null && wall.getType() != HitResult.Type.BLOCK) return null;
        return new Aim(at, who != null ? look : Vec3.atLowerCornerOf(wall.getDirection().getUnitVec3i()), who);
    }

    private static void run(ServerPlayer p, ServerLevel level, Act a, Aim aim, InteractionHand hand) {
        Vec3 at = aim.at(), look = p.getLookAngle();
        if (a.effect() != null) {
            LivingEntity who = aim.who();
            switch (a.at()) {
                case "hand" -> Effects.play(level, a.effect(), hand(p, hand).at(), look, 1f, p);
                case "feet" -> Effects.play(level, a.effect(), who == null ? at : who.position().add(0, 0.05, 0), UP, 1f, p);
                default -> Effects.play(level, a.effect(), who == p ? p.getBoundingBox().getCenter() : at, aim.way(), 1f, p);
            }
        }
        if (a.ray() != null) ray(p, level, a.ray(), hand(p, hand).at(), at);
        if (a.sound() != null) level.playSound(null, at.x, at.y, at.z, a.sound(), SoundSource.PLAYERS, 1f, 0.95f + level.getRandom().nextFloat() * 0.1f);
        boolean harm = a.damage() > 0 || a.burn() > 0 || a.push() != 0 || a.lift() != 0 || !a.inflict().isEmpty();
        if (harm || a.heal() > 0) {
            Vec3 middle = a.aim() ? at : p.getBoundingBox().getCenter();
            List<LivingEntity> to = a.radius() <= 0 ? aim.who() == null ? List.of() : List.of(aim.who())
                    : level.getEntitiesOfClass(LivingEntity.class, new AABB(middle, middle).inflate(a.radius()),
                            e -> e != p && e.isAlive() && !e.isSpectator() && !(e instanceof CarriedMob m && m.definition().scenery())
                                    && e.getBoundingBox().distanceToSqr(middle) <= a.radius() * a.radius());
            for (LivingEntity e : to) touch(p, level, a, e, look);
        }
        for (int i = 0; a.toss() != null && i < a.count(); i++) toss(p, level, a, a.aim() ? hand(p, hand) : aim, a.aim() ? at : null);
        if (a.summon() != null) call(p, level, a, a.aim() ? at : p.position().add(new Vec3(look.x, 0, look.z).normalize().scale(2)));
        if (a.teleport()) {
            Vec3 spot = aim.who() != null ? at.subtract(look.scale(1.2)) : at.add(aim.way().scale(0.35)).add(0, aim.way().y < 0 ? -p.getBbHeight() : 0, 0);
            if (level.noCollision(p, p.getBoundingBox().move(spot.subtract(p.position())))) {
                p.teleportTo(spot.x, spot.y, spot.z);
                p.resetFallDistance();
            }
        }
        if (a.run() != null) {
            level.getServer().getCommands().performPrefixedCommand(level.getServer().createCommandSourceStack().withEntity(p).withLevel(level)
                    .withPosition(a.aim() ? at : p.position()).withRotation(p.getRotationVector()).withSuppressedOutput(), a.run());
        }
    }

    /** The same effect again and again on the way there: it seems to fly. */
    private static void ray(ServerPlayer p, ServerLevel level, Identifier effect, Vec3 from, Vec3 to) {
        Vec3 way = to.subtract(from);
        double far = way.length();
        for (double at = 0; at < far; at += RAY) {
            Vec3 spot = from.add(way.scale(at / far));
            Effects.later(level, (float) (at / RAY_SPEED), () -> Effects.play(level, effect, spot, way, 1f, p));
        }
    }

    /** What it does to one creature, or to the player self. */
    private static void touch(ServerPlayer p, ServerLevel level, Act a, LivingEntity e, Vec3 look) {
        if (a.heal() > 0) e.heal(a.heal());
        boolean self = e == p;
        if (!self && (e instanceof Player other && !p.canHarmPlayer(other) || e instanceof CarriedMob m && m.trusts(p))) return;
        if (a.damage() > 0) e.hurtServer(level, level.damageSources().indirectMagic(p, p), a.damage());
        if (a.burn() > 0) e.igniteForSeconds(a.burn());
        for (Inflict i : a.inflict()) if (i.effect() != null) e.addEffect(new MobEffectInstance(BuiltInRegistries.MOB_EFFECT.wrapAsHolder(i.effect()), i.ticks(), i.level()), p);
        if (a.push() == 0 && a.lift() == 0) return;
        Vec3 way = e.position().subtract(p.position()).multiply(1, 0, 1);
        way = self ? look : way.lengthSqr() < 1e-4 ? look.multiply(1, 0, 1) : way.normalize();
        if (self) e.resetFallDistance();
        e.push(way.x * a.push(), way.y * a.push() + a.lift(), way.z * a.push());
        e.hurtMarked = true;                               // tell its client, or nothing happens to a player
    }

    /** Something flies out of the hand. {@code to}: where it has to go, or null for straight ahead. */
    private static void toss(ServerPlayer p, ServerLevel level, Act a, Aim hand, Vec3 to) {
        EntityType<?> type = Names.value(BuiltInRegistries.ENTITY_TYPE, a.toss(), "entity");
        Entity e = type == null ? null : type.create(level, EntitySpawnReason.TRIGGERED);
        if (e == null) return;
        Vec3 way = to == null ? hand.way() : to.subtract(hand.at()).normalize();
        double off = Math.toRadians(a.spread());
        if (off > 0) way = way.add((p.getRandom().nextDouble() * 2 - 1) * off, (p.getRandom().nextDouble() * 2 - 1) * off, (p.getRandom().nextDouble() * 2 - 1) * off).normalize();
        e.snapTo(hand.at().x, hand.at().y - e.getBbHeight() / 2, hand.at().z, p.getYRot(), p.getXRot());
        if (e instanceof Projectile shot) shot.setOwner(p);
        if (e instanceof CarriedMob m && m.body() != null) m.body().thrownBy(p);
        e.setDeltaMovement(way.scale(a.speed()));
        level.addFreshEntity(e);
    }

    private static void call(ServerPlayer p, ServerLevel level, Act a, Vec3 at) {
        EntityType<?> type = Names.value(BuiltInRegistries.ENTITY_TYPE, a.summon(), "entity");
        if (type == null) return;
        int there = level.getEntities(type, new AABB(p.position(), p.position()).inflate(AROUND), Entity::isAlive).size();
        for (int i = 0; i < Math.min(a.count(), a.most() - there); i++) {
            Entity e = type.create(level, EntitySpawnReason.MOB_SUMMONED);
            if (e == null) return;
            double turn = i * 2.4, far = i == 0 ? 0 : 0.6 * Math.sqrt(i) + e.getBbWidth() / 2;
            e.snapTo(at.x + Math.cos(turn) * far, at.y + 0.05, at.z + Math.sin(turn) * far, p.getYRot() + 180, 0);
            if (!level.noCollision(e)) e.snapTo(p.getX(), p.getY() + 0.1, p.getZ(), e.getYRot(), 0);
            if (e instanceof CarriedMob m && (m.definition().has("mcforall:tame") || m.definition().has("mcforall:ride"))) m.owner(p.getUUID());
            level.addFreshEntity(e);
        }
    }
}
