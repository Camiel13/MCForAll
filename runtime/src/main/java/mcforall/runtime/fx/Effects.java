package mcforall.runtime.fx;

import com.google.gson.JsonParser;
import mcforall.runtime.McForAll;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;
import net.fabricmc.fabric.api.networking.v1.PayloadTypeRegistry;
import net.fabricmc.fabric.api.networking.v1.PlayerLookup;
import net.fabricmc.fabric.api.networking.v1.ServerPlayNetworking;
import net.fabricmc.loader.api.FabricLoader;
import net.fabricmc.loader.api.ModContainer;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Holder;
import net.minecraft.network.protocol.game.ClientboundSoundPacket;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.sounds.SoundEvent;
import net.minecraft.sounds.SoundSource;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntityTypes;
import net.minecraft.world.entity.LightningBolt;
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
import java.util.function.Predicate;
import java.util.stream.Stream;

/** Plays effects from the server: {@code Effects.play(level, id, place, forward, scale, source)}. */
public final class Effects {
    private static final double SEEN = 128;
    private static final float ALONG = 0.25f;            // seconds that a stream stays at one place, for who cannot follow it
    private static final Map<Identifier, EffectDefinition> ALL = new TreeMap<>();
    private static final List<Later> LATER = new ArrayList<>();

    /** Shows an effect to a player without this mod: the Geyser bridge fills it in for Bedrock players. */
    public interface Other {
        Other NONE = (player, effect, emitter, at, forward, scale, length) -> {};

        /** Whether this is a player whom it shows things to. */
        default boolean knows(ServerPlayer player) {
            return false;
        }

        void show(ServerPlayer player, EffectDefinition effect, int emitter, Vec3 at, Vec3 forward, float scale, float length);

        default void shake(ServerPlayer player, float strength, float seconds) {}

        /** The whole view lights up. {@code color}: 0xRRGGBB. */
        default void flash(ServerPlayer player, int color, float strength, float seconds) {}

        /** Go from one fog to another; null is clear air. */
        default void fog(ServerPlayer player, FogDefinition from, FogDefinition to) {}
    }

    static Other other() {
        return other;
    }

    private static volatile Other other = Other.NONE;

    private record Later(ServerLevel level, long at, Runnable run) {}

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

    public static void register() {
        for (ModContainer mod : FabricLoader.getInstance().getAllMods()) {
            Path dir = mod.findPath("mcforall/effects").orElse(null);
            if (dir == null) continue;
            try (Stream<Path> files = Files.list(dir)) {
                for (Path file : files.filter(f -> f.toString().endsWith(".json")).sorted().toList()) {
                    try (Reader in = Files.newBufferedReader(file)) {
                        EffectDefinition d = EffectDefinition.parse(JsonParser.parseReader(in).getAsJsonObject());
                        ALL.put(d.id(), d);
                    }
                }
            } catch (Exception e) {
                throw new IllegalStateException("Cannot read the MCForAll effects of mod " + mod.getMetadata().getId(), e);
            }
        }
        PayloadTypeRegistry.clientboundPlay().register(EffectPayload.TYPE, EffectPayload.CODEC);
        ServerTickEvents.END_LEVEL_TICK.register(level -> {
            LightSpots.tick(level);
            Bodies.tick(level);
            StandingEffects.tick(level);
            if (LATER.isEmpty()) return;
            List<Later> due = LATER.stream().filter(l -> l.level() == level && level.getGameTime() >= l.at()).toList();
            LATER.removeAll(due);
            due.forEach(l -> l.run().run());
        });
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
        return ServerPlayNetworking.canSend(player, EffectPayload.TYPE);
    }

    /** Play an effect. {@code forward}: the way it goes, up for a blast. {@code source}: who caused it, or null. */
    public static boolean play(ServerLevel level, Identifier id, Vec3 at, Vec3 forward, float scale, Entity source) {
        EffectDefinition d = ALL.get(id);
        if (d == null) {
            McForAll.LOGGER.warn("[MCForAll] there is no effect {}", id);
            return false;
        }
        return play(level, d, at, forward, scale, source, true);
    }

    /** {@code whole}: false for only its particles and sounds, see {@link EffectDefinition#quiet}. */
    static boolean play(ServerLevel level, EffectDefinition d, Vec3 at, Vec3 forward, float scale, Entity source, boolean whole) {
        return play(level, d, at, forward, scale, source, whole, p -> true, null, d.length());
    }

    /** {@code to}: who of the players nearby gets it. {@code on}: it goes along with the middle of this one, or null. {@code length}: how long its streams go on. */
    public static boolean play(ServerLevel level, EffectDefinition d, Vec3 at, Vec3 forward, float scale, Entity source, boolean whole, Predicate<ServerPlayer> to, Entity on, float length) {
        Identifier id = d.id();
        Vec3 way = forward.lengthSqr() < 1e-6 ? new Vec3(0, 1, 0) : forward.normalize();
        int seed = level.getRandom().nextInt(1 << 20);
        for (ServerPlayer player : around(level, at, to)) {
            if (plays(player)) {
                ServerPlayNetworking.send(player, new EffectPayload(id, at, way, scale, length, seed, whole, on == null ? 0 : on.getId() + 1));
                continue;
            }
            double distance = player.getEyePosition().distanceTo(at);
            if (d.shake() != null) {
                float near = shake(d.shake(), scale, distance);
                if (near > 0.02f) other.shake(player, near, d.shake().seconds());
            }
            if (d.flash() != null) {
                float near = flash(d.flash(), scale, distance);
                if (near > 0.02f) other.flash(player, d.flash().color(), near, d.flash().seconds());
            }
        }
        for (int i = 0; i < d.emitters().size(); i++) {
            int emitter = i;
            EffectDefinition.Emitter e = d.emitters().get(i);
            float lasts = e.length() < 0 ? length : e.length();
            later(level, e.start(), () -> around(level, on == null ? at : middle(on), to.and(p -> !plays(p))).forEach(p -> {
                if (e.paths().length == 0) {
                    boolean along = on != null && e.burst() == 0;
                    for (float t = 0; t == 0 || along && t < lasts - 0.01f; t += ALONG) {
                        float left = along ? Math.min(ALONG, lasts - t) : lasts;
                        later(level, t, () -> {
                            if (on == null || !on.isRemoved()) show(p, d, emitter, on == null ? at : middle(on), way, scale, left);
                        });
                    }
                    return;
                }
                float[] line = e.paths()[seed % e.paths().length];
                for (int k = 0; k < line.length; k += EffectDefinition.PIECE) {
                    show(p, d, emitter, at.add(new Vec3(line[k], line[k + 1], line[k + 2]).scale(scale)),
                            new Vec3(line[k + 3], line[k + 4], line[k + 5]), scale * line[k + 6], d.length());
                }
            }));
        }
        for (EffectDefinition.Cue cue : d.sounds()) later(level, cue.at(), () -> sound(level, cue, on == null ? at : middle(on), to));
        if (d.glow() != null) {
            LightSpots.shine(level, at.add(way.scale(d.glow().ahead() * scale + 0.5)), d.glow().level(), Math.max(1, Math.round(d.glow().seconds() * 20)), true);
        }
        if (d.bolt()) {
            LightningBolt bolt = new LightningBolt(EntityTypes.LIGHTNING_BOLT, level);
            bolt.setVisualOnly(true);
            bolt.setPos(at.x, at.y, at.z);
            level.addFreshEntity(bolt);
        }
        if (d.rubble() != null) Rubble.scatter(level, d.rubble(), at, way, scale); // before a crater takes the blocks away
        if (d.blast() != null) blast(level, d.blast(), at.add(way.scale(0.3)), scale, source);
        return true;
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
        if (age % round == 0) play(level, d.quiet(), middle(who), way, scale, null, false, to, who, Math.min(round, left) / 20f);
        if (d.glow() != null && age % 3 == 0) LightSpots.shine(level, middle(who), d.glow().level(), 5, false);
        later(level, 0.05f, () -> along(who, d, way, scale, left - 1, age + 1, to, stopped));
    }

    public static Vec3 middle(Entity e) {
        return e.position().add(0, e.getBbHeight() / 2, 0);
    }

    private static List<ServerPlayer> around(ServerLevel level, Vec3 at, Predicate<ServerPlayer> to) {
        return PlayerLookup.around(level, at, SEEN).stream().filter(to).toList();
    }

    /** To a player without this mod: by the bridge to Bedrock, or with the particles of the game. */
    private static void show(ServerPlayer player, EffectDefinition d, int emitter, Vec3 at, Vec3 way, float scale, float length) {
        if (other.knows(player)) other.show(player, d, emitter, at, way, scale, length);
        else PlainParticles.show(player, d, emitter, at, way, scale, length);
    }

    /** How hard the camera shakes at a distance, 0 to the strength of the effect. */
    public static float shake(EffectDefinition.Shake shake, float scale, double distance) {
        double near = Math.max(0, 1 - distance / (shake.radius() * Math.max(scale, 0.1)));
        return (float) (shake.strength() * Math.min(scale, 2) * near * near);
    }

    /** How bright a flash is at a distance, 0 to its strength. */
    public static float flash(EffectDefinition.Flash flash, float scale, double distance) {
        double near = Math.max(0, 1 - distance / (flash.radius() * Math.max(scale, 0.1)));
        return (float) (flash.strength() * Math.sqrt(near));
    }

    /** A sound for players whose own client does not play it. */
    public static void sound(ServerLevel level, EffectDefinition.Cue cue, Vec3 at) {
        sound(level, cue, at, p -> true);
    }

    private static void sound(ServerLevel level, EffectDefinition.Cue cue, Vec3 at, Predicate<ServerPlayer> to) {
        ClientboundSoundPacket packet = null;
        SoundEvent sound = cue.range() > 0 ? SoundEvent.createFixedRangeEvent(cue.sound(), cue.range()) : SoundEvent.createVariableRangeEvent(cue.sound());
        for (ServerPlayer player : PlayerLookup.around(level, at, sound.getRange(cue.volume()))) {
            if (plays(player) || !to.test(player)) continue;
            if (packet == null) {
                packet = new ClientboundSoundPacket(Holder.direct(sound), SoundSource.NEUTRAL,
                        at.x, at.y, at.z, cue.volume(), cue.pitch(), level.getRandom().nextLong());
            }
            player.connection.send(packet);
        }
    }

    /** Do something after a number of seconds, on the server thread. */
    public static void later(ServerLevel level, float seconds, Runnable run) {
        int ticks = Math.round(seconds * 20);
        if (ticks <= 0) run.run();
        else LATER.add(new Later(level, level.getGameTime() + ticks, run));
    }

    private static void blast(ServerLevel level, EffectDefinition.Blast blast, Vec3 at, float scale, Entity source) {
        double radius = blast.radius() * scale;
        LivingEntity owner = source instanceof LivingEntity l ? l : null;
        DamageSource damage = level.damageSources().explosion(source, owner);
        for (Entity e : level.getEntities(source, AABB.ofSize(at, radius * 2, radius * 2, radius * 2))) {
            double far = Math.sqrt(e.distanceToSqr(at)) / radius;
            if (far >= 1 || e.isSpectator() || e instanceof net.minecraft.world.entity.player.Player p && p.isCreative() || source != null && (e.isPassengerOfSameVehicle(source) || source.hasIndirectPassenger(e))) continue;
            float seen = ServerExplosion.getSeenPercent(at, e);
            float hit = (float) ((1 - far * 0.8) * seen);
            if (blast.damage() > 0 && hit > 0) e.hurtServer(level, damage, blast.damage() * hit);
            Vec3 away = e.getEyePosition().subtract(at);
            if (away.lengthSqr() > 1e-4) {
                double push = blast.knockback() * (1 - far) * seen
                        * (e instanceof LivingEntity l ? 1 - l.getAttributeValue(net.minecraft.world.entity.ai.attributes.Attributes.EXPLOSION_KNOCKBACK_RESISTANCE) : 1);
                e.push(away.normalize().scale(push));
                e.hurtMarked = true;
            }
        }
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
