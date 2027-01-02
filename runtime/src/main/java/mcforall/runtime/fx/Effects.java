package mcforall.runtime.fx;

import com.google.gson.JsonParser;
import mcforall.runtime.Live;
import mcforall.runtime.McForAll;
import mcforall.runtime.lab.Guest;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;
import net.fabricmc.fabric.api.networking.v1.PayloadTypeRegistry;
import net.fabricmc.fabric.api.networking.v1.ServerPlayNetworking;
import net.fabricmc.loader.api.FabricLoader;
import net.fabricmc.loader.api.ModContainer;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.sounds.SoundEvent;
import net.minecraft.sounds.SoundSource;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.level.Explosion;
import net.minecraft.world.level.ExplosionDamageCalculator;
import net.minecraft.world.level.ServerExplosion;
import net.minecraft.world.level.gamerules.GameRules;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;

import java.io.Reader;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import java.util.WeakHashMap;
import java.util.function.Predicate;
import java.util.function.Supplier;
import java.util.stream.Stream;

/** Plays effects from the server: {@code Effects.play(level, id, place, forward, scale, source)}. */
public final class Effects {
    private static final double SEEN = 128;
    private static final float ALONG = 0.25f;            // seconds that a stream stays at one place, for who cannot follow it
    private static final double LIES = 0.03;             // blocks before a block, as in export/effects.py
    private static final int MOST_FACES = 60;            // each is a packet
    private static final Map<Identifier, EffectDefinition> ALL = new TreeMap<>();
    private static final Map<ServerLevel, List<Later>> LATER = new WeakHashMap<>();

    /** Shows an effect to a player without this mod: the Geyser bridge fills it in for Bedrock players. */
    public interface Other {
        Other NONE = (player, effect, emitter, at, forward, scale, length, line) -> {};

        /** Whether this is a player whom it shows things to. */
        default boolean knows(ServerPlayer player) {
            return false;
        }

        /** {@code line}: how long this piece of a line is, or 0 for what is no line. */
        void show(ServerPlayer player, EffectDefinition effect, int emitter, Vec3 at, Vec3 forward, float scale, float length, float line);

        /**
         * The part of a picture on the ground that lies on one top or side of a block. {@code at}: the middle of that rectangle. {@code middle}: that of the picture. {@code part}: how much of it
         * is left there, from 0 to 1.
         */
        default void lie(ServerPlayer player, EffectDefinition effect, int emitter, Surface.Face face, Vec3 at, Vec3 middle, float part, float scale) {}

        /** A piece of a picture on a wall or a ceiling, square to an {@code axis} of the world. */
        default void hang(ServerPlayer player, EffectDefinition effect, int emitter, int axis, AABB box, Vec3 at, Vec3 middle, float part, float scale) {}

        /** A part of an effect that begins on the screen of this player now, or {@code late} seconds ago, see {@link PartPayload}. */
        default void screen(ServerPlayer player, EffectDefinition effect, Part.Screen part, Vec3 at, float yaw, float scale, float strength, Entity on, float late) {}

        /** Gives everything back that {@link #screen} took, now. */
        default void release(ServerPlayer player) {}

        /** A new scene takes over: lets go of what the old one held, but its picture stays. */
        default void take(ServerPlayer player) {}

        /** Where somebody hangs whom a creature holds, from its own place and turned as it is. Null: that is over. */
        default void hangs(ServerPlayer player, Entity who, Vec3 there) {}

        /** Go from one fog to another; null is clear air. */
        default void fog(ServerPlayer player, FogDefinition from, FogDefinition to) {}
    }

    public static Other other() {
        return other;
    }

    /** Tells who sees it without this mod where this one hangs in its claws: there somebody on a creature sits in its middle. */
    public static void hangs(mcforall.runtime.CarriedMob mob, Entity who, boolean on) {
        if (other == Other.NONE || !(mob.level() instanceof ServerLevel level)) return;
        Vec3 off = who.position().subtract(mob.position()).yRot((float) Math.toRadians(mob.yBodyRot));
        for (ServerPlayer p : level.players()) if (other.knows(p) && (p == who || p.distanceToSqr(mob) < SEEN * SEEN)) other.hangs(p, who, on ? off : null);
    }

    private static volatile Other other = Other.NONE;

    private record Later(long at, Runnable run) {}

    private static final ExplosionDamageCalculator ONLY_BLOCKS = new ExplosionDamageCalculator() {
        @Override
        public boolean shouldDamageEntity(Explosion explosion, Entity entity) {
            return false;
        }

        @Override
        public float getKnockbackMultiplier(Entity entity) {
            return 0f;
        }
    };

    private Effects() {}

    /** Reads all effects, sounds and fogs of the mods; they count when what it returns has run. */
    public static Runnable read() {
        Map<Identifier, EffectDefinition> all = new TreeMap<>();
        for (ModContainer mod : FabricLoader.getInstance().getAllMods()) {
            Path dir = Live.find(mod, "mcforall/effects").orElse(null);
            if (dir == null) continue;
            try (Stream<Path> files = Files.list(dir)) {
                for (Path file : files.filter(f -> f.toString().endsWith(".json")).sorted().toList()) {
                    try (Reader in = Files.newBufferedReader(file)) {
                        EffectDefinition d = EffectDefinition.parse(JsonParser.parseReader(in).getAsJsonObject());
                        all.put(d.id(), d);
                    }
                }
            } catch (Exception e) {
                throw new IllegalStateException("Cannot read the MCForAll effects of mod " + mod.getMetadata().getId(), e);
            }
        }
        Runnable sounds = Sounds.read(), fogs = FogZones.read();
        return () -> {
            ALL.clear();
            ALL.putAll(all);
            sounds.run();
            fogs.run();
        };
    }

    public static void register() {
        read().run();
        Scenes.register();
        PayloadTypeRegistry.clientboundPlay().register(EffectPayload.TYPE, EffectPayload.CODEC);
        PayloadTypeRegistry.clientboundPlay().register(EffectFromPayload.TYPE, EffectFromPayload.CODEC);
        PayloadTypeRegistry.clientboundPlay().register(PartPayload.TYPE, PartPayload.CODEC);
        PayloadTypeRegistry.clientboundPlay().register(PlacesPayload.TYPE, PlacesPayload.CODEC);
        ServerTickEvents.END_LEVEL_TICK.register(level -> {
            LightSpots.tick(level);
            Bodies.tick(level);
            StandingEffects.tick(level);
            due(level).forEach(Runnable::run);
        });
        ServerLifecycleEvents.SERVER_STOPPED.register(server -> {
            LATER.clear();
            Scenes.clear();
        });
    }

    /** Takes out what has to happen now, in the order in which it was asked for. */
    private static List<Runnable> due(ServerLevel level) {
        List<Later> all = LATER.get(level);
        if (all == null || all.isEmpty()) return List.of();
        List<Runnable> due = new ArrayList<>();
        int stays = 0;
        for (Later l : all) {
            if (level.getGameTime() >= l.at()) due.add(l.run());
            else all.set(stays++, l);
        }
        all.subList(stays, all.size()).clear();
        return due;
    }

    public static Map<Identifier, EffectDefinition> all() {
        return Collections.unmodifiableMap(ALL);
    }

    public static EffectDefinition get(Identifier id) {
        return ALL.get(id);
    }

    public static void others(Other show) {
        other = show;
    }

    /** Whether this player's own client plays effects, clips and their sounds. */
    public static boolean plays(ServerPlayer player) {
        return Guest.hears(player, EffectPayload.TYPE);
    }

    /** Play an effect. {@code forward}: the way it goes, up for a blast. {@code source}: who caused it, or null. */
    public static boolean play(ServerLevel level, Identifier id, Vec3 at, Vec3 forward, float scale, Entity source) {
        EffectDefinition d = ALL.get(id);
        if (d == null) {
            McForAll.LOGGER.warn("[MCForAll] there is no effect {}", id);
            return false;
        }
        return play(level, d, at, forward, scale, source);
    }

    static boolean play(ServerLevel level, EffectDefinition d, Vec3 at, Vec3 forward, float scale, Entity source) {
        return play(level, d, at, forward, 0, scale, source, null, null, d.length());
    }

    /** Out of a place on a creature: {@code place} is the name of its locator, and players see it come out of there as they see the creature. {@code to}: how far its lines go, or null for as they
     * were drawn, along {@code forward}. */
    public static void out(ServerLevel level, EffectDefinition d, Vec3 from, Vec3 forward, Vec3 to, Entity source, String place) {
        play(level, d, from, to == null ? forward : to.subtract(from), to == null ? 0 : (float) to.distanceTo(from), 1f, source, null, null, d.length(), place);
    }

    /** From one place to another: what has lines, such as a flash of lightning or a ray, reaches to there. */
    public static boolean aim(ServerLevel level, EffectDefinition d, Vec3 from, Vec3 to, float scale, Entity source, Predicate<ServerPlayer> only) {
        return play(level, d, from, to.subtract(from), (float) (to.distanceTo(from) / scale), scale, source, only, null, d.length());
    }

    /**
     * {@code reach}: how far its lines go, or 0 for as they were drawn. {@code only}: who of the players nearby gets it, or null for all. {@code on}: it goes along with the middle of
     * this one, or null. {@code length}: how long its streams go on.
     */
    public static boolean play(ServerLevel level, EffectDefinition d, Vec3 at, Vec3 forward, float reach, float scale, Entity source, Predicate<ServerPlayer> only, Entity on, float length) {
        return play(level, d, at, forward, reach, scale, source, only, on, length, null);
    }

    private static boolean play(ServerLevel level, EffectDefinition d, Vec3 at, Vec3 forward, float reach, float scale, Entity source, Predicate<ServerPlayer> only, Entity on, float length, String place) {
        Predicate<ServerPlayer> to = only == null ? p -> true : only;
        Identifier id = d.id();
        mcforall.runtime.lab.Watch.effect(id, at);
        Vec3 way = forward.lengthSqr() < 1e-6 ? new Vec3(0, 1, 0) : forward.normalize();
        int seed = level.getRandom().nextInt(1 << 20);
        Vec3 ahead = Spots.ahead(way, on != null ? on : source);
        float yaw = d.spotted() && way.horizontalDistance() < 0.3 ? (float) Math.toDegrees(Math.atan2(-ahead.x, ahead.z)) : Float.NaN;
        double heard = Math.max(SEEN, Sounds.carries(d.sounds()));               // what is loud is heard from further than it is seen, and has to fade away and not stop
        for (ServerPlayer player : around(level, at, heard, to)) {
            if (plays(player)) {
                EffectPayload shown = new EffectPayload(id, at, way, reach, scale, length, seed, on == null ? 0 : on.getId() + 1, yaw);
                if (place != null && source != null && Guest.hears(player, EffectFromPayload.TYPE)) ServerPlayNetworking.send(player, new EffectFromPayload(source.getId(), place, shown));
                else ServerPlayNetworking.send(player, shown);
            }
        }
        for (int i = 0; i < d.emitters().size(); i++) {
            int emitter = i;
            EffectDefinition.Emitter e = d.emitters().get(i);
            float lasts = e.length() < 0 ? length : e.length();
            Vec3 off = e.more().there() ? way.scale((reach > 0 ? reach : d.reach()) * scale) : Vec3.ZERO;
            if (e.more().spots() != null) {
                later(level, e.start(), () -> marks(level, d, emitter, on == null ? at : middle(on), way, ahead, scale, to));
                continue;
            }
            later(level, e.start(), () -> around(level, on == null ? at : middle(on), to.and(p -> !plays(p))).forEach(p -> {
                if (e.paths().length == 0) {
                    boolean along = on != null && e.burst() == 0;
                    for (float t = 0; t == 0 || along && t < lasts - 0.01f; t += ALONG) {
                        float left = along ? Math.min(ALONG, lasts - t) : lasts;
                        later(level, t, () -> {
                            if (on == null || !on.isRemoved()) show(p, d, emitter, (on == null ? at : middle(on)).add(off), way, scale, left, 0);
                        });
                    }
                    return;
                }
                line(p, d, emitter, seed + Math.round(e.start() * 20), on == null ? at : middle(on), way, scale, reach);
            }));
        }
        for (EffectDefinition.Cue cue : d.sounds()) later(level, cue.at(), () -> sound(level, cue, on == null ? at : middle(on), to));
        Stage.play(level, d, () -> on == null ? new Stage.Spot(at, way) : on.isRemoved() ? null : new Stage.Spot(middle(on), way), on != null, scale, length, source, on,
                only != null ? only : p -> about(p, source) || p == on, to);
        return true;
    }

    private static void marks(ServerLevel level, EffectDefinition d, int emitter, Vec3 at, Vec3 way, Vec3 ahead, float scale, Predicate<ServerPlayer> to) {
        List<ServerPlayer> players = around(level, at, to.and(p -> !plays(p)));
        if (players.isEmpty()) return;
        for (Vec3 spot : Spots.of(level, d.emitters().get(emitter), at, ahead, scale)) for (ServerPlayer p : players) show(p, d, emitter, spot, way, scale, d.length(), 0);
    }

    private static void line(ServerPlayer player, EffectDefinition d, int emitter, int seed, Vec3 at, Vec3 way, float scale, float reach) {
        for (Piece piece : Piece.of(d.emitters().get(emitter), seed, at, way, scale, reach)) show(player, d, emitter, piece.at(), piece.way(), scale, d.length(), piece.length());
    }

    /** The lines, and the marks ahead, of an effect that comes out of a creature. The client of Bedrock plays the rest by itself, but no animation can hold those. {@code where}: null when it is over. */
    public static void lines(ServerLevel level, EffectDefinition d, Supplier<Stage.Spot> where) {
        int seed = level.getRandom().nextInt(1 << 20);
        for (int i = 0; i < d.emitters().size(); i++) {
            int emitter = i;
            EffectDefinition.Emitter e = d.emitters().get(i);
            if (e.more().spots() != null) later(level, e.start(), () -> {
                Stage.Spot spot = where.get();
                if (spot != null) marks(level, d, emitter, spot.at(), spot.way(), Spots.ahead(spot.way(), null), 1, p -> true);
            });
            if (e.paths().length > 0) later(level, e.start(), () -> {
                Stage.Spot spot = where.get();
                if (spot != null) around(level, spot.at(), p -> !plays(p)).forEach(p -> line(p, d, emitter, seed + Math.round(e.start() * 20), spot.at(), spot.way(), 1, 0));
            });
        }
    }

    /** Whether something that this one does is about a player: it is them, or they ride it. */
    public static boolean about(ServerPlayer player, Entity source) {
        return source != null && (player == source || source.getControllingPassenger() == player);
    }

    /** Lets the particles, sounds and light of an effect go along with somebody. It stops after so many seconds, when they are gone, or when you run what this returns. */
    public static Runnable follow(Entity who, EffectDefinition d, Vec3 way, float scale, double seconds, Predicate<ServerPlayer> to) {
        boolean[] stopped = {false};
        along(who, d, way, scale, Math.round(seconds * 20), 0, to, stopped);
        return () -> stopped[0] = true;
    }

    private static void along(Entity who, EffectDefinition d, Vec3 way, float scale, long left, long age, Predicate<ServerPlayer> to, boolean[] stopped) {
        if (stopped[0] || left <= 0 || who.isRemoved() || !(who.level() instanceof ServerLevel level)) return;
        int round = Math.max(2, Math.round(d.length() * 20));
        if (age % round == 0) play(level, d.quiet(), middle(who), way, 0, scale, null, to, who, Math.min(round, left) / 20f);
        if (d.light() > 0 && age % 3 == 0) LightSpots.shine(level, middle(who), d.light(), 5, false);
        later(level, 0.05f, () -> along(who, d, way, scale, left - 1, age + 1, to, stopped));
    }

    public static Vec3 middle(Entity e) {
        return e.position().add(0, e.getBbHeight() / 2, 0);
    }

    private static List<ServerPlayer> around(ServerLevel level, Vec3 at, Predicate<ServerPlayer> to) {
        return around(level, at, SEEN, to);
    }

    private static List<ServerPlayer> around(ServerLevel level, Vec3 at, double within, Predicate<ServerPlayer> to) {
        return level.players().stream().filter(p -> Scenes.away(p, at) < within && to.test(p)).toList();
    }

    /** To a player without this mod: by the bridge to Bedrock, or with the particles of the game. */
    private static void show(ServerPlayer player, EffectDefinition d, int emitter, Vec3 at, Vec3 way, float scale, float length, float line) {
        EffectDefinition.Emitter e = d.emitters().get(emitter);
        if (e.marks() && other.knows(player)) lie(player, d, emitter, e, at, way, scale, length);
        else if (other.knows(player)) other.show(player, d, emitter, at, way, scale, length, line);
        else PlainParticles.show(player, d, emitter, at, way, scale, length);
    }

    /** A picture on the ground: whole on a floor, and else a piece for every top and side of a block that is under it. */
    private static void lie(ServerPlayer player, EffectDefinition d, int emitter, EffectDefinition.Emitter e, Vec3 at, Vec3 way, float scale, float length) {
        double half = e.widest() * scale / 2;
        Surface ground = e.facing().equals("surface") ? Surface.near(player.level(), at, half, e.swims()) : Surface.under(player.level(), at, half, e.swims());
        if (ground == null) return;
        Frame frame = ground.frame();
        if (frame.floor() && ground.level() || !e.lies()) {
            other.show(player, d, emitter, frame.floor() ? new Vec3(at.x, ground.floor(), at.z) : at, way, scale, length, 0);
            return;
        }
        for (Surface.Face f : ground.closed(LIES, MOST_FACES)) {
            if (f.axis() != 1 && e.more().runs()) continue;             // Bedrock cannot let a picture go on around an edge: there a stain ends at it
            Vec3 middle = f.box().getCenter();
            float part = (float) ground.share(middle.y, half);
            if (part < 0.03f) continue;
            Vec3 lies = middle.add(f.axis() == 0 ? f.way() * LIES : 0, f.axis() == 1 ? LIES : 0, f.axis() == 2 ? f.way() * LIES : 0);
            if (frame.floor()) other.lie(player, d, emitter, f, lies, at, part, scale);
            else if (f.axis() == 1) other.hang(player, d, emitter, frame.axis(1), frame.out(f.box()), frame.out(lies.x, lies.y, lies.z), at, part, scale);
        }
    }

    /** A sound for players whose own client does not play it. */
    public static void sound(ServerLevel level, EffectDefinition.Cue cue, Vec3 at) {
        sound(level, cue, at, p -> true);
    }

    private static void sound(ServerLevel level, EffectDefinition.Cue cue, Vec3 at, Predicate<ServerPlayer> to) {
        SoundEvent sound = cue.range() > 0 ? SoundEvent.createFixedRangeEvent(cue.sound(), cue.range()) : SoundEvent.createVariableRangeEvent(cue.sound());
        Sounds.play(level, sound, at, SoundSource.NEUTRAL, cue.volume(), cue.pitch(), to.and(p -> !plays(p)));
    }

    /** Do something after a number of seconds, on the server thread. */
    public static void later(ServerLevel level, float seconds, Runnable run) {
        int ticks = Math.round(seconds * 20);
        if (ticks <= 0) run.run();
        else LATER.computeIfAbsent(level, l -> new ArrayList<>()).add(new Later(level.getGameTime() + ticks, run));
    }

    /** From its feet, or for something large from this far inside its side: a blast against the chest of a dragon is far from its feet. */
    private static final double LARGE = 1;

    static void blast(ServerLevel level, Part.Blast blast, Vec3 at, float scale, Entity source) {
        double radius = blast.radius() * scale;
        LivingEntity owner = source instanceof LivingEntity l ? l : null;
        DamageSource damage = level.damageSources().explosion(source, owner);
        for (Entity e : level.getEntities(source, AABB.ofSize(at, radius * 2, radius * 2, radius * 2))) {
            double far = Math.min(Math.sqrt(e.distanceToSqr(at)), Math.sqrt(e.getBoundingBox().distanceToSqr(at)) + LARGE) / radius;
            if (far >= 1 || e.isSpectator() || e instanceof net.minecraft.world.entity.player.Player p && p.isCreative() || source != null && (e.isPassengerOfSameVehicle(source) || source.hasIndirectPassenger(e))
                    || source instanceof mcforall.runtime.CarriedMob m && m.peace(e)) continue;
            float seen = ServerExplosion.getSeenPercent(at, e);
            float hit = (float) ((blast.even() ? 1 : 1 - far * 0.8) * seen);
            if (blast.damage() > 0 && hit > 0) e.hurtServer(level, damage, blast.damage() * hit);
            Vec3 away = e.getEyePosition().subtract(at).multiply(1, blast.lift() > 0 ? 0 : 1, 1);           // up is what lift says: from above it would press them into the ground
            if (away.lengthSqr() > 1e-4) {
                double push = blast.knockback() * (1 - far) * seen
                        * (e instanceof LivingEntity l ? 1 - l.getAttributeValue(net.minecraft.world.entity.ai.attributes.Attributes.EXPLOSION_KNOCKBACK_RESISTANCE) : 1);
                e.push(away.normalize().scale(push));
                if (blast.lift() > 0) e.setDeltaMovement(e.getDeltaMovement().x, Math.max(e.getDeltaMovement().y, blast.lift() / 20 * seen), e.getDeltaMovement().z);
                e.hurtMarked = true;
            }
        }
        if (blast.knockback() > 0) Forces.scatter(level, at, radius, blast.knockback() * 12);
        if ((blast.blocks() || blast.fire()) && level.getGameRules().get(GameRules.MOB_GRIEFING)) {
            Explosion.BlockInteraction blocks = blast.blocks() ? Explosion.BlockInteraction.DESTROY_WITH_DECAY : Explosion.BlockInteraction.KEEP;
            //? if >=1.21.3
            new ServerExplosion(level, source, damage, ONLY_BLOCKS, at, (float) radius * 0.6f, blast.fire(), blocks).explode();
            //? else
            //~ Explosion explosion = new Explosion(level, source, damage, ONLY_BLOCKS, at.x, at.y, at.z, (float) radius * 0.6f, blast.fire(), blocks,
                    //~ net.minecraft.core.particles.ParticleTypes.EXPLOSION, net.minecraft.core.particles.ParticleTypes.EXPLOSION_EMITTER,
                    //~ net.minecraft.sounds.SoundEvents.GENERIC_EXPLODE);
            //~ explosion.explode();
            //~ explosion.finalizeExplosion(false);
            //? end
        }
    }
}
