package mcforall.runtime;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import mcforall.runtime.behavior.Names;
import mcforall.runtime.behavior.Talk;
import mcforall.runtime.behavior.Words;
import net.fabricmc.fabric.api.entity.event.v1.ServerLivingEntityEvents;
import net.fabricmc.fabric.api.entity.event.v1.ServerPlayerEvents;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;
import net.fabricmc.fabric.api.event.player.PlayerBlockBreakEvents;
import net.fabricmc.fabric.api.networking.v1.ServerPlayConnectionEvents;
import net.fabricmc.loader.api.FabricLoader;
import net.fabricmc.loader.api.ModContainer;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Holder;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.Identifier;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.tags.TagKey;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.item.ItemEntity;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.phys.Vec3;

import java.io.Reader;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.UUID;
import java.util.function.Predicate;
import java.util.function.ToIntFunction;
import java.util.stream.Stream;

/**
 * What happens in a mod without a creature, an item or a block of it: a player joins, dies, comes somewhere, kills, gets, makes, breaks or places something, it becomes night, time
 * passes, a number is reached. {@code rule.on} in Python makes them; what they do is a {@link Deed}, as of a block.
 */
public final class Rules {
    private static final int LOOK = 10, NUMBERS = 5;      // ticks between two looks at where players are and what they carry, and at the numbers

    /** Where something has to happen. Empty lists: anywhere. {@code area}: two corners, or null. */
    record Where(List<String> dimensions, List<String> biomes, List<String> structures, int[] area) {
        static Where of(JsonObject o) {
            int[] area = null;
            if (o.has("area") && !o.get("area").isJsonNull()) {
                JsonArray a = o.getAsJsonArray("area");
                area = new int[6];
                for (int i = 0; i < 6; i++) area[i] = a.get(i).getAsInt();
            }
            return new Where(Names.strings(o, "dimension"), Names.strings(o, "biome"), Names.strings(o, "structure"), area);
        }

        boolean anywhere() {
            return dimensions.isEmpty() && biomes.isEmpty() && structures.isEmpty() && area == null;
        }

        boolean has(ServerLevel level, Vec3 at) {
            if (!dimensions.isEmpty() && !dimensions.contains(level.dimension().identifier().toString())) return false;
            BlockPos pos = BlockPos.containing(at);
            if (area != null && (pos.getX() < area[0] || pos.getY() < area[1] || pos.getZ() < area[2] || pos.getX() > area[3] || pos.getY() > area[4] || pos.getZ() > area[5])) return false;
            if (!biomes.isEmpty() && biomes.stream().noneMatch(n -> is(level.getBiome(pos), n, Registries.BIOME))) return false;
            return structures.isEmpty() || level.structureManager().getStructureWithPieceAt(pos, h -> structures.stream().anyMatch(n -> is(h, n, Registries.STRUCTURE))).isValid();
        }

        private static <T> boolean is(Holder<T> h, String name, net.minecraft.resources.ResourceKey<net.minecraft.core.Registry<T>> of) {
            return name.startsWith("#") ? h.is(TagKey.create(of, Identifier.parse(name.substring(1)))) : h.is(Identifier.parse(name));
        }
    }

    /** {@code key}: the same rule after a change of others. {@code blocks}: names of blocks, or of advancements for "earned". {@code to}: "self", "team", "all", or a condition that who it is for has to meet. {@code best}: only who has the most of this number, or the least with a "-" before it.
     * {@code go}: a dimension with a place, "back", or null. {@code take}: an item and how many, 0 for all. {@code somebody}: whether its numbers are about a player. */
    record Rule(String key, String event, String to, int every, double chance, int cooldown, Names.Items items, Names.Kinds kinds, List<String> blocks, Where where, Scores.Change numbers,
                        boolean somebody, JsonArray drop, String run, Deed deed, String best, JsonElement go, List<String> team, JsonArray take) {}

    /** Something that is going to happen, with for whom: that is settled before anything changes. {@code by}: who did it, or null when nobody did. {@code at}: where, or null for where each player is. */
    private record Plan(Rule rule, ServerPlayer by, Vec3 at, List<ServerPlayer> to) {}

    private static List<Rule> all = List.of();
    private static final Map<String, Boolean> WAS = new HashMap<>();
    private static final Map<String, Integer> HAD = new HashMap<>();
    private static final Map<String, Long> READY = new HashMap<>();

    private Rules() {}

    static Runnable read() {
        List<Rule> out = new ArrayList<>();
        for (ModContainer mod : FabricLoader.getInstance().getAllMods()) {
            Path file = Live.find(mod, "mcforall/rules.json").orElse(null);
            if (file == null) continue;
            try (Reader in = Files.newBufferedReader(file)) {
                int i = 0;
                for (JsonElement e : JsonParser.parseReader(in).getAsJsonArray()) out.add(rule(mod.getMetadata().getId() + " " + i++, e.getAsJsonObject()));
            } catch (Exception e) {
                throw new IllegalStateException("Cannot read the MCForAll rules of mod " + mod.getMetadata().getId(), e);
            }
        }
        return () -> {
            all = List.copyOf(out);
            WAS.clear();
            HAD.clear();
        };
    }

    static Rule rule(String key, JsonObject o) {
        String event = Deed.text(o, "event");
        boolean blocks = event.equals("broken") || event.equals("placed") || event.equals("earned"), kinds = event.equals("kill") || event.equals("die");
        JsonObject none = new JsonObject();
        Scores.Change numbers = Scores.Change.of(o);
        String run = Deed.text(o, "run");
        o.add("run", com.google.gson.JsonNull.INSTANCE);   // once, and not for each player
        return new Rule(key, event, Deed.text(o, "to"), Math.max(1, (int) Math.round(Deed.number(o, "every") * 20)), Deed.number(o, "chance"), (int) Math.round(Deed.number(o, "cooldown") * 20),
                Names.items(blocks || kinds ? none : o, "of"), Names.kinds(kinds ? o : none, "of"), blocks ? Names.strings(o, "of") : List.of(), Where.of(o), numbers,
                numbers.when() != null && Stream.of(numbers.when().split("&")).anyMatch(s -> s.startsWith("score.") || s.startsWith("team.")),
                list(o, "drop"), run, Deed.of(o), Deed.text(o, "best"), o.get("go"), Names.strings(o, "team"), list(o, "take"));
    }

    private static JsonArray list(JsonObject o, String key) {
        return o.get(key).isJsonNull() ? null : o.getAsJsonArray(key);
    }

    static void register() {
        read().run();
        if (all.isEmpty() && !Live.on()) return;
        ServerPlayConnectionEvents.JOIN.register((handler, sender, server) -> server.execute(() -> {
            ServerPlayer p = handler.getPlayer();
            if (!p.hasDisconnected()) happens("join", p, p.position(), r -> true);
        }));
        ServerPlayConnectionEvents.DISCONNECT.register((handler, server) -> forget(handler.getPlayer().getUUID()));
        ServerPlayerEvents.AFTER_RESPAWN.register((before, now, alive) -> {
            if (!alive) happens("back", now, now.position(), r -> true);
        });
        ServerLivingEntityEvents.AFTER_DEATH.register(Rules::died);
        PlayerBlockBreakEvents.AFTER.register((level, player, pos, state, entity) -> {
            if (player instanceof ServerPlayer p) block("broken", p, pos, state);
        });
        ServerTickEvents.END_SERVER_TICK.register(Rules::tick);
        ServerLifecycleEvents.SERVER_STOPPED.register(server -> {
            WAS.clear();
            HAD.clear();
            READY.clear();
        });
    }

    private static void died(LivingEntity victim, DamageSource source) {
        if (victim instanceof ServerPlayer p) happens("die", p, p.position(), r -> r.kinds.none() || source.getEntity() != null && r.kinds.has(source.getEntity()));
        if (source.getEntity() instanceof ServerPlayer p && p != victim) happens("kill", p, victim.position(), r -> r.kinds.none() || r.kinds.has(victim));
    }

    /** A player broke or placed a block. */
    public static void block(String event, ServerPlayer p, BlockPos pos, BlockState state) {
        if (all.isEmpty()) return;
        Identifier id = BuiltInRegistries.BLOCK.getKey(state.getBlock());
        happens(event, p, Vec3.atCenterOf(pos), r -> r.blocks.isEmpty() || r.blocks.stream().anyMatch(n -> n.startsWith("#") ? state.is(TagKey.create(Registries.BLOCK, Identifier.parse(n.substring(1)))) : n.equals(id.toString())));
    }

    /** A player has an advancement. */
    public static void earned(ServerPlayer p, Identifier id) {
        if (!all.isEmpty() && p.connection != null) happens("earned", p, p.position(), r -> r.blocks.isEmpty() || r.blocks.contains(id.toString()));
    }

    /** A player made ("made") or used ("used") an item. */
    public static void item(String event, Player player, ItemStack stack) {
        if (!all.isEmpty() && player instanceof ServerPlayer p) happens(event, p, p.position(), r -> r.items.none() || r.items.has(stack));
    }

    /** Somebody clicked a button of a screen. {@code pay}: what it costs, taken before anything happens. False when none of them may happen now. */
    static boolean clicked(List<Rule> does, ServerPlayer p, Vec3 at, Runnable pay) {
        ServerLevel level = (ServerLevel) p.level();
        long now = level.getServer().overworld().getGameTime();
        List<Plan> plans = does.stream().filter(r -> r.where.has(level, p.position()) && r.numbers.may(level.getServer(), p) && !waits(r, p, now)).map(r -> plan(r, level.getServer(), p, at)).toList();
        if (plans.isEmpty()) return false;
        pay.run();
        plans.forEach(plan -> go(level.getServer(), plan));
        return true;
    }

    private static boolean waits(Rule r, ServerPlayer by, long now) {
        Long until = r.cooldown > 0 ? READY.get(r.key + " " + (by == null ? "" : by.getUUID())) : null;
        return until != null && until > now && until - now <= r.cooldown;
    }

    /** Which ones hold is settled before the first one changes a number. */
    private static void happens(String event, ServerPlayer p, Vec3 at, Predicate<Rule> fits) {
        if (p.isSpectator() && !event.equals("join")) return;
        ServerLevel level = (ServerLevel) p.level();
        all.stream().filter(r -> r.event.equals(event) && fits.test(r) && r.where.has(level, at) && r.numbers.may(level.getServer(), p)).map(r -> plan(r, level.getServer(), p, at)).toList()
                .forEach(plan -> go(level.getServer(), plan));
    }

    /** By the clock: in a thunderstorm the game itself calls it dark outside. These are the moments at which that changes in clear weather. Without a clock, as in the Nether, it is never day. */
    public static boolean day(Level level) {
        long time = Math.floorMod(level.getDefaultClockTime(), 24000L);
        return !level.dimensionType().hasFixedTime() && (time < 12542 || time >= 23460);
    }

    /** Whether what it asks for holds when nobody did anything: of the server, or of at least one player. */
    private static boolean may(Rule r, MinecraftServer server, List<ServerPlayer> players) {
        return r.somebody ? players.stream().anyMatch(p -> r.numbers.may(server, p)) : r.numbers.may(server, null);
    }

    private static void tick(MinecraftServer server) {
        if (!server.tickRateManager().runsNormally()) return;          // after /tick freeze the clock stands still, and it would be the same moment all the time
        long now = server.overworld().getGameTime();
        List<ServerPlayer> players = List.copyOf(server.getPlayerList().getPlayers());
        List<Plan> all = new ArrayList<>();
        for (Rule r : Rules.all) {
            switch (r.event) {
                case "every" -> {
                    if (now % r.every == 0 && may(r, server, players)) all.add(plan(r, server, null, null));
                }
                case "day", "night" -> {
                    if (now % NUMBERS == 0 && turns(r.key, day(server.overworld()) == r.event.equals("day")) && may(r, server, players)) all.add(plan(r, server, null, null));
                }
                case "when" -> {
                    if (now % NUMBERS != 0) break;
                    if (!r.somebody) {
                        if (turns(r.key, r.numbers.may(server, null))) all.add(plan(r, server, null, null));
                        break;
                    }
                    for (ServerPlayer p : players) if (turns(r.key + " " + p.getUUID(), r.numbers.may(server, p) && r.where.has((ServerLevel) p.level(), p.position()))) all.add(plan(r, server, p, p.position()));
                }
                case "enter", "leave" -> {
                    if (now % LOOK != 0) break;
                    for (ServerPlayer p : players) {
                        if (p.isSpectator() || p.isDeadOrDying()) continue;
                        boolean in = r.where.has((ServerLevel) p.level(), p.position());
                        if (turns(r.key + " " + p.getUUID(), in == r.event.equals("enter")) && r.numbers.may(server, p)) all.add(plan(r, server, p, p.position()));
                    }
                }
                case "got" -> {
                    if (now % NUMBERS != 0) break;
                    for (ServerPlayer p : players) {
                        int has = carries(p, r.items);
                        Integer had = HAD.put(r.key + " " + p.getUUID(), has);
                        if (had != null && has > had && r.where.has((ServerLevel) p.level(), p.position()) && r.numbers.may(server, p)) all.add(plan(r, server, p, p.position()));
                    }
                }
                default -> {}
            }
        }
        all.forEach(plan -> go(server, plan));
    }

    /** Whether this has become true since the last look. The first look only sees how it is. */
    private static boolean turns(String key, boolean now) {
        Boolean before = WAS.put(key, now);
        return before != null && now && !before;
    }

    private static void forget(UUID who) {
        WAS.keySet().removeIf(k -> k.endsWith(who.toString()));
        HAD.keySet().removeIf(k -> k.endsWith(who.toString()));
    }

    /** With what is on the cursor, or taking something up and putting it down would count. */
    private static int carries(ServerPlayer p, Names.Items what) {
        int n = what.has(p.containerMenu.getCarried()) ? p.containerMenu.getCarried().getCount() : 0;
        for (int i = 0; i < p.getInventory().getContainerSize(); i++) {
            ItemStack s = p.getInventory().getItem(i);
            if (!s.isEmpty() && what.has(s)) n += s.getCount();
        }
        return n;
    }

    /** For whom it is. When nobody did it, each player answers for themselves whether it is. */
    private static Plan plan(Rule r, MinecraftServer server, ServerPlayer by, Vec3 at) {
        List<ServerPlayer> to = new ArrayList<>(server.getPlayerList().getPlayers());
        switch (r.to) {
            case "all" -> {}
            case "self" -> to.removeIf(p -> by != null && p != by);
            case "team" -> to.removeIf(p -> by != null && p != by && (by.getTeam() == null || p.getTeam() != by.getTeam()));
            default -> to.removeIf(p -> !Scores.holds(server, r.to, p));
        }
        if (by == null) to.removeIf(p -> !r.numbers.may(server, p) || !r.where.has((ServerLevel) p.level(), p.position()));
        if (r.best != null) {
            boolean least = r.best.startsWith("-");
            String name = least ? r.best.substring(1) : r.best;
            ToIntFunction<ServerPlayer> has = p -> least ? -Scores.get(server, name, p) : Scores.get(server, name, p);
            to.removeIf(p -> Scores.get(server, name, p) == 0);            // who has none of it did not take part
            int most = to.stream().mapToInt(has).max().orElse(0);
            to.removeIf(p -> has.applyAsInt(p) != most);
        }
        return new Plan(r, by, at, List.copyOf(to));
    }

    private static void go(MinecraftServer server, Plan plan) {
        Rule r = plan.rule;
        ServerPlayer by = plan.by;
        long now = server.overworld().getGameTime();
        if (r.cooldown > 0) {
            if (waits(r, by, now)) return;
            READY.put(r.key + " " + (by == null ? "" : by.getUUID()), now + r.cooldown);
        }
        if (r.chance < 1 && server.overworld().getRandom().nextDouble() >= r.chance) return;
        List<ServerPlayer> to = plan.to, own = by == null || r.best != null ? to : List.of(by);
        for (ServerPlayer p : to) if (!r.team.isEmpty()) Teams.join(server, p, r.team);
        r.numbers.world(server);
        for (ServerPlayer p : own) r.numbers.player(server, p);
        for (ServerPlayer p : to) {
            if (r.take != null) Talk.take(p, r.take.get(0).getAsString(), r.take.get(1).getAsInt());
            boolean moved = !r.go.isJsonNull() && Journey.go(server, p, r.go);
            deed(r, (ServerLevel) p.level(), p, p == by && !moved ? plan.at : p.position());
            Words.tell(r.numbers.say(), p, by == null ? p : by);
            Advances.earn(p, r.numbers.earn());
            if (r.numbers.opens() != null) Menus.ask(p, r.numbers.opens());
        }
        if (r.run == null) return;
        CommandSourceStack as = server.createCommandSourceStack().withSuppressedOutput().withLevel(by == null ? server.overworld() : (ServerLevel) by.level());
        server.getCommands().performPrefixedCommand(by == null ? as : as.withEntity(by).withPosition(plan.at).withRotation(by.getRotationVector()), r.run);
    }

    private static void deed(Rule r, ServerLevel level, ServerPlayer p, Vec3 at) {
        Vec3 middle = at.equals(p.position()) ? p.getBoundingBox().getCenter() : at;
        r.deed.run(null, level, new Deed.Aim(middle, new Vec3(0, 1, 0), p), new Deed.Aim(middle, p.getLookAngle(), p), null);
        if (r.drop == null || level.getRandom().nextDouble() >= r.drop.get(3).getAsDouble()) return;
        int least = r.drop.get(1).getAsInt(), most = r.drop.get(2).getAsInt();
        ItemStack stack = Talk.stack(r.drop.get(0).getAsString(), least + level.getRandom().nextInt(most - least + 1), p);
        if ((at.equals(p.position()) || r.event.equals("clicked")) && !p.isDeadOrDying()) {
            if (!p.getInventory().add(stack) && !stack.isEmpty()) p.drop(stack, false);
        } else {
            level.addFreshEntity(new ItemEntity(level, at.x, at.y, at.z, stack));
        }
    }
}
