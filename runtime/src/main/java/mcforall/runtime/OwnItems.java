package mcforall.runtime;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.mojang.serialization.JsonOps;
import net.fabricmc.fabric.api.entity.event.v1.ServerLivingEntityEvents;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;
import net.fabricmc.fabric.api.event.player.UseItemCallback;
import net.fabricmc.loader.api.FabricLoader;
import net.fabricmc.loader.api.ModContainer;
import net.minecraft.core.HolderLookup;
import net.minecraft.core.component.DataComponents;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.network.chat.Component;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.SimpleContainer;
import net.minecraft.world.SimpleMenuProvider;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.entity.EquipmentSlot;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.inventory.ChestMenu;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.item.component.CustomData;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.projectile.Projectile;
import net.minecraft.world.entity.projectile.arrow.AbstractArrow;
import net.minecraft.world.entity.projectile.throwableitemprojectile.ThrowableItemProjectile;
import net.minecraft.world.item.ProjectileWeaponItem;
import net.minecraft.world.phys.HitResult;
import net.minecraft.world.phys.EntityHitResult;
import net.minecraft.world.phys.BlockHitResult;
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
    public static final int FORMAT = 3;
    private static final String NOTE = "mcforall_item";
    private static final double ARM = 4.5;             // blocks
    private static final Map<Identifier, Kind> ALL = new LinkedHashMap<>();
    /** When something of a player's item can happen again, in ticks of the game. */
    private static final Map<String, Long> READY = new HashMap<>();
    /** One of each that was made, to copy. What is in it belongs to the {@code registries} of one world. */
    private record Made(Kind kind, HolderLookup.Provider registries, ItemStack stack) {}

    private static final Map<Identifier, Made> MADE = new java.util.concurrent.ConcurrentHashMap<>();       // the creative menu asks on another thread
    private static boolean guarding;
    static boolean busy;                       // what a hit does may hurt again, and that is not another hit

    private OwnItems() {}

    /** {@code stack}: one of them as the game writes it. {@code food}: points, or 0. {@code full}: points of saturation.
     * {@code wear}: where it goes on a body, or null. {@code armor}: points that it protects with there.
     * {@code leaves}: the item that is left when one is used up, or null. {@code arrow}: bows of the game shoot it.
     * {@code enchants}: an item of the game that takes the same enchantments, or null. {@code hidden}: only a picture in a screen. */
    public record Kind(Identifier id, String title, JsonObject stack, boolean tool, int lasts, int most, int food, float full, boolean always, EquipmentSlot wear, float armor,
                       List<Act> does, Press press, boolean drink, String leaves, boolean arrow, Identifier enchants, boolean hidden) {}

    /** Its button can be held. {@code full}: ticks until it is charged. {@code guard}: share of a blow from the front that it takes away. */
    public record Press(String pose, int full, float guard) {}

    /** When it happens, what it is for and what it costs. {@code reach}: how far away what it aims at may be. See item.on in Python for the words.
     * {@code after}: ticks that the button has to be held. {@code take}: another item that it uses up, or null. {@code sneak}: whether the player has to, or null.
     * {@code fails}: what to say when its command does nothing; then the rest does not happen either. */
    public record Act(int index, String event, boolean aim, double reach, int cooldown, int every, double chance, int cost, Deed deed, Scores.Change numbers,
                      int after, String take, int takes, Boolean sneak, String against, JsonElement fails) {
        /** Whether its command comes first, and all of it depends on that. */
        boolean first() {
            return fails != null || deed.commands() && numbers.nothing();
        }
    }

    public static Map<Identifier, Kind> all() {
        return Collections.unmodifiableMap(ALL);
    }

    /** Those that players can have. The others are pictures in a screen. */
    public static List<Identifier> open() {
        return ALL.values().stream().filter(k -> !k.hidden()).map(Kind::id).toList();
    }

    /** Which of ours this is, or null. */
    public static Kind kind(ItemStack stack) {
        CustomData data = ALL.isEmpty() || !stack.is(Items.POISONOUS_POTATO) ? null : stack.get(DataComponents.CUSTOM_DATA);       // what all of ours are, see export/items.py
        if (data == null) return null;
        CompoundTag in = data.copyTag();
        String id = in.getStringOr(NOTE, "");
        return id.isEmpty() ? null : ALL.get(Identifier.parse(id));
    }

    /** So many of them, or an empty stack when there is no such item. */
    public static ItemStack stack(Identifier id, int count, HolderLookup.Provider registries) {
        Kind k = ALL.get(id);
        if (k == null) return ItemStack.EMPTY;
        Made made = MADE.get(id);
        if (made == null || made.kind != k || made.registries != registries) {
            MADE.put(id, made = new Made(k, registries, ItemStack.CODEC.parse(registries.createSerializationContext(JsonOps.INSTANCE), k.stack())
                    .getOrThrow(e -> new IllegalStateException("[MCForAll] item " + id + ": " + e))));
        }
        ItemStack out = made.stack.copy();
        out.setCount(Math.min(count, out.getMaxStackSize()));
        return out;
    }

    /** A chest with one of everything that our mods have, to take from. Bedrock players have none of it in their creative menu. */
    static int show(ServerPlayer p, int page) {
        List<ItemStack> all = new ArrayList<>();
        ALL.values().stream().filter(k -> !k.hidden()).forEach(k -> all.add(stack(k.id(), k.most(), p.registryAccess())));
        CarriedTypes.all().values().forEach(d -> all.add(PlacingItem.of(d)));
        int pages = Math.max(1, (all.size() + 53) / 54), at = Math.min(page, pages);
        SimpleContainer chest = new SimpleContainer(54);
        for (int i = 0; i < 54 && (at - 1) * 54 + i < all.size(); i++) chest.setItem(i, all.get((at - 1) * 54 + i));
        p.openMenu(new SimpleMenuProvider((id, inventory, who) -> ChestMenu.sixRows(id, inventory, chest), Component.literal("MCForAll" + (pages > 1 ? " " + at + "/" + pages : ""))));
        return all.size();
    }

    private static final Map<Identifier, JsonObject> SOURCES = new HashMap<>();           // for Live, as in CarriedTypes
    private static final java.util.Set<Identifier> CHANGED = new java.util.HashSet<>();

    static boolean changed(Identifier id) {
        return CHANGED.contains(id);
    }

    static void settled() {
        CHANGED.clear();
    }

    /** Reads all items of the mods; they count when what it returns has run. */
    static Runnable read() {
        Map<Identifier, Kind> all = new LinkedHashMap<>();
        Map<Identifier, JsonObject> from = new HashMap<>();
        for (ModContainer mod : FabricLoader.getInstance().getAllMods()) {
            Path dir = Live.find(mod, "mcforall/items").orElse(null);
            if (dir == null) continue;
            try (Stream<Path> files = Files.list(dir)) {
                for (Path file : files.filter(f -> f.toString().endsWith(".json")).sorted().toList()) {
                    try (Reader in = Files.newBufferedReader(file)) {
                        JsonObject json = JsonParser.parseReader(in).getAsJsonObject();
                        Kind k = parse(json);
                        all.put(k.id(), k);
                        if (Live.on()) from.put(k.id(), json);
                    } catch (RuntimeException e) {
                        throw new IllegalStateException("[MCForAll] " + mod.getMetadata().getId() + ": " + file + ": " + e.getMessage(), e);
                    }
                }
            } catch (IOException e) {
                throw new IllegalStateException("[MCForAll] cannot read the items of " + mod.getMetadata().getId(), e);
            }
        }
        return () -> {
            from.forEach((id, json) -> {
                if (!json.equals(SOURCES.put(id, json))) CHANGED.add(id);
            });
            ALL.clear();
            ALL.putAll(all);
        };
    }

    static Kind parse(JsonObject o) {
        int format = o.get("format").getAsInt();
        if (format != FORMAT) throw new IllegalArgumentException("format " + format + ", but this runtime reads " + FORMAT + ": build the mod and the runtime with the same version of MCForAll");
        List<Act> does = new ArrayList<>();
        for (JsonElement e : o.getAsJsonArray("does")) does.add(act(does.size(), e.getAsJsonObject()));
        JsonObject wear = o.get("wear").isJsonNull() ? null : o.getAsJsonObject("wear");
        JsonObject press = o.has("press") ? o.getAsJsonObject("press") : null;
        JsonArray food = o.get("food").isJsonNull() ? null : o.getAsJsonArray("food");
        return new Kind(Identifier.parse(o.get("id").getAsString()), o.get("title").getAsString(), o.getAsJsonObject("stack"), o.get("tool").getAsBoolean(), o.get("lasts").getAsInt(),
                o.get("most").getAsInt(), food == null ? 0 : food.get(0).getAsInt(), food == null ? 0 : food.get(1).getAsFloat(), food != null && food.get(2).getAsBoolean(),
                wear == null ? null : EquipmentSlot.byName(wear.get("slot").getAsString()), wear == null ? 0 : wear.get("armor").getAsFloat(), List.copyOf(does), press == null ? null : new Press(press.get("pose").getAsString(), Math.max(1, ticks(press, "full")), press.get("guard").getAsFloat()),
                o.get("drink").getAsBoolean(), Deed.text(o, "leaves"), o.get("arrow").getAsBoolean(), Deed.id(o, "enchants"), o.has("hidden"));
    }

    static Act act(int index, JsonObject o) {
        boolean take = o.has("take") && !o.get("take").isJsonNull();
        return new Act(index, Deed.text(o, "event"), "aim".equals(Deed.text(o, "to")), Deed.number(o, "reach"), ticks(o, "cooldown"), Math.max(1, ticks(o, "every")), Deed.number(o, "chance"),
                o.get("cost").isJsonNull() ? -1 : o.get("cost").getAsInt(), Deed.of(o), Scores.Change.of(o), o.has("after") ? ticks(o, "after") : 0,
                take ? o.getAsJsonArray("take").get(0).getAsString() : null, take ? o.getAsJsonArray("take").get(1).getAsInt() : 0, o.has("sneak") && !o.get("sneak").isJsonNull() ? o.get("sneak").getAsBoolean() : null, Deed.text(o, "against"), o.get("fails"));
    }

    private static int ticks(JsonObject o, String key) {
        return (int) Math.round(Deed.number(o, key) * 20);
    }

    static void register() {
        read().run();
        settled();
        Enchants.read().run();
        if (ALL.isEmpty() && Enchants.none() && !Live.on()) return;
        //? if >=1.21.3
        UseItemCallback.EVENT.register((player, level, hand) -> used(player, hand) ? InteractionResult.SUCCESS : InteractionResult.PASS);           // the game goes on to hold the button
        //? else
        //~ UseItemCallback.EVENT.register((player, level, hand) -> used(player, hand) || hold(player, hand)
        //~         ? net.minecraft.world.InteractionResultHolder.success(player.getItemInHand(hand)) : net.minecraft.world.InteractionResultHolder.pass(player.getItemInHand(hand)));
        //? end
        ServerLivingEntityEvents.ALLOW_DAMAGE.register((victim, source, amount) -> !(victim instanceof ServerPlayer p) || !guards(p, source, amount));
        ServerLivingEntityEvents.AFTER_DAMAGE.register((victim, source, before, taken, blocked) -> {
            if (blocked) return;
            hit(victim, source);
            Enchants.hit(victim, source);
            if (victim instanceof ServerPlayer p) struck(p, source);
        });
        ServerLivingEntityEvents.AFTER_DEATH.register((victim, source) -> {
            hit(victim, source);
            Enchants.hit(victim, source);
        });
        Enchants.register();
        if (Live.on() || ALL.values().stream().anyMatch(k -> k.does().stream().anyMatch(a -> a.event().equals("held") || a.event().equals("worn"))))
            ServerTickEvents.END_SERVER_TICK.register(server -> server.getPlayerList().getPlayers().forEach(OwnItems::carried));
        ServerLifecycleEvents.SERVER_STOPPED.register(server -> {
            READY.clear();
            MADE.clear();
        });
    }

    /** Whether something comes of it. What can be eaten goes on to the game as well. */
    private static boolean used(Player player, InteractionHand hand) {
        ItemStack stack = player.getItemInHand(hand);
        Kind k = kind(stack);
        if (k == null || player.isSpectator()) return false;
        Rules.item("used", player, stack);
        if (k.does().stream().noneMatch(a -> a.event().equals("used"))) {
            //? if <1.21.3
            //~ if (k.wear() != null) {                    // later versions of the game put it on by themselves
            //~     ItemStack before = player.getItemBySlot(k.wear()).copy();
            //~     player.setItemSlot(k.wear(), stack.copy());
            //~     player.setItemInHand(hand, before);
            //~     return true;
            //~ }
            //? end
            return false;
        }
        if (player instanceof ServerPlayer p) all(p, stack, k, "used", null, slot(hand));
        return k.food() == 0 && k.press() == null;
    }

    //? if <1.21.3
    //~ private static boolean hold(Player player, InteractionHand hand) {
    //~     Kind k = kind(player.getItemInHand(hand));
    //~     if (k == null || k.press() == null || player.isSpectator() || player.getCooldowns().isOnCooldown(player.getItemInHand(hand).getItem())) return false;
    //~     player.startUsingItem(hand);
    //~     return true;
    //~ }
    //? end

    /** The game calls this for every tick that somebody holds the button. {@code held}: for how long already. */
    public static void pressed(ItemStack stack, LivingEntity who, int held) {
        Kind k = who instanceof ServerPlayer ? kind(stack) : null;
        if (k == null || k.press() == null) return;
        ServerPlayer p = (ServerPlayer) who;
        EquipmentSlot slot = slot(p.getUsedItemHand());
        for (Act a : k.does().stream().filter(a -> (a.event().equals("pressed") ? held >= a.after() && (held - a.after()) % a.every() == 0 : a.event().equals("charged") && held == k.press().full())
                && fits(p, a, null)).toList()) if (can(stack, k, a)) go(p, stack, k, a, null, slot, 1);
    }

    /** The game calls this when somebody lets the button go. What comes of it goes along with how far it was. */
    public static void released(ItemStack stack, LivingEntity who, int held) {
        Kind k = who instanceof ServerPlayer ? kind(stack) : null;
        if (k == null || k.press() == null) return;
        ServerPlayer p = (ServerPlayer) who;
        float share = Math.min(1f, held / (float) k.press().full());
        for (Act a : k.does().stream().filter(a -> a.event().equals("released") && held >= a.after() && fits(p, a, null)).toList())
            if (can(stack, k, a)) go(p, stack, k, a, null, slot(p.getUsedItemHand()), share);
    }

    /** Whether a player holds this blow back. What is left of it comes as a blow of its own. */
    private static boolean guards(ServerPlayer p, DamageSource source, float amount) {
        if (guarding || amount <= 0 || !p.isUsingItem() || source.is(net.minecraft.tags.DamageTypeTags.BYPASSES_SHIELD)) return false;
        ItemStack stack = p.getUseItem();
        Kind k = kind(stack);
        Vec3 from = source.getSourcePosition();
        if (k == null || k.press() == null || k.press().guard() <= 0 || from == null) return false;
        Vec3 to = from.subtract(p.position()).multiply(1, 0, 1);
        double yaw = Math.toRadians(p.getYHeadRot());
        if (to.x * -Math.sin(yaw) + to.z * Math.cos(yaw) < 0) return false;            // from behind
        ServerLevel level = (ServerLevel) p.level();
        EquipmentSlot slot = slot(p.getUsedItemHand());
        net.minecraft.sounds.SoundEvent sound = mcforall.runtime.behavior.Names.value(net.minecraft.core.registries.BuiltInRegistries.SOUND_EVENT, Identifier.withDefaultNamespace("item.shield.block"), "sound");
        if (sound != null) level.playSound(null, p.getX(), p.getY(), p.getZ(), sound, net.minecraft.sounds.SoundSource.PLAYERS, 1f, 0.8f + level.getRandom().nextFloat() * 0.4f);
        guarding = true;
        try {
            boolean acts = all(p, stack, k, "blocked", source.getEntity() instanceof LivingEntity by && by != p ? by : null, slot);
            if (!acts && k.lasts() > 0) stack.hurtAndBreak(1, p, slot);
            if (k.press().guard() < 1) p.hurtServer(level, source, amount * (1 - k.press().guard()));
        } finally {
            guarding = false;
        }
        return true;
    }

    private static EquipmentSlot slot(InteractionHand hand) {
        return hand == InteractionHand.MAIN_HAND ? EquipmentSlot.MAINHAND : EquipmentSlot.OFFHAND;
    }

    /** Somebody hurts a player: what they wear may answer. */
    private static void struck(ServerPlayer p, DamageSource source) {
        if (busy || !(source.getEntity() instanceof LivingEntity who) || who == p) return;
        Enchants.all(p, "struck", who);
        for (EquipmentSlot slot : EquipmentSlot.values()) {
            ItemStack stack = slot.isArmor() ? p.getItemBySlot(slot) : ItemStack.EMPTY;
            Kind k = kind(stack);
            if (k != null && k.wear() == slot) all(p, stack, k, "struck", who, slot);
        }
    }

    private static void hit(LivingEntity victim, DamageSource source) {
        if (busy || !(source.getDirectEntity() instanceof ServerPlayer p) || source.getEntity() != p) return;
        ItemStack stack = p.getMainHandItem();
        Kind k = kind(stack);
        if (k == null) return;
        boolean acts = all(p, stack, k, "hit", victim, EquipmentSlot.MAINHAND);
        if (!acts && k.lasts() > 0) stack.hurtAndBreak(1, p, EquipmentSlot.MAINHAND);        // a blow wears it down as well
    }

    /** The game calls this when somebody has eaten it. */
    public static void eaten(ItemStack stack, LivingEntity who) {
        Kind k = who instanceof ServerPlayer ? kind(stack) : null;
        if (k == null) return;
        all((ServerPlayer) who, stack, k, "eaten", null, slot(who.getUsedItemHand()));
        left((ServerPlayer) who, k, 1);
    }

    /** What remains of so many that were used up, such as an empty bottle. */
    private static void left(ServerPlayer p, Kind k, int count) {
        if (k.leaves() != null && !p.hasInfiniteMaterials()) p.getInventory().placeItemBackInInventory(mcforall.runtime.behavior.Talk.stack(k.leaves(), count, p));
    }

    /** What an item threw, until it is somewhere. */
    private static final Map<Entity, ItemStack> FLYING = new java.util.WeakHashMap<>();
    static final Identifier ITSELF = Identifier.fromNamespaceAndPath("mcforall", "itself");
    private static Kind thrower;
    private static ItemStack thrown;

    /** Something leaves a hand. {@code itself}: it is the item that does it, and has to look like it. */
    static void flies(Entity e, boolean itself) {
        if (thrower == null) return;
        FLYING.put(e, thrown.copyWithCount(1));
        if (itself && e instanceof ThrowableItemProjectile ball) ball.setItem(thrown.copyWithCount(1));
    }

    /** The game calls this when anything that flies hits something. */
    public static void landed(Projectile shot, HitResult on) {
        if (!(shot.level() instanceof ServerLevel level) || on.getType() == HitResult.Type.MISS) return;
        ItemStack from = FLYING.getOrDefault(shot, shot instanceof AbstractArrow arrow && arrow.getWeaponItem() != null ? arrow.getWeaponItem() : ItemStack.EMPTY);
        Kind k = FLYING.containsKey(shot) ? kind(from) : null;
        if (shot instanceof AbstractArrow arrow && kind(arrow.getPickupItemStackOrigin()) instanceof Kind own && own.arrow()) k = own;
        List<Hold> all = new ArrayList<>(Enchants.on(from));
        if (k != null) all.add(new Hold(k, 1));
        for (Hold h : all) landed(shot, on, level, h.kind(), h.level());
    }

    /** Something that does things, and at which level. */
    record Hold(Kind kind, int level) {}

    private static void landed(Projectile shot, HitResult on, ServerLevel level, Kind k, int strong) {
        LivingEntity by = shot.getOwner() instanceof LivingEntity l ? l : null;
        ServerPlayer p = by instanceof ServerPlayer s ? s : null;
        LivingEntity who = on instanceof EntityHitResult hit ? hit.getEntity() instanceof LivingEntity l ? l : hit.getEntity() instanceof BodyPart part ? part.parent : null : null;
        Vec3 flew = shot.getDeltaMovement(), way = on instanceof BlockHitResult wall ? Vec3.atLowerCornerOf(wall.getDirection().getUnitVec3i()) : flew;
        for (Act a : k.does().stream().filter(a -> a.event().equals("landed") && a.numbers().may(level.getServer(), p)).toList()) {
            if (a.chance() < 1 && level.getRandom().nextDouble() >= a.chance() * strong || !a.aim() && by == null) continue;
            boolean was = busy;
            busy = true;
            try {
                (strong > 1 ? a.deed().level(strong) : a.deed()).run(by, level, a.aim() ? new Deed.Aim(on.getLocation(), way, who) : new Deed.Aim(by.getBoundingBox().getCenter(), by.getLookAngle(), by), new Deed.Aim(on.getLocation(), flew.lengthSqr() < 1e-6 ? new Vec3(0, 1, 0) : flew.normalize(), by), null);
                a.numbers().run(level.getServer(), p);
            } finally {
                busy = was;
            }
        }
    }

    /** The first arrow that somebody has, when that is one of ours, for a weapon that shoots arrows. Null: let the game choose. */
    public static ItemStack arrow(Player p, ItemStack weapon) {
        if (ALL.values().stream().noneMatch(Kind::arrow) || !(weapon.getItem() instanceof ProjectileWeaponItem bow) || !bow.getAllSupportedProjectiles().test(new ItemStack(net.minecraft.world.item.Items.ARROW))) return null;
        List<ItemStack> all = new ArrayList<>(List.of(p.getOffhandItem(), p.getMainHandItem()));
        for (int i = 0; i < p.getInventory().getContainerSize(); i++) all.add(p.getInventory().getItem(i));
        for (ItemStack s : all) {
            if (s.isEmpty()) continue;
            if (kind(s) instanceof Kind k && k.arrow()) return s;
            if (bow.getAllSupportedProjectiles().test(s)) return null;
        }
        return null;
    }

    /** What a player has in both hands and on the body. */
    private static void carried(ServerPlayer p) {
        if (p.isSpectator() || !p.isAlive()) return;
        for (EquipmentSlot slot : EquipmentSlot.values()) {
            ItemStack stack = p.getItemBySlot(slot);
            Kind k = stack.isEmpty() ? null : kind(stack);
            String event = slot.isArmor() ? "worn" : "held";
            if (k == null || slot.isArmor() && k.wear() != slot) continue;
            for (Act a : k.does()) if (a.event().equals(event) && p.tickCount % a.every() == 0 && fits(p, a, null)) go(p, stack, k, a, null, slot, 1);
        }
    }

    private static boolean all(ServerPlayer p, ItemStack stack, Kind k, String event, LivingEntity victim, EquipmentSlot slot) {
        boolean any = false;
        // Which ones hold is settled before the first one changes a number
        for (Act a : k.does().stream().filter(a -> a.event().equals(event) && fits(p, a, victim)).toList()) if (can(stack, k, a)) any |= go(p, stack, k, a, victim, slot, 1);
        return any;
    }

    /** The last one may be used up by what came before this. Then only what asks for nothing goes on. */
    private static boolean can(ItemStack stack, Kind k, Act a) {
        return !stack.isEmpty() || price(k, a) == 0 && (a.deed().toss() == null || !a.deed().toss().getPath().equals("itself"));
    }

    private static int price(Kind k, Act a) {
        return a.cost() >= 0 ? a.cost() : k.lasts() > 0 ? 1 : 0;
    }

    static boolean fits(ServerPlayer p, Act a, LivingEntity victim) {
        if (a.sneak() != null && a.sneak() != p.isShiftKeyDown() || !a.numbers().may(p.level().getServer(), p)) return false;
        if (a.against() != null) {
            Deed.Aim at = Deed.look(p, ARM);
            if (!a.against().equals(at == null ? "air" : at.who() != null ? "creature" : "block")) return false;
        }
        return a.take() == null || mcforall.runtime.behavior.Talk.has(p, a.take(), a.takes());
    }

    private static boolean go(ServerPlayer p, ItemStack stack, Kind k, Act a, LivingEntity victim, EquipmentSlot slot, float share) {
        return go(p, stack, k, a, victim, slot, share, 1);
    }

    static boolean go(ServerPlayer p, ItemStack stack, Kind k, Act a, LivingEntity victim, EquipmentSlot slot, float share, int strong) {
        ServerLevel level = (ServerLevel) p.level();
        String key = p.getUUID() + " " + k.id() + " " + a.index();
        long now = level.getGameTime();
        if (a.cooldown() > 0 && READY.getOrDefault(key, Long.MIN_VALUE) > now) return false;
        Deed.Aim aim = !a.aim() ? new Deed.Aim(p.getBoundingBox().getCenter(), p.getLookAngle(), p)
                : victim != null ? new Deed.Aim(victim.getBoundingBox().getCenter(), p.getLookAngle(), victim) : Deed.look(p, a.reach());
        if (aim == null) return false;
        boolean goes = a.chance() >= 1 || p.getRandom().nextDouble() < a.chance() * strong;
        if (goes && a.first() && !commanded(p, level, a, aim)) return false;
        if (a.cooldown() > 0) {
            READY.put(key, now + a.cooldown());
            if (kind(stack) == k) p.getCooldowns().addCooldown(stack, a.cooldown());           // an enchantment does not stop the thing that it is on
        }
        if (!goes) return false;
        boolean was = busy;
        busy = true;
        thrower = k;
        thrown = stack;
        try {
            if (a.take() != null && !p.hasInfiniteMaterials()) mcforall.runtime.behavior.Talk.take(p, a.take(), a.takes());
            Deed deed = a.first() ? a.deed().quiet() : a.deed();
            (share < 1 ? deed.times(share) : strong > 1 ? deed.level(strong) : deed).run(p, level, aim, slot.isArmor() ? new Deed.Aim(p.getBoundingBox().getCenter(), p.getLookAngle(), p) : hand(p, slot), null);
            a.numbers().run(level.getServer(), p);
        } finally {
            busy = was;
            thrower = null;
            thrown = null;
        }
        int cost = price(k, a);
        if (cost > 0 && k.lasts() > 0) stack.hurtAndBreak(cost, p, slot);
        else if (cost > 0) {
            int used = Math.min(cost, stack.getCount());
            stack.consume(cost, p);
            left(p, k, used);
        }
        return true;
    }

    /** Its command, before the rest. When that does nothing, the player hears why and pays nothing. */
    private static boolean commanded(ServerPlayer p, ServerLevel level, Act a, Deed.Aim aim) {
        boolean was = busy;
        busy = true;
        try {
            if (a.deed().command(p, level, aim)) return true;
        } finally {
            busy = was;
        }
        mcforall.runtime.behavior.Words.tell(a.fails(), p, p);
        return false;
    }

    /** The hand that holds it, and where the player looks. */
    private static Deed.Aim hand(Player p, EquipmentSlot slot) {
        Vec3 look = p.getLookAngle();
        double yaw = Math.toRadians(p.getYRot());
        boolean right = (slot == EquipmentSlot.MAINHAND) == (p.getMainArm() == net.minecraft.world.entity.HumanoidArm.RIGHT);
        double side = right ? -0.35 : 0.35;
        return new Deed.Aim(p.getEyePosition().add(look.scale(1.1)).add(Math.cos(yaw) * side, -0.35, Math.sin(yaw) * side), look, p);
    }
}
