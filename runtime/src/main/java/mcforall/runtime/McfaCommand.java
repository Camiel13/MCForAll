package mcforall.runtime;

import com.mojang.brigadier.CommandDispatcher;
import java.util.Collection;
import net.minecraft.commands.arguments.coordinates.BlockPosArgument;
import net.minecraft.core.BlockPos;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.entity.player.Player;
import com.mojang.brigadier.arguments.BoolArgumentType;
import com.mojang.brigadier.arguments.FloatArgumentType;
import com.mojang.brigadier.arguments.IntegerArgumentType;
import com.mojang.brigadier.arguments.StringArgumentType;
import com.mojang.brigadier.context.CommandContext;
import com.mojang.brigadier.exceptions.CommandSyntaxException;
import com.mojang.brigadier.suggestion.SuggestionProvider;
import mcforall.runtime.behavior.Attack;
import mcforall.runtime.behavior.Body;
import mcforall.runtime.behavior.Mind;
import mcforall.runtime.fx.EffectDefinition;
import mcforall.runtime.fx.Bodies;
import mcforall.runtime.fx.Effects;
import mcforall.runtime.fx.FogZones;
import mcforall.runtime.fx.LightSpots;
import mcforall.runtime.fx.Scenes;
import mcforall.runtime.fx.Sounds;
import mcforall.runtime.fx.StandingEffects;
import mcforall.runtime.lab.Clock;
import mcforall.runtime.lab.Guest;
import mcforall.runtime.lab.Watch;
import mcforall.runtime.rig.Rig;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
//? if >=26.4
//~ import net.minecraft.commands.suggestions.SuggestionContext;
//~ import net.minecraft.commands.suggestions.SuggestionProviders;
//? else
import net.minecraft.commands.SharedSuggestionProvider;
//? end
import net.minecraft.commands.arguments.EntityArgument;
import net.minecraft.commands.arguments.IdentifierArgument;
import net.minecraft.commands.arguments.SlotArgument;
import net.minecraft.commands.arguments.coordinates.Vec3Argument;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.Identifier;
import net.minecraft.sounds.SoundSource;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntitySpawnReason;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.SlotAccess;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec2;
import net.minecraft.world.phys.Vec3;

import java.util.List;
import java.util.Locale;
import java.util.function.Function;
import java.util.function.Predicate;
import java.util.function.Supplier;
import java.util.stream.Stream;

import static net.minecraft.commands.Commands.argument;
import static net.minecraft.commands.Commands.literal;

/**
 * {@code /mcfa list}, {@code /mcfa play <targets> <clip>}, {@code /mcfa pose <targets> <clip> <seconds>} and
 * {@code /mcfa go <targets> <place>}, {@code /mcfa fly <targets> up|down}, {@code /mcfa flag <targets> <name> [<value>]}
 * {@code /mcfa effect <id> [<place>] [<scale>]}, {@code /mcfa fog place|remove|list}, {@code /mcfa ambient place|remove|list},
 * {@code /mcfa physics <targets> [<setting> <value>]}, {@code /mcfa push <targets> <x> <y> <z>}, {@code /mcfa place <entity> [<place>]}, {@code /mcfa remove [<targets>]}, {@code /mcfa give <entity or item> [<players> [<count>]]}, {@code /mcfa items [<page>]},
 * {@code /mcfa wild <entity> [<place>]}
 * and {@code /mcfa status}.
 */
final class McfaCommand {
    private static final SuggestionProvider<CommandSourceStack> CLIPS = names(
            c -> CarriedTypes.all().values().stream().flatMap(d -> d.clips().stream()).map(Rig.Clip::name).distinct());
    private static final SuggestionProvider<CommandSourceStack> FLAGS = names(
            c -> CarriedTypes.all().values().stream().flatMap(d -> Stream.concat(d.flags().stream(), d.life().states().stream())).distinct());

    private static final SuggestionProvider<CommandSourceStack> ATTACKS = names(
            c -> CarriedTypes.all().values().stream().flatMap(d -> d.behavior().stream()).filter(b -> b.has("cooldown") && b.has("clip") && !b.get("clip").isJsonNull()).map(b -> b.get("clip").getAsString()).distinct());

    private McfaCommand() {}

    /** What the lab asks when the mod changed, see {@link Live}. Not there in a game of its own. */
    private static com.mojang.brigadier.builder.LiteralArgumentBuilder<CommandSourceStack> live() {
        return literal("reload")
                .then(literal("out").executes(c -> {
                    int n;
                    try {
                        n = Live.out(c.getSource().getServer());
                    } catch (RuntimeException e) {
                        McForAll.LOGGER.error("[MCForAll] the mod cannot be read again", e);
                        c.getSource().sendFailure(Component.literal(String.valueOf(e.getMessage())));
                        return 0;
                    }
                    c.getSource().sendSuccess(() -> Component.literal("Out: " + n), false);
                    return n + 1;
                }))
                .then(literal("back").executes(c -> {
                    int n = Live.back(c.getSource().getServer());
                    c.getSource().sendSuccess(() -> Component.literal("Back: " + n), false);
                    return n + 1;
                }));
    }

    /** A player without a game of their own, and time that waits, see {@link Guest} and {@link Clock}. */
    private static com.mojang.brigadier.builder.LiteralArgumentBuilder<CommandSourceStack> guest() {
        return literal("guest").then(argument("what", StringArgumentType.greedyString()).executes(c -> {
            String wrong;
            try {
                wrong = Guest.act(c.getSource().getServer(), StringArgumentType.getString(c, "what"), Live.stamp().resolveSibling("guest.json"));
            } catch (java.io.IOException | RuntimeException e) {
                McForAll.LOGGER.error("[MCForAll] the guest", e);
                wrong = String.valueOf(e);
            }
            String said = wrong;
            if (said != null) c.getSource().sendFailure(Component.literal(said));
            else c.getSource().sendSuccess(() -> Component.literal("Done"), false);
            return said == null ? 1 : 0;
        }));
    }

    private static com.mojang.brigadier.builder.LiteralArgumentBuilder<CommandSourceStack> clock() {
        return literal("clock")
                .then(literal("hold").executes(c -> clock(c, () -> Clock.hold(c.getSource().getServer()))))
                .then(literal("go").executes(c -> clock(c, () -> Clock.go(c.getSource().getServer()))))
                .then(literal("left").executes(c -> clock(c, () -> {})))
                .then(literal("run").then(argument("ticks", IntegerArgumentType.integer(1)).executes(c -> clock(c, () -> Clock.run(IntegerArgumentType.getInteger(c, "ticks"))))));
    }

    private static int clock(CommandContext<CommandSourceStack> c, Runnable what) {
        what.run();
        c.getSource().sendSuccess(() -> Component.literal("Left: " + Clock.left()), false);
        return 1;
    }

    /** What the lab uses to see how creatures behave, see {@link Watch}. */
    private static com.mojang.brigadier.builder.LiteralArgumentBuilder<CommandSourceStack> watch() {
        return literal("watch")
                .then(literal("end").executes(c -> {
                    String said = Watch.end(c.getSource().getServer());
                    c.getSource().sendSuccess(() -> Component.literal("Watched: " + said), false);
                    return 1;
                }))
                .then(literal("clear").then(argument("radius", FloatArgumentType.floatArg(1)).executes(c -> {
                    int gone = Watch.clear(c.getSource().getLevel(), c.getSource().getPosition(), FloatArgumentType.getFloat(c, "radius"));
                    c.getSource().sendSuccess(() -> Component.literal("Gone: " + gone), false);
                    return gone;
                })))
                .then(literal("tick").executes(c -> {
                    int tick = Watch.tick();
                    c.getSource().sendSuccess(() -> Component.literal("Tick: " + tick), false);
                    return 1;
                }))
                .then(literal("land").then(argument("kind", StringArgumentType.word()).then(argument("radius", FloatArgumentType.floatArg(8, 60)).then(argument("seed", FloatArgumentType.floatArg(0)).executes(c -> {
                    Watch.land(c.getSource().getLevel(), StringArgumentType.getString(c, "kind"), (int) Math.floor(c.getSource().getPosition().y), (int) FloatArgumentType.getFloat(c, "radius"),
                            (int) FloatArgumentType.getFloat(c, "seed"));
                    c.getSource().sendSuccess(() -> Component.literal("Made the land"), false);
                    return 1;
                })))))
                .then(literal("begin").then(argument("targets", EntityArgument.entities()).then(argument("how", StringArgumentType.greedyString()).executes(McfaCommand::begin))));
    }

    /** {@code how}: words such as {@code radius=30 seed=1 kind=fight players=2 way=circle armor=15 tough=0 at=0,-60,24}. */
    private static int begin(CommandContext<CommandSourceStack> c) throws CommandSyntaxException {
        List<CarriedMob> all = EntityArgument.getEntities(c, "targets").stream().filter(CarriedMob.class::isInstance).map(CarriedMob.class::cast).toList();
        if (all.isEmpty()) return 0;
        java.util.Map<String, String> how = new java.util.HashMap<>();
        for (String word : StringArgumentType.getString(c, "how").split(" ")) how.put(word.substring(0, word.indexOf('=')), word.substring(word.indexOf('=') + 1));
        Function<String, Float> number = n -> Float.parseFloat(how.getOrDefault(n, "0"));
        String kind = how.getOrDefault("kind", "fight");
        double[] at = how.containsKey("at") ? Stream.of(how.get("at").split(",")).mapToDouble(Double::parseDouble).toArray() : null;
        try {
            Watch.begin(c.getSource().getLevel(), all, Live.stamp().resolveSibling("watch.jsonl"), new Watch.Scene(number.apply("radius").intValue(), number.apply("seed").intValue(), !kind.equals("calm"),
                    kind.equals("armed"), how.containsKey("guest"), Integer.parseInt(how.getOrDefault("players", "1")), how.getOrDefault("way", "mix"), number.apply("armor"), number.apply("tough"),
                    at == null ? null : new Vec3(at[0], at[1], at[2])));
        } catch (java.io.IOException e) {
            c.getSource().sendFailure(Component.literal(String.valueOf(e.getMessage())));
            return 0;
        }
        c.getSource().sendSuccess(() -> Component.literal("Watching " + all.size()), false);
        return all.size();
    }

    private static SuggestionProvider<CommandSourceStack> names(Function<CommandSourceStack, Stream<String>> known) {
        //? if >=26.4
        //~ return SuggestionProviders.serverOnly((server, c, b) -> SuggestionContext.suggest(known.apply((CommandSourceStack) c.getSource()), b));
        //? else
        return (c, b) -> SharedSuggestionProvider.suggest(known.apply(c.getSource()), b);
        //? end
    }

    private static SuggestionProvider<CommandSourceStack> ids(Supplier<Stream<Identifier>> known) {
        //? if >=26.4
        //~ return SuggestionProviders.serverOnly((server, c, b) -> SuggestionContext.suggestResource(known.get(), b));
        //? else
        return (c, b) -> SharedSuggestionProvider.suggestResource(known.get(), b);
        //? end
    }

    static void register(CommandDispatcher<CommandSourceStack> dispatcher) {
        if (Live.on()) dispatcher.register(literal("mcfa").requires(Commands.hasPermission(Commands.LEVEL_GAMEMASTERS)).then(live()).then(watch()).then(guest()).then(clock()));
        dispatcher.register(literal("mcfa").requires(Commands.hasPermission(Commands.LEVEL_GAMEMASTERS))
                .then(literal("list").executes(McfaCommand::list))
                .then(literal("play").then(argument("targets", EntityArgument.entities())
                        .then(argument("clip", StringArgumentType.word()).suggests(CLIPS)
                                .executes(c -> each(c, m -> m.play(StringArgumentType.getString(c, "clip")))))))
                .then(literal("pose").then(argument("targets", EntityArgument.entities())
                        .then(argument("clip", StringArgumentType.word()).suggests(CLIPS)
                                .then(argument("seconds", FloatArgumentType.floatArg(0))
                                        .executes(c -> each(c, m -> m.pose(StringArgumentType.getString(c, "clip"),
                                                FloatArgumentType.getFloat(c, "seconds"))))))))
                .then(literal("go").then(argument("targets", EntityArgument.entities())
                        .then(argument("place", Vec3Argument.vec3()).executes(c -> each(c, m -> m.go(Vec3Argument.getVec3(c, "place")))))))
                .then(literal("talk").then(argument("target", EntityArgument.entity()).executes(c -> talk(c, null))
                        .then(argument("page", StringArgumentType.word()).executes(c -> talk(c, StringArgumentType.getString(c, "page"))))))
                .then(literal("choose").then(argument("number", FloatArgumentType.floatArg(1, 99)).executes(c -> {
                    if (mcforall.runtime.behavior.Talk.chosen(c.getSource().getPlayerOrException(), -1, Math.round(FloatArgumentType.getFloat(c, "number")) - 1)) return 1;
                    c.getSource().sendFailure(Component.literal("There is nothing to choose, or you cannot pay for that"));
                    return 0;
                })))
                .then(literal("variant").then(argument("targets", EntityArgument.entities())
                        .then(argument("name", StringArgumentType.word()).executes(c -> each(c, m -> {
                            String name = StringArgumentType.getString(c, "name");
                            int v = m.definition().variant(name.equals("own") ? "" : name);
                            m.variant(v);
                            return v >= 0;
                        })))))
                .then(literal("home").then(argument("targets", EntityArgument.entities())
                        .executes(c -> each(c, m -> home(m, m.position())))
                        .then(argument("place", Vec3Argument.vec3()).executes(c -> each(c, m -> home(m, Vec3Argument.getVec3(c, "place")))))))
                .then(literal("number").then(argument("targets", EntityArgument.entities())
                        .then(argument("name", StringArgumentType.word()).executes(c -> number(c, null))
                                .then(argument("value", FloatArgumentType.floatArg(-1e9f, 1e9f)).executes(c -> number(c, Math.round(FloatArgumentType.getFloat(c, "value"))))))))
                .then(literal("score").then(argument("name", StringArgumentType.word()).executes(c -> score(c, null))
                        .then(argument("value", FloatArgumentType.floatArg()).executes(c -> score(c, Math.round(FloatArgumentType.getFloat(c, "value")))))))
                .then(literal("inflict").then(argument("targets", EntityArgument.entities()).executes(c -> status(c, 30, 1))
                        .then(argument("status", IdentifierArgument.id()).suggests(names(c -> Statuses.all().stream().map(Identifier::toString))).executes(c -> status(c, 30, 1))
                                .then(argument("seconds", FloatArgumentType.floatArg(0, 3600)).executes(c -> status(c, FloatArgumentType.getFloat(c, "seconds"), 1))
                                        .then(argument("level", FloatArgumentType.floatArg(1, 10)).executes(c -> status(c, FloatArgumentType.getFloat(c, "seconds"), Math.round(FloatArgumentType.getFloat(c, "level")))))))))
                .then(literal("music").then(literal("stop").executes(c -> music(c, null, List.of(c.getSource().getPlayerOrException()))).then(argument("players", EntityArgument.players()).executes(c -> music(c, null, EntityArgument.getPlayers(c, "players")))))
                        .then(argument("music", IdentifierArgument.id()).suggests(names(c -> Music.all().stream().map(Identifier::toString))).executes(c -> music(c, IdentifierArgument.getId(c, "music"), List.of(c.getSource().getPlayerOrException())))
                                .then(argument("players", EntityArgument.players()).executes(c -> music(c, IdentifierArgument.getId(c, "music"), EntityArgument.getPlayers(c, "players"))))))
                .then(literal("menu").then(argument("menu", IdentifierArgument.id()).suggests(names(c -> Menus.all().stream().map(Identifier::toString))).executes(c -> menu(c, List.of(c.getSource().getPlayerOrException())))
                        .then(argument("players", EntityArgument.players()).executes(c -> menu(c, EntityArgument.getPlayers(c, "players"))))))
                .then(literal("fly").then(argument("targets", EntityArgument.entities())
                        .then(literal("up").executes(c -> each(c, m -> m.flight() != null && fly(m, true))))
                        .then(literal("down").executes(c -> each(c, m -> m.flight() != null && fly(m, false))))))
                .then(literal("attack").then(argument("targets", EntityArgument.entities())
                        .then(argument("attack", StringArgumentType.word()).suggests(ATTACKS)
                                .executes(c -> each(c, m -> Attack.order(m, StringArgumentType.getString(c, "attack"), null)))
                                .then(argument("enemy", EntityArgument.entity()).executes(c -> {
                                    Entity who = EntityArgument.getEntity(c, "enemy");
                                    return each(c, m -> who instanceof LivingEntity e && e != m && Attack.order(m, StringArgumentType.getString(c, "attack"), e));
                                })))))
                .then(literal("mind").then(argument("targets", EntityArgument.entities())
                        .then(argument("on", BoolArgumentType.bool()).executes(c -> each(c, m -> Mind.rest(m, !BoolArgumentType.getBool(c, "on")))))))
                .then(literal("flag").then(argument("targets", EntityArgument.entities())
                        .then(argument("name", StringArgumentType.word()).suggests(FLAGS)
                                .executes(McfaCommand::getFlag)
                                .then(argument("value", BoolArgumentType.bool())
                                        .executes(c -> each(c, m -> {
                                            String name = StringArgumentType.getString(c, "name");
                                            if (!m.knowsFlag(name)) return false;
                                            m.setFlag(name, BoolArgumentType.getBool(c, "value"));
                                            return true;
                                        }))))))
                .then(literal("fog")
                        .then(literal("list").executes(McfaCommand::fogs))
                        .then(literal("remove").then(argument("name", StringArgumentType.word())
                                .suggests(names(c -> FogZones.zones(c.getLevel()).stream().map(FogZones.Zone::name)))
                                .executes(McfaCommand::removeFog)))
                        .then(literal("place").then(argument("name", StringArgumentType.word()).then(argument("fog", IdentifierArgument.id())
                                .suggests(ids(() -> FogZones.all().keySet().stream()))
                                .then(argument("from", BlockPosArgument.blockPos()).then(argument("to", BlockPosArgument.blockPos())
                                        .executes(McfaCommand::placeFog)))))))
                .then(literal("ambient")
                        .then(literal("list").executes(McfaCommand::ambients))
                        .then(literal("remove").then(argument("name", StringArgumentType.word())
                                .suggests(names(c -> StandingEffects.places(c.getLevel()).stream().map(StandingEffects.Place::name)))
                                .executes(McfaCommand::removeAmbient)))
                        .then(literal("place").then(argument("name", StringArgumentType.word()).then(argument("effect", IdentifierArgument.id())
                                .suggests(ids(() -> Effects.all().keySet().stream()))
                                .then(argument("place", Vec3Argument.vec3()).executes(c -> ambient(c, 1f, 0f))
                                        .then(argument("scale", FloatArgumentType.floatArg(0.05f, 20f)).executes(c -> ambient(c, FloatArgumentType.getFloat(c, "scale"), 0f))
                                                .then(argument("every", FloatArgumentType.floatArg(0.1f, 3600f)).executes(c -> ambient(c,
                                                        FloatArgumentType.getFloat(c, "scale"), FloatArgumentType.getFloat(c, "every"))))))))))
                .then(literal("physics").then(argument("targets", EntityArgument.entities()).executes(McfaCommand::physics)
                        .then(argument("setting", StringArgumentType.word()).suggests(names(c -> Body.SETTINGS.stream()))
                                .then(argument("value", FloatArgumentType.floatArg(0)).executes(McfaCommand::setPhysics)))))
                .then(literal("push").then(argument("targets", EntityArgument.entities())
                        .then(argument("x", FloatArgumentType.floatArg(-60, 60)).then(argument("y", FloatArgumentType.floatArg(-60, 60))
                                .then(argument("z", FloatArgumentType.floatArg(-60, 60)).executes(McfaCommand::push))))))
                .then(literal("place").then(argument("entity", IdentifierArgument.id())
                        .suggests(ids(() -> CarriedTypes.all().values().stream().map(EntityDefinition::id)))
                        .executes(c -> placeEntity(c, c.getSource().getPosition()))
                        .then(argument("place", Vec3Argument.vec3()).executes(c -> placeEntity(c, Vec3Argument.getVec3(c, "place"))))))
                .then(literal("items").executes(c -> OwnItems.show(c.getSource().getPlayerOrException(), 1))
                        .then(argument("page", FloatArgumentType.floatArg(1, 99)).executes(c -> OwnItems.show(c.getSource().getPlayerOrException(), (int) FloatArgumentType.getFloat(c, "page")))))
                .then(literal("give").then(argument("entity", IdentifierArgument.id())
                        .suggests(ids(() -> Stream.concat(CarriedTypes.all().values().stream().map(EntityDefinition::id), OwnItems.open().stream())))
                        .executes(c -> give(c, List.of(c.getSource().getPlayerOrException()), 1))
                        .then(argument("players", EntityArgument.players()).executes(c -> give(c, EntityArgument.getPlayers(c, "players"), 1))
                                .then(argument("count", FloatArgumentType.floatArg(1, 99)).executes(c -> give(c, EntityArgument.getPlayers(c, "players"), (int) FloatArgumentType.getFloat(c, "count")))
                                        .then(argument("slot", SlotArgument.slot()).executes(c -> put(c, EntityArgument.getPlayers(c, "players"), (int) FloatArgumentType.getFloat(c, "count"), SlotArgument.getSlot(c, "slot"))))))))
                .then(literal("structure").then(argument("structure", IdentifierArgument.id()).suggests(names(Plans::known)).executes(c -> Plans.put(c, c.getSource().getPosition(), 0))
                        .then(argument("place", Vec3Argument.vec3()).executes(c -> Plans.put(c, Vec3Argument.getVec3(c, "place"), 0))
                                .then(argument("turn", FloatArgumentType.floatArg(-360, 360)).executes(c -> Plans.put(c, Vec3Argument.getVec3(c, "place"), FloatArgumentType.getFloat(c, "turn")))))))
                .then(literal("wild").then(argument("entity", IdentifierArgument.id())
                        .suggests(ids(() -> CarriedTypes.all().values().stream().filter(d -> d.life().wild() != null).map(EntityDefinition::id)))
                        .executes(c -> wild(c, c.getSource().getPosition()))
                        .then(argument("place", Vec3Argument.vec3()).executes(c -> wild(c, Vec3Argument.getVec3(c, "place"))))))
                .then(literal("remove").executes(McfaCommand::removeNearest)
                        .then(argument("targets", EntityArgument.entities()).executes(c -> each(c, m -> {
                            m.discard();
                            return true;
                        }))))
                .then(literal("release").then(argument("players", EntityArgument.players()).executes(c -> {
                    var players = EntityArgument.getPlayers(c, "players");
                    players.forEach(Scenes::release);
                    c.getSource().sendSuccess(() -> Component.literal("Gave " + players.size() + " players their view and controls back"), true);
                    return players.size();
                })))
                .then(literal("status").executes(McfaCommand::status))
                .then(literal("sound").then(argument("id", IdentifierArgument.id())
                        .suggests(ids(() -> Sounds.all().stream()))
                        .executes(c -> sound(c, c.getSource().getPosition(), 1f))
                        .then(argument("place", Vec3Argument.vec3())
                                .executes(c -> sound(c, Vec3Argument.getVec3(c, "place"), 1f))
                                .then(argument("volume", FloatArgumentType.floatArg(0.05f, 4f))
                                        .executes(c -> sound(c, Vec3Argument.getVec3(c, "place"), FloatArgumentType.getFloat(c, "volume")))))))
                .then(literal("effect").then(argument("id", IdentifierArgument.id())
                        .suggests(ids(() -> Effects.all().keySet().stream()))
                        .executes(c -> effect(c, c.getSource().getPosition(), 1f))
                        .then(argument("place", Vec3Argument.vec3())
                                .executes(c -> effect(c, Vec3Argument.getVec3(c, "place"), 1f))
                                .then(literal("to").then(argument("there", Vec3Argument.vec3()).executes(c -> effect(c, Vec3Argument.getVec3(c, "place"), 1f))))
                                .then(argument("scale", FloatArgumentType.floatArg(0.05f, 20f))
                                        .executes(c -> effect(c, Vec3Argument.getVec3(c, "place"), FloatArgumentType.getFloat(c, "scale"))))))));
    }

    private static int music(CommandContext<CommandSourceStack> c, Identifier id, java.util.Collection<ServerPlayer> players) {
        if (id != null && !Music.all().contains(id)) {
            c.getSource().sendFailure(Component.literal("There is no music " + id + "; there is: " + Music.all()));
            return 0;
        }
        players.forEach(p -> Music.play(p, id));
        c.getSource().sendSuccess(() -> Component.literal(id == null ? "Music goes on as usual for " + players.size() + " players" : "Plays " + id + " for " + players.size() + " players, until /mcfa music stop"), true);
        return players.size();
    }

    private static int menu(CommandContext<CommandSourceStack> c, java.util.Collection<ServerPlayer> players) {
        Identifier id = IdentifierArgument.getId(c, "menu");
        if (!Menus.all().contains(id)) {
            c.getSource().sendFailure(Component.literal("There is no screen " + id + "; there are: " + Menus.all()));
            return 0;
        }
        players.forEach(p -> Menus.ask(p, id));
        c.getSource().sendSuccess(() -> Component.literal("Opened " + id + " for " + players.size() + " players"), true);
        return players.size();
    }

    private static int placeFog(CommandContext<CommandSourceStack> c) {
        Identifier id = IdentifierArgument.getId(c, "fog");
        String name = StringArgumentType.getString(c, "name");
        if (FogZones.get(id) == null) {
            c.getSource().sendFailure(Component.literal("There is no fog " + id + "; there are: " + FogZones.all().keySet()));
            return 0;
        }
        FogZones.place(c.getSource().getLevel(), name, id, BlockPosArgument.getBlockPos(c, "from"), BlockPosArgument.getBlockPos(c, "to"));
        c.getSource().sendSuccess(() -> Component.literal("Fog zone " + name + " is " + id), true);
        return 1;
    }

    private static int removeFog(CommandContext<CommandSourceStack> c) {
        String name = StringArgumentType.getString(c, "name");
        if (!FogZones.remove(c.getSource().getLevel(), name)) {
            c.getSource().sendFailure(Component.literal("There is no fog zone " + name + " in this world; see /mcfa fog list"));
            return 0;
        }
        c.getSource().sendSuccess(() -> Component.literal("Fog zone " + name + " removed"), true);
        return 1;
    }

    private static int fogs(CommandContext<CommandSourceStack> c) {
        Collection<FogZones.Zone> zones = FogZones.zones(c.getSource().getLevel());
        c.getSource().sendSuccess(() -> Component.literal(zones.isEmpty() ? "No fog zones in this world" : String.join("\n", zones.stream()
                .map(z -> z.name() + ": " + z.fog() + " from " + z.from().toShortString() + " to " + z.to().toShortString()).toList())), false);
        return zones.size();
    }

    private static int ambient(CommandContext<CommandSourceStack> c, float scale, float every) {
        Identifier id = IdentifierArgument.getId(c, "effect");
        String name = StringArgumentType.getString(c, "name");
        if (Effects.get(id) == null) {
            c.getSource().sendFailure(Component.literal("There is no effect " + id + "; there are: " + Effects.all().keySet()));
            return 0;
        }
        ServerLevel level = c.getSource().getLevel();
        Vec3 asked = Vec3Argument.getVec3(c, "place"), ground = mcforall.runtime.fx.Ground.at(level, asked);
        boolean out = ground != null && mcforall.runtime.fx.Ground.buried(level, asked);
        double high = ground == null ? 16 : asked.y - ground.y;
        StandingEffects.place(level, name, id, out ? ground : asked, new Vec3(0, 1, 0), scale, every);
        String where = out ? String.format(Locale.ROOT, "; that place is in a block, so it comes out of the ground above it, at y=%.1f", ground.y)
                : high > 1.5 ? String.format(Locale.ROOT, "; it hangs in the air, %s blocks above the ground", ground == null ? "more than 16" : String.format(Locale.ROOT, "%.1f", high)) : "";
        c.getSource().sendSuccess(() -> Component.literal("Effect " + id + " goes on as " + name + where), true);
        return 1;
    }

    private static int removeAmbient(CommandContext<CommandSourceStack> c) {
        String name = StringArgumentType.getString(c, "name");
        if (!StandingEffects.remove(c.getSource().getLevel(), name)) {
            c.getSource().sendFailure(Component.literal("No effect goes on as " + name + " in this world; see /mcfa ambient list"));
            return 0;
        }
        c.getSource().sendSuccess(() -> Component.literal("Effect " + name + " stopped"), true);
        return 1;
    }

    private static int ambients(CommandContext<CommandSourceStack> c) {
        Collection<StandingEffects.Place> all = StandingEffects.places(c.getSource().getLevel());
        c.getSource().sendSuccess(() -> Component.literal(all.isEmpty() ? "No effects go on in this world" : String.join("\n", all.stream()
                .map(p -> String.format(Locale.ROOT, "%s: %s at %.1f %.1f %.1f", p.name(), p.effect(), p.at().x, p.at().y, p.at().z)).toList())), false);
        return all.size();
    }

    /** The settings as they can go into {@code behavior.body(...)}. */
    private static int physics(CommandContext<CommandSourceStack> c) throws CommandSyntaxException {
        int n = 0;
        for (Entity e : EntityArgument.getEntities(c, "targets")) {
            if (!(e instanceof CarriedMob m) || m.body() == null) continue;
            c.getSource().sendSuccess(() -> Component.literal(m.definition().id() + ": body(" + m.body().describe() + ")"), false);
            n++;
        }
        if (n == 0) c.getSource().sendFailure(Component.literal("Nothing here has physics: that takes the behavior body()"));
        return n;
    }

    private static int setPhysics(CommandContext<CommandSourceStack> c) throws CommandSyntaxException {
        String name = StringArgumentType.getString(c, "setting");
        if (!Body.SETTINGS.contains(name)) {
            c.getSource().sendFailure(Component.literal("There is no setting " + name + "; there are: " + String.join(", ", Body.SETTINGS)));
            return 0;
        }
        float value = FloatArgumentType.getFloat(c, "value");
        for (Entity e : EntityArgument.getEntities(c, "targets")) if (e instanceof CarriedMob m && m.body() != null) m.body().set(name, value);
        return physics(c);
    }

    /** A blow, in blocks per second for something as heavy as stone. Works on anything that moves. */
    private static int push(CommandContext<CommandSourceStack> c) throws CommandSyntaxException {
        Vec3 v = new Vec3(FloatArgumentType.getFloat(c, "x"), FloatArgumentType.getFloat(c, "y"), FloatArgumentType.getFloat(c, "z")).scale(0.05);
        int n = 0;
        for (Entity e : EntityArgument.getEntities(c, "targets")) {
            if (e instanceof CarriedMob m && m.definition().scenery()) continue;
            e.push(v);
            e.hurtMarked = true;
            n++;
        }
        int done = n;
        if (n > 0) c.getSource().sendSuccess(() -> Component.literal(done + " pushed"), false);
        else c.getSource().sendFailure(Component.literal("Nothing here can be pushed"));
        return n;
    }

    private static EntityType<?> known(CommandContext<CommandSourceStack> c, Identifier id) {
        EntityType<?> type = CarriedTypes.type(id);
        if (type == null) c.getSource().sendFailure(Component.literal("There is no MCForAll entity " + id + "; see /mcfa list"));
        return type;
    }

    /** An item of a mod, or the one that puts an entity in the world. */
    private static int give(CommandContext<CommandSourceStack> c, Collection<ServerPlayer> players, int count) {
        return put(c, players, count, -1);
    }

    /** {@code slot}: where, as {@code /item} counts, over what was there; -1 for the first free place. */
    private static int put(CommandContext<CommandSourceStack> c, Collection<ServerPlayer> players, int count, int slot) {
        Identifier id = IdentifierArgument.getId(c, "entity");
        EntityType<?> type = OwnItems.all().containsKey(id) ? null : known(c, id);
        if (type == null && !OwnItems.all().containsKey(id)) return 0;
        int got = 0;
        for (ServerPlayer p : players) {
            ServerLevel level = (ServerLevel) p.level();
            ItemStack stack = type == null ? OwnItems.stack(id, count, level.registryAccess()) : PlacingItem.of(CarriedTypes.definition(type));
            if (type != null || slot >= 0) stack.setCount(Math.min(count, stack.getMaxStackSize()));
            if (slot >= 0) {
                SlotAccess place = p.getSlot(slot);
                if (place != null && place.set(stack)) got++;
            } else {
                if (!p.getInventory().add(stack)) p.spawnAtLocation(level, stack);
                got++;
            }
        }
        int all = got;
        if (all == 0) c.getSource().sendFailure(Component.literal(id + " does not fit in that slot"));
        else c.getSource().sendSuccess(() -> Component.literal(all + " got " + id), true);
        return all;
    }

    private static int wild(CommandContext<CommandSourceStack> c, Vec3 at) {
        EntityType<?> type = known(c, IdentifierArgument.getId(c, "entity"));
        if (type == null) return 0;
        c.getSource().sendSuccess(() -> Component.literal(Spawns.describe(CarriedTypes.definition(type), c.getSource().getLevel(), BlockPos.containing(at))), false);
        return 1;
    }

    /** Put one in the world as you would a piece of furniture: in the middle of a block, with its front to whoever asks. */
    private static int placeEntity(CommandContext<CommandSourceStack> c, Vec3 at) {
        Identifier id = IdentifierArgument.getId(c, "entity");
        ServerLevel level = c.getSource().getLevel();
        EntityType<?> type = known(c, id);
        if (type == null || PlacingItem.put(level, type, at, c.getSource().getRotation().y, EntitySpawnReason.COMMAND) == null) return 0;
        c.getSource().sendSuccess(() -> Component.literal("Placed " + id), true);
        return 1;
    }

    /** Scenery cannot be hit, so this takes away the MCForAll entity that is closest to you. */
    private static int removeNearest(CommandContext<CommandSourceStack> c) {
        Vec3 at = c.getSource().getPosition();
        CarriedMob found = c.getSource().getLevel().getEntitiesOfClass(CarriedMob.class, AABB.ofSize(at, 16, 16, 16)).stream()
                .min(java.util.Comparator.comparingDouble(m -> m.distanceToSqr(at))).orElse(null);
        if (found == null) {
            c.getSource().sendFailure(Component.literal("There is no MCForAll entity within 8 blocks"));
            return 0;
        }
        found.discard();
        c.getSource().sendSuccess(() -> Component.literal("Removed " + found.definition().id()), true);
        return 1;
    }

    /** What the effects of this world cost at this moment. */
    private static int status(CommandContext<CommandSourceStack> c) {
        ServerLevel level = c.getSource().getLevel();
        int[] light = LightSpots.state(level);
        c.getSource().sendSuccess(() -> Component.literal("lights " + light[0] + ", light changes last tick " + light[1] + " (most " + light[2] + " of "
                + LightSpots.BUDGET + "), waiting " + light[3] + "; bodies " + Bodies.count(level) + " of " + Bodies.MOST + "; rubble " + Bodies.rubble(level) + " of " + Bodies.MOST_RUBBLE
                + "; fog zones " + FogZones.zones(level).size() + "; ambient effects " + StandingEffects.places(level).size()), false);
        return 1;
    }

    /** Take off, or land on dry ground nearby. */
    private static boolean fly(CarriedMob m, boolean up) {
        if (up) {
            m.flight().takeOff();
            return true;
        }
        return m.flight().land();
    }

    /** A blast goes up; anything else goes the way that whoever asks looks. */
    private static int effect(CommandContext<CommandSourceStack> c, Vec3 at, float scale) {
        Identifier id = IdentifierArgument.getId(c, "id");
        EffectDefinition d = Effects.get(id);
        if (d == null) {
            c.getSource().sendFailure(Component.literal("There is no effect " + id + "; there are: " + Effects.all().keySet()));
            return 0;
        }
        if (c.getNodes().stream().anyMatch(n -> n.getNode().getName().equals("there"))) {
            Effects.aim(c.getSource().getLevel(), d, at, Vec3Argument.getVec3(c, "there"), scale, c.getSource().getEntity(), null);
        } else {
            boolean nobody = c.getSource().getEntity() == null && c.getSource().getRotation().equals(Vec2.ZERO);      // the console and a command block do not look anywhere
            Vec3 way = nobody || d.has(mcforall.runtime.fx.Part.Blast.class) ? new Vec3(0, 1, 0) : Vec3.directionFromRotation(c.getSource().getRotation());
            Effects.play(c.getSource().getLevel(), id, at, way, scale, c.getSource().getEntity());
        }
        c.getSource().sendSuccess(() -> Component.literal("Playing " + id), false);
        return 1;
    }

    /** As an effect plays it: with what is heard of it from far, and each time a little different. The command of the game knows nothing of that. */
    private static int sound(CommandContext<CommandSourceStack> c, Vec3 at, float volume) {
        Identifier id = IdentifierArgument.getId(c, "id");
        Sounds.play(c.getSource().getLevel(), Sounds.event(id), at, SoundSource.RECORDS, volume, 1f, p -> true);
        c.getSource().sendSuccess(() -> Component.literal("Playing " + id), false);
        return 1;
    }

    private static boolean home(CarriedMob m, Vec3 at) {
        if (m.home() == null) return false;
        m.home().place(at);
        return true;
    }

    /** A number of the player who gives the command, of their team or of the world: "score.my_mod.tasks". */
    /** Gives a status effect of a mod, or without one says which they have. */
    private static int status(CommandContext<CommandSourceStack> c, float seconds, int level) throws CommandSyntaxException {
        List<LivingEntity> who = EntityArgument.getEntities(c, "targets").stream().filter(LivingEntity.class::isInstance).map(LivingEntity.class::cast).toList();
        if (c.getNodes().stream().noneMatch(n -> n.getNode().getName().equals("status") && !(n.getNode() instanceof com.mojang.brigadier.tree.LiteralCommandNode<?>))) {
            String has = who.stream().flatMap(e -> Statuses.report(e).stream()).collect(java.util.stream.Collectors.joining(", "));
            c.getSource().sendSuccess(() -> Component.literal(has.isEmpty() ? "none" : has), false);
            return has.isEmpty() ? 0 : 1;
        }
        Statuses.Kind k = Statuses.kind(IdentifierArgument.getId(c, "status"));
        if (k == null) {
            c.getSource().sendFailure(Component.literal("There is no such status effect. There are: " + Statuses.all()));
            return 0;
        }
        int n = (int) who.stream().filter(e -> Statuses.give(e, k, Math.round(seconds * 20), level)).count();
        c.getSource().sendSuccess(() -> Component.literal(k.name() + (seconds > 0 ? " for " : " taken away from ") + n), false);
        return n;
    }

    private static int score(CommandContext<CommandSourceStack> c, Integer value) {
        String name = StringArgumentType.getString(c, "name");
        if (!Scores.is(name) || name.indexOf('.') == name.lastIndexOf('.')) {
            c.getSource().sendFailure(Component.literal("Use score, team or world, the id of a mod and a name: score.my_mod.tasks"));
            return 0;
        }
        Player who = c.getSource().getEntity() instanceof Player p ? p : null;
        if (value != null) Scores.set(c.getSource().getServer(), name, value, who);
        int now = Scores.get(c.getSource().getServer(), name, who);
        c.getSource().sendSuccess(() -> Component.literal(name + "=" + now), false);
        return Math.max(1, now);
    }

    /** "score.tasks" is that of the mod of this creature. */
    private static String whole(CarriedMob m, String name) {
        return Scores.is(name) && name.indexOf('.') == name.lastIndexOf('.') ? name.replace(".", "." + m.definition().id().getNamespace() + ".") : name;
    }

    /** What it remembers. "player.visits" is about the player who gives the command. */
    private static int number(CommandContext<CommandSourceStack> c, Integer value) throws CommandSyntaxException {
        String name = StringArgumentType.getString(c, "name");
        Player who = c.getSource().getEntity() instanceof Player p ? p : null;
        if (value != null) return each(c, m -> {
            m.number(whole(m, name), value, who);
            return true;
        });
        int count = 0;
        for (Entity e : EntityArgument.getEntities(c, "targets")) {
            if (!(e instanceof CarriedMob m)) continue;
            c.getSource().sendSuccess(() -> Component.literal(m.definition().id() + " " + name + "=" + m.number(whole(m, name), who)), false);
            count++;
        }
        if (count == 0) c.getSource().sendFailure(Component.literal("No MCForAll entity found"));
        return count;
    }

    private static int getFlag(CommandContext<CommandSourceStack> c) throws CommandSyntaxException {
        String name = StringArgumentType.getString(c, "name");
        int count = 0;
        for (Entity e : EntityArgument.getEntities(c, "targets")) {
            if (e instanceof CarriedMob m) {
                boolean value = m.flag(name);
                c.getSource().sendSuccess(() -> Component.literal(m.definition().id() + " " + name + "=" + value), false);
                count++;
            }
        }
        if (count == 0) c.getSource().sendFailure(Component.literal("No MCForAll entity found"));
        return count;
    }

    private static int list(CommandContext<CommandSourceStack> c) {
        for (EntityDefinition d : CarriedTypes.all().values()) {
            c.getSource().sendSuccess(() -> Component.literal(d.id() + ": "
                    + String.join(", ", d.clips().stream().map(Rig.Clip::name).toList())), false);
        }
        return CarriedTypes.all().size();
    }

    private static int talk(CommandContext<CommandSourceStack> c, String page) throws CommandSyntaxException {
        if (EntityArgument.getEntity(c, "target") instanceof CarriedMob m && mcforall.runtime.behavior.Talk.open(m, c.getSource().getPlayerOrException(), page)) return 1;
        c.getSource().sendFailure(Component.literal("It has no such page, no conversation at all, or none for you now"));
        return 0;
    }

    private static int each(CommandContext<CommandSourceStack> c, Predicate<CarriedMob> action) throws CommandSyntaxException {
        int done = 0;
        for (Entity e : EntityArgument.getEntities(c, "targets")) {
            if (e instanceof CarriedMob m && action.test(m)) done++;
        }
        if (done == 0) {
            c.getSource().sendFailure(Component.literal("No MCForAll entity here can do that; see /mcfa list"));
        } else {
            int n = done;
            c.getSource().sendSuccess(() -> Component.literal(n + " changed"), false);
        }
        return done;
    }
}
