package mcforall.runtime.fx;

import mcforall.runtime.behavior.Words;
import mcforall.runtime.behavior.Names;
import net.fabricmc.fabric.api.networking.v1.ServerPlayNetworking;
import net.minecraft.core.Holder;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.network.protocol.game.ClientboundSetActionBarTextPacket;
import net.minecraft.network.protocol.game.ClientboundSetSubtitleTextPacket;
import net.minecraft.network.protocol.game.ClientboundSetTitleTextPacket;
import net.minecraft.network.protocol.game.ClientboundSetTitlesAnimationPacket;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.effect.MobEffect;
import net.minecraft.world.effect.MobEffectInstance;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntityTypes;
import net.minecraft.world.entity.LightningBolt;
import net.minecraft.world.phys.Vec3;

import java.util.Comparator;
import java.util.List;
import java.util.function.Predicate;
import java.util.function.Supplier;
import java.util.stream.IntStream;

/**
 * Plays the parts of an effect, each at its own moment: in the world, and on the screens of players. The server decides who sees what and how strong, once for Java and
 * for Bedrock, so that both get the same.
 */
public final class Stage {
    private static final int LIT = 3;                    // ticks between two lights of something that moves

    /** Where the effect is, and the way it goes. */
    public record Spot(Vec3 at, Vec3 way) {}

    private Stage() {}

    /**
     * {@code where}: null when it is gone; then nothing more begins. {@code moves}: whether that place changes, as in a clip. {@code length}: how long the effect goes on.
     * {@code on}: the entity that it goes along with, or null. {@code about}: for which players it is, see {@link Part.Screen}. {@code to}: who may see it at all.
     */
    public static void play(ServerLevel level, EffectDefinition d, Supplier<Spot> where, boolean moves, float scale, float length, Entity source, Entity on,
                            Predicate<ServerPlayer> about, Predicate<ServerPlayer> to) {
        List<Part> parts = d.parts();
        long turn = Scenes.turn();
        Scenes.Cast cast = new Scenes.Cast();
        // Rubble is made of the blocks that a blast of the same moment takes away, and who takes part in a scene has to be known first
        IntStream.range(0, parts.size()).boxed().sorted(Comparator.comparing(i -> parts.get(i) instanceof Part.Blast ? 2 : parts.get(i) instanceof Part.Safe ? 0 : 1)).forEach(i -> {
            Part p = parts.get(i);
            Effects.later(level, p.start(), () -> {
                Spot spot = where.get();
                if (spot == null) return;
                switch (p) {
                    case Part.Glow g -> {
                        if (moves) shine(level, g, where, scale, Math.max(g.seconds(), length - g.start()));
                        else LightSpots.shine(level, spot.at().add(spot.way().scale(g.ahead() * scale + 0.5)), g.level(), Math.max(1, Math.round(g.seconds() * 20)), true);
                    }
                    case Part.Blast b -> Effects.blast(level, b, spot.at().add(spot.way().scale(0.3)), scale, source);
                    case Part.Land l -> Lands.turn(level, l, spot.at(), scale);
                    case Part.Rubble r -> Rubble.scatter(level, r, spot.at(), spot.way(), scale);
                    case Part.Force f -> Forces.blow(level, f, where, scale, source, f.seconds() == 0 ? 0 : moves ? Math.max(f.seconds(), length - f.start()) : f.seconds());
                    case Part.Bolt b -> {
                        LightningBolt bolt = new LightningBolt(EntityTypes.LIGHTNING_BOLT, level);
                        bolt.setVisualOnly(true);
                        bolt.setPos(spot.at().x, spot.at().y, spot.at().z);
                        level.addFreshEntity(bolt);
                    }
                    case Part.Screen s -> screen(level, d, i, s, spot, scale, source, on, about, to, cast, turn);
                }
            });
        });
    }

    private static void shine(ServerLevel level, Part.Glow g, Supplier<Spot> where, float scale, float left) {
        Spot spot = where.get();
        if (spot == null || left <= 0) return;
        LightSpots.shine(level, spot.at().add(spot.way().scale(g.ahead() * scale)), g.level(), LIT + 2, false);
        Effects.later(level, LIT / 20f, () -> shine(level, g, where, scale, left - LIT / 20f));
    }

    private static void screen(ServerLevel level, EffectDefinition d, int index, Part.Screen p, Spot spot, float scale, Entity source, Entity on, Predicate<ServerPlayer> about, Predicate<ServerPlayer> to,
                               Scenes.Cast cast, long turn) {
        float yaw = heading(spot, source, on);
        if (d.has(Part.Camera.class)) Scenes.began(new Scenes.Begun(level, d, index, p, spot.at(), yaw, scale, on, to, cast, level.getServer().getTickCount(), turn));
        if (p instanceof Part.Safe) cast.begin();
        for (ServerPlayer player : List.copyOf(level.players())) {
            // What shakes and lights up is about what they see; everything else is about where they are
            double far = p instanceof Part.Shake || p instanceof Part.Flash ? Scenes.away(player, spot.at()) : player.getEyePosition().distanceTo(spot.at()), reach = p.radius() * Math.max(scale, 0.1);
            Boolean in = p instanceof Part.Safe ? null : cast.has(player, p);
            if (Scenes.released(player, turn) || !to.test(player) || (in != null ? !in : reach > 0 ? far > reach : !about.test(player))) continue;
            if (p instanceof Part.Safe) {
                cast.add(player);
                if (d.has(Part.Camera.class)) Scenes.take(player, turn);
            }
            float strength = switch (p) {
                case Part.Shake s -> shake(s, scale, reach > 0 ? 1 - far / reach : 1);
                case Part.Flash f -> flash(f, spot.at(), reach > 0 ? 1 - far / reach : 1, Scenes.view(player));
                default -> 1;
            };
            if (strength >= 0.02f) begin(level, player, d, index, p, spot.at(), yaw, scale, strength, on, 0);
        }
    }

    /** Lets a part begin for one player. {@code yaw}: which way ahead is, or NaN for away from them. {@code late}: how many seconds ago it began for the others. */
    static void begin(ServerLevel level, ServerPlayer player, EffectDefinition d, int index, Part.Screen p, Vec3 at, float yaw, float scale, float strength, Entity on, float late) {
        switch (p) {
            case Part.Haze h -> FogZones.veil(player, Part.id(h.fog()), h.seconds() - late);
            case Part.Sense s -> sense(level, player, s);
            case Part.Title t -> title(player, t);
            case Part.Safe s -> {
                if (Effects.plays(player) || Effects.other().knows(player)) Scenes.protect(player, s.seconds() - late);     // who sees nothing of a scene can walk away
            }
            default -> {
                float ahead = p instanceof Part.Camera c && c.ofViewer() ? player.getYRot() : Float.isNaN(yaw) ? toward(at.subtract(player.position())) : yaw;
                boolean plays = Effects.plays(player), knows = !plays && Effects.other().knows(player);
                if (p instanceof Part.Camera c && (plays || knows)) Scenes.film(player, c, at, ahead, scale, on, late);
                if (plays) {
                    Scenes.watches(player, Scenes.lasts(p) - late);
                    ServerPlayNetworking.send(player, new PartPayload(d.id(), index, at, ahead, scale, strength, on == null ? 0 : on.getId() + 1, late));
                } else if (knows) {
                    Effects.other().screen(player, d, p, at, ahead, scale, strength, on, late);
                } else if (p instanceof Part.Toast t) {
                    String language = player.clientInformation().language(), title = Words.in(t.title(), language), text = Words.in(t.text(), language);
                    player.connection.send(new ClientboundSetActionBarTextPacket(Component.literal(text.isEmpty() ? title : title + ": " + text)));
                }
            }
        }
    }

    /** Which way ahead is, in degrees: where it goes, else where whoever does it looks, else NaN: away from the player. */
    private static float heading(Spot spot, Entity source, Entity on) {
        if (spot.way().horizontalDistance() >= 0.3) return toward(spot.way());
        Entity who = on != null ? on : source;
        return who != null ? who.getYRot() : Float.NaN;
    }

    private static float toward(Vec3 way) {
        return (float) Math.toDegrees(Math.atan2(-way.x, way.z));
    }

    /** How hard the camera shakes. {@code near}: 1 at the place itself, 0 where it ends. */
    static float shake(Part.Shake s, float scale, double near) {
        return (float) (s.strength() * Math.min(scale, 2) * near * near);
    }

    /** How bright a flash is, 0 to 1. Who looks away from it sees less of it. */
    static float flash(Part.Flash f, Vec3 at, double near, CameraPath.Pose view) {
        Vec3 to = at.subtract(view.at());
        double facing = to.lengthSqr() < 1 ? 1 : 0.6 + 0.4 * Math.max(0, to.normalize().dot(view.ahead(1).subtract(view.at())));
        return (float) Math.min(1, f.strength() * Math.sqrt(near) * facing);
    }

    /** Effects of the game itself, without their icon: every client knows them, and takes them away in time. */
    private static void sense(ServerLevel level, ServerPlayer player, Part.Sense s) {
        int ticks = Math.max(1, Math.round(s.seconds() * 20));
        if (s.what().equals("frost")) {
            frost(level, player, Math.round(s.strength() * (player.getTicksRequiredToFreeze() - 1)), ticks);
            return;
        }
        MobEffect effect = Names.value(BuiltInRegistries.MOB_EFFECT, Identifier.withDefaultNamespace(s.what()), "status effect");
        if (effect == null) return;
        Holder<MobEffect> kind = BuiltInRegistries.MOB_EFFECT.wrapAsHolder(effect);
        boolean blinks = s.what().equals("night_vision");       // in its last ten seconds, so it gets those as well and loses them
        player.addEffect(new MobEffectInstance(kind, ticks + (blinks ? 220 : 0), 0, false, false, false));
        if (blinks) {
            Effects.later(level, s.seconds(), () -> {
                MobEffectInstance now = player.getEffect(kind);
                if (now != null && !now.showIcon() && now.getDuration() <= 221) player.removeEffect(kind);
            });
        }
    }

    private static void frost(ServerLevel level, ServerPlayer player, int frozen, int left) {
        if (left <= 0 || player.isRemoved() || player.level() != level) return;
        player.setTicksFrozen(Math.max(player.getTicksFrozen(), frozen));
        Effects.later(level, 0.05f, () -> frost(level, player, frozen, left - 1));
    }

    private static void title(ServerPlayer player, Part.Title t) {
        String language = player.clientInformation().language(), text = Words.in(t.text(), language), under = Words.in(t.under(), language), bar = Words.in(t.bar(), language);
        if (!text.isEmpty() || !under.isEmpty()) {
            player.connection.send(new ClientboundSetTitlesAnimationPacket(Math.round(t.into() * 20), Math.round(t.hold() * 20), Math.round(t.out() * 20)));
            player.connection.send(new ClientboundSetSubtitleTextPacket(words(under, t.color())));
            player.connection.send(new ClientboundSetTitleTextPacket(words(text.isEmpty() ? " " : text, t.color())));        // without one the smaller words do not show
        }
        if (!bar.isEmpty()) player.connection.send(new ClientboundSetActionBarTextPacket(words(bar, t.color())));
    }

    private static Component words(String text, int color) {
        return Component.literal(text).withStyle(style -> style.withColor(color));
    }
}
