package mcforall.runtime;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.mojang.serialization.Codec;
import mcforall.runtime.behavior.Names;
import mcforall.runtime.behavior.Words;
import mcforall.runtime.fx.Effects;
import mcforall.runtime.lab.Guest;
import net.fabricmc.fabric.api.attachment.v1.AttachmentRegistry;
import net.fabricmc.fabric.api.attachment.v1.AttachmentType;
import net.fabricmc.fabric.api.entity.event.v1.ServerLivingEntityEvents;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerEntityEvents;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;
import net.fabricmc.fabric.api.networking.v1.PayloadTypeRegistry;
import net.fabricmc.fabric.api.networking.v1.ServerPlayNetworking;
import net.fabricmc.loader.api.FabricLoader;
import net.fabricmc.loader.api.ModContainer;
import net.minecraft.ChatFormatting;
import net.minecraft.core.Holder;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.network.chat.MutableComponent;
import net.minecraft.network.protocol.game.ClientboundSetActionBarTextPacket;
import net.minecraft.resources.Identifier;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.ai.attributes.Attribute;
import net.minecraft.world.entity.ai.attributes.AttributeInstance;
import net.minecraft.world.entity.ai.attributes.AttributeModifier;

import java.io.IOException;
import java.io.Reader;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.IdentityHashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

/**
 * Status effects of mods. The game does not know them: Geyser stops at an effect that is not on its list, and clients without the mod could not come in. So who has one carries it as data,
 * and the server does what it does. Java clients with the mod draw the picture (StatusHud), the rest read a line above the hotbar.
 */
public final class Statuses {
    private static final Map<Identifier, Kind> ALL = new LinkedHashMap<>();
    /** What somebody has. It is saved with them, and gone after a death. */
    private static final AttachmentType<Map<Identifier, Has>> HAS = AttachmentRegistry.createPersistent(Identifier.fromNamespaceAndPath("mcforall", "statuses"),
            Codec.unboundedMap(Identifier.CODEC, Codec.INT.listOf()).xmap(Statuses::read, Statuses::written));
    private static final Set<LivingEntity> WHO = Collections.newSetFromMap(new IdentityHashMap<>());
    private static final Set<ServerPlayer> TELL = Collections.newSetFromMap(new IdentityHashMap<>());
    private static final int SECOND = 20;

    /** {@code title}: a text, or one per language. {@code letter}: its picture in the font of the Bedrock pack. */
    public record Kind(Identifier id, JsonElement title, boolean bad, boolean milk, String letter, List<Change> changes, List<Act> does) {
        public String name() {
            return (title instanceof JsonObject all ? all.get("en_us") : title).getAsString();
        }
    }

    private record Change(Identifier what, double amount, AttributeModifier.Operation how) {}

    private record Act(int index, String event, boolean aim, int every, int cooldown, double chance, Deed deed, Scores.Change numbers) {}

    private static final class Has {
        int left, level, age;
        boolean ends;
        final Map<Integer, Integer> ready = new java.util.HashMap<>();             // act -> the age at which it may happen again

        Has(int left, int level, int age) {
            this.left = left;
            this.level = level;
            this.age = age;
        }
    }

    private Statuses() {}

    private static Map<Identifier, Has> read(Map<Identifier, List<Integer>> in) {
        Map<Identifier, Has> out = new LinkedHashMap<>();
        in.forEach((id, n) -> out.put(id, new Has(n.get(0), n.get(1), n.get(2))));
        return out;
    }

    private static Map<Identifier, List<Integer>> written(Map<Identifier, Has> all) {
        Map<Identifier, List<Integer>> out = new LinkedHashMap<>();
        all.forEach((id, h) -> out.put(id, List.of(h.left, h.level, h.age)));
        return out;
    }

    public static Kind kind(Identifier id) {
        return ALL.get(id);
    }

    public static Set<Identifier> all() {
        return Collections.unmodifiableSet(ALL.keySet());
    }

    static Runnable read() {
        Map<Identifier, Kind> all = new LinkedHashMap<>();
        for (ModContainer mod : FabricLoader.getInstance().getAllMods()) {
            Path file = Live.find(mod, "mcforall/statuses.json").orElse(null);
            if (file == null) continue;
            try (Reader in = Files.newBufferedReader(file)) {
                for (JsonElement e : JsonParser.parseReader(in).getAsJsonArray()) {
                    Kind k = parse(e.getAsJsonObject());
                    all.put(k.id(), k);
                }
            } catch (IOException | RuntimeException e) {
                throw new IllegalStateException("[MCForAll] cannot read the status effects of " + mod.getMetadata().getId() + ": " + e.getMessage(), e);
            }
        }
        return () -> {
            List<LivingEntity> had = List.copyOf(WHO);
            had.forEach(e -> held(e).forEach((id, h) -> change(e, ALL.get(id), 0)));
            ALL.clear();
            ALL.putAll(all);
            had.forEach(Statuses::again);
        };
    }

    static Kind parse(JsonObject o) {
        List<Change> changes = new ArrayList<>();
        for (JsonElement e : o.getAsJsonArray("changes")) {
            JsonArray a = e.getAsJsonArray();
            changes.add(new Change(Identifier.parse(a.get(0).getAsString()), a.get(1).getAsDouble(), a.get(2).getAsString().equals("add_value") ? AttributeModifier.Operation.ADD_VALUE : AttributeModifier.Operation.ADD_MULTIPLIED_BASE));
        }
        List<Act> does = new ArrayList<>();
        for (JsonElement e : o.getAsJsonArray("does")) {
            JsonObject a = e.getAsJsonObject();
            does.add(new Act(does.size(), Deed.text(a, "event"), "aim".equals(Deed.text(a, "to")), Math.max(1, ticks(a, "every")), ticks(a, "cooldown"), Deed.number(a, "chance"), Deed.of(a), Scores.Change.of(a)));
        }
        return new Kind(Identifier.parse(o.get("id").getAsString()), o.get("title"), o.get("bad").getAsBoolean(), o.get("milk").getAsBoolean(), o.get("letter").getAsString(), List.copyOf(changes), List.copyOf(does));
    }

    private static int ticks(JsonObject o, String key) {
        return (int) Math.round(Deed.number(o, key) * SECOND);
    }

    static void register() {
        read().run();
        PayloadTypeRegistry.clientboundPlay().register(StatusPayload.TYPE, StatusPayload.CODEC);
        if (ALL.isEmpty() && !Live.on()) return;
        ServerEntityEvents.ENTITY_LOAD.register((entity, level) -> {
            if (entity instanceof LivingEntity e && e.hasAttached(HAS)) again(e);
        });
        ServerEntityEvents.ENTITY_UNLOAD.register((entity, level) -> {
            if (entity instanceof LivingEntity e) WHO.remove(e);
            if (entity instanceof ServerPlayer p) TELL.remove(p);
        });
        ServerTickEvents.END_SERVER_TICK.register(Statuses::tick);
        ServerLifecycleEvents.SERVER_STOPPED.register(server -> {
            WHO.clear();
            TELL.clear();
        });
        ServerLivingEntityEvents.AFTER_DAMAGE.register((victim, source, before, taken, blocked) -> {
            if (!blocked) hurt(victim, source);
        });
        ServerLivingEntityEvents.ALLOW_DEATH.register((victim, source, amount) -> !(victim instanceof CarriedMob m) || m.falls(source));
        ServerLivingEntityEvents.AFTER_DEATH.register((victim, source) -> {
            if (source.getEntity() instanceof LivingEntity by && by != victim) all(by, "hit", victim);
        });
    }

    private static Map<Identifier, Has> held(LivingEntity e) {
        Map<Identifier, Has> all = e.getAttached(HAS);
        return all == null ? Map.of() : all;
    }

    /** Somebody comes into the world with what they had before. */
    private static void again(LivingEntity e) {
        Map<Identifier, Has> all = held(e);
        all.keySet().removeIf(id -> !ALL.containsKey(id));
        all.forEach((id, h) -> change(e, ALL.get(id), h.level));
        if (all.isEmpty()) return;
        WHO.add(e);
        if (e instanceof ServerPlayer p) TELL.add(p);
    }

    /** Give one, for so many ticks, or take it away with 0. {@code level}: 1 is the lowest. False when nothing changes. */
    public static boolean give(LivingEntity e, Kind k, int ticks, int level) {
        if (k == null || !(e.level() instanceof ServerLevel) || !e.isAlive() || e instanceof CarriedMob m && m.definition().scenery()) return false;
        if (ticks <= 0) return end(e, k);
        Has now = held(e).get(k.id());
        if (now != null && (now.level > level || now.level == level && now.left >= ticks)) return false;
        if (now == null) {
            Map<Identifier, Has> all = e.getAttached(HAS);
            if (all == null) e.setAttached(HAS, all = new LinkedHashMap<>());
            all.put(k.id(), new Has(ticks, level, 0));
            WHO.add(e);
        } else {
            now.left = ticks;
            now.level = level;
        }
        change(e, k, level);
        if (e instanceof ServerPlayer p) TELL.add(p);
        if (now == null) act(e, k, "start", null);
        return true;
    }

    private static boolean end(LivingEntity e, Kind k) {
        Has had = held(e).get(k.id());
        if (had == null || had.ends) return false;
        had.ends = true;                                   // what happens at its end may take it away as well
        act(e, k, "end", null);                            // while it is still there, for its level
        held(e).remove(k.id());
        change(e, k, 0);
        if (held(e).isEmpty()) {
            e.removeAttached(HAS);
            WHO.remove(e);
        }
        if (e instanceof ServerPlayer p) TELL.add(p);
        return true;
    }

    /** Milk, or /effect clear. */
    public static boolean clear(LivingEntity e) {
        boolean any = false;
        for (Identifier id : List.copyOf(held(e).keySet())) if (ALL.get(id) instanceof Kind k && k.milk()) any |= end(e, k);
        return any;
    }

    public static boolean has(LivingEntity e, Identifier id) {
        return held(e).containsKey(id);
    }

    /** "my_mod:frostbite 2 7.5": its level, and seconds left. */
    static List<String> report(LivingEntity e) {
        return held(e).entrySet().stream().map(x -> x.getKey() + " " + x.getValue().level + " " + x.getValue().left / (float) SECOND).toList();
    }

    /** {@code level}: 0 makes them as they were. */
    private static void change(LivingEntity e, Kind k, int level) {
        for (int i = 0; k != null && i < k.changes().size(); i++) {
            Change c = k.changes().get(i);
            Attribute what = Names.value(BuiltInRegistries.ATTRIBUTE, c.what(), "attribute");
            Holder<Attribute> held = what == null ? null : BuiltInRegistries.ATTRIBUTE.wrapAsHolder(what);
            AttributeInstance of = held == null ? null : e.getAttribute(held);
            if (of == null) continue;                      // a cow has no blow
            Identifier id = Identifier.fromNamespaceAndPath(k.id().getNamespace(), "status_" + k.id().getPath() + "_" + i);
            of.removeModifier(id);
            double much = c.how() == AttributeModifier.Operation.ADD_VALUE ? c.amount() * level : Math.max(-1, c.amount() * level);
            if (level > 0) of.addTransientModifier(new AttributeModifier(id, much, c.how()));
        }
        if (e.getHealth() > e.getMaxHealth()) e.setHealth(e.getMaxHealth());
    }

    private static void tick(MinecraftServer server) {
        for (LivingEntity e : List.copyOf(WHO)) {
            if (e.isRemoved() || !e.isAlive()) {
                WHO.remove(e);
                continue;
            }
            for (Identifier id : List.copyOf(held(e).keySet())) {
                Has h = held(e).get(id);
                Kind k = ALL.get(id);
                if (h == null || k == null) continue;
                h.age++;
                h.left--;
                act(e, k, "every", null);
                if (h.left <= 0 && held(e).get(id) == h) end(e, k);
                if (!e.isAlive()) break;
            }
        }
        boolean again = server.getTickCount() % SECOND == 0;
        for (ServerPlayer p : server.getPlayerList().getPlayers()) {
            boolean now = TELL.remove(p);
            if (now || again && !held(p).isEmpty()) tell(p, now);
        }
    }

    /** {@code now}: something changed. Our own client counts down by itself. */
    private static void tell(ServerPlayer p, boolean now) {
        Map<Identifier, Has> all = held(p);
        if (Guest.hears(p, StatusPayload.TYPE)) {
            if (now) ServerPlayNetworking.send(p, new StatusPayload(all.entrySet().stream().map(x -> new StatusPayload.One(x.getKey(), x.getValue().left, x.getValue().level)).toList()));
            return;
        }
        boolean bedrock = Effects.other().knows(p);
        MutableComponent line = Component.empty();
        all.forEach((id, h) -> {
            Kind k = ALL.get(id);
            if (k == null) return;
            if (!line.getSiblings().isEmpty()) line.append("   ");
            if (bedrock) line.append(Component.literal(k.letter() + " "));
            line.append(Component.empty().append(Words.of(k.title(), p)).append((h.level > 1 ? " " + h.level : "") + " " + time(h.left)).withStyle(k.bad() ? ChatFormatting.RED : ChatFormatting.AQUA));
        });
        p.connection.send(new ClientboundSetActionBarTextPacket(line));
    }

    /** "0:08" */
    public static String time(int ticks) {
        int s = (ticks + SECOND - 1) / SECOND;
        return String.format(Locale.ROOT, "%d:%02d", s / 60, s % 60);
    }

    private static void hurt(LivingEntity victim, DamageSource source) {
        if (!(source.getEntity() instanceof LivingEntity by) || by == victim) return;
        all(by, "hit", victim);
        all(victim, "struck", by);
    }

    private static void all(LivingEntity e, String event, LivingEntity other) {
        if (OwnItems.busy) return;
        for (Identifier id : List.copyOf(held(e).keySet())) if (ALL.get(id) instanceof Kind k) act(e, k, event, other);
    }

    private static void act(LivingEntity e, Kind k, String event, LivingEntity other) {
        Has h = held(e).get(k.id());
        if (h == null) return;
        ServerPlayer p = e instanceof ServerPlayer x ? x : null;
        ServerLevel level = (ServerLevel) e.level();
        // Which ones hold is settled before the first one changes a number
        for (Act a : k.does().stream().filter(a -> a.event().equals(event) && (!event.equals("every") || h.age % a.every() == 0) && a.numbers().may(level.getServer(), p)).toList()) {
            if (h.ready.getOrDefault(a.index(), 0) > h.age || a.chance() < 1 && e.getRandom().nextDouble() >= a.chance()) continue;
            if (a.cooldown() > 0) h.ready.put(a.index(), h.age + a.cooldown());
            LivingEntity who = a.aim() ? other : e;
            if (who == null) continue;
            Deed d = h.level > 1 ? a.deed().level(h.level) : a.deed();
            Deed.Aim aim = new Deed.Aim(who.getBoundingBox().getCenter(), e.getLookAngle(), who), from = new Deed.Aim(e.getBoundingBox().getCenter(), e.getLookAngle(), e);
            boolean was = OwnItems.busy;
            OwnItems.busy = true;
            try {
                d.run(who == e && d.radius() <= 0 ? null : e, level, aim, from, null);                  // nobody did this to them, or their own mercy would spare them
                a.numbers().run(level.getServer(), p);
            } finally {
                OwnItems.busy = was;
            }
        }
    }
}
