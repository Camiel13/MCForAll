package mcforall.api;

import mcforall.runtime.CarriedMob;
import mcforall.runtime.CarriedTypes;
import mcforall.runtime.McForAll;
import mcforall.runtime.Menus;
import mcforall.runtime.Music;
import mcforall.runtime.OwnBlocks;
import mcforall.runtime.OwnItems;
import mcforall.runtime.PlacingItem;
import mcforall.runtime.Statuses;
import mcforall.runtime.fx.EffectDefinition;
import mcforall.runtime.fx.Effects;
import mcforall.runtime.fx.FogZones;
import mcforall.runtime.fx.Scenes;
import mcforall.runtime.fx.Sounds;
import mcforall.runtime.fx.StandingEffects;
import net.fabricmc.fabric.api.event.Event;
import net.fabricmc.fabric.api.event.EventFactory;
import net.minecraft.core.BlockPos;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.sounds.SoundSource;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntitySpawnReason;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.Mob;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.phys.Vec3;

import java.util.Collection;
import java.util.List;
import java.util.Set;
import java.util.UUID;
import java.util.function.Predicate;
import java.util.stream.Collectors;

/**
 * What was made with MCForAll, for the Java of any other mod: {@code Mcfa.effect("my_fx:kill").by(killer).play(victim)}.
 *
 * <p>Names are "mod:name", as in the game; {@code mcfa link} writes a class that holds them all. Call this on the server, from your own events: Java and Bedrock players
 * both get what they should. The rest of the runtime may change at any time, and this class only grows.
 */
public final class Mcfa {
    /** On the server, when a clip of a creature or a thing comes to a mark ({@code clip.mark} in Python): the moment that a chest is open, or a hammer comes down. */
    public static final Event<Mark> MARK = EventFactory.createArrayBacked(Mark.class, all -> (entity, clip, mark) -> {
        for (Mark one : all) one.reached(entity, clip, mark);
    });

    @FunctionalInterface
    public interface Mark {
        void reached(Mob entity, String clip, String mark);
    }

    private Mcfa() {}

    // ---- effects

    /** An effect, to say more about and then play. When there is none with this name nothing happens, and the log says which there are: a match goes on without it. */
    public static Show effect(String id) {
        EffectDefinition d = Effects.get(Identifier.parse(id));
        if (d == null) McForAll.LOGGER.warn("[MCForAll] there is no effect {}; there are: {}", id, Effects.all().keySet());
        return new Show(d);
    }

    /** An effect that is about to play: up, at its own size, for everybody nearby, unless you say otherwise. */
    public static final class Show {
        private final EffectDefinition effect;
        private Vec3 way = new Vec3(0, 1, 0);
        private float scale = 1;
        private Entity by;
        private Set<UUID> only;                        // a player who dies comes back as another object

        private Show(EffectDefinition effect) {
            this.effect = effect;
        }

        /** Who caused it. A blast spares them, and what it kills is theirs. */
        public Show by(Entity who) {
            by = who;
            return this;
        }

        /** The way it goes. */
        public Show toward(Vec3 way) {
            this.way = way;
            return this;
        }

        public Show scale(double scale) {
            this.scale = (float) scale;
            return this;
        }

        /** Only for these players. Then it leaves out what it does to the world: light, damage, rubble, lightning. */
        public Show only(Collection<ServerPlayer> players) {
            only = players.stream().map(Entity::getUUID).collect(Collectors.toUnmodifiableSet());
            return this;
        }

        public Show only(ServerPlayer... players) {
            return only(List.of(players));
        }

        public boolean play(ServerLevel level, Vec3 at) {
            if (effect == null) return false;
            return Effects.play(level, only == null ? effect : effect.personal(), at, way, 0, scale, by, only == null ? null : to(), null, effect.length());
        }

        /** From one place to another: a flash of lightning ({@code fx.arc}) or a ray ({@code fx.ray}) reaches to there, anything else goes that way. */
        public boolean play(ServerLevel level, Vec3 from, Vec3 to) {
            return effect != null && Effects.aim(level, only == null ? effect : effect.personal(), from, to, scale, by, only == null ? null : to());
        }

        /** Where the middle of somebody is now. It stays there, also when they go. */
        public boolean play(Entity where) {
            return where.level() instanceof ServerLevel level && play(level, Effects.middle(where));
        }

        /** Goes along with somebody for so many seconds: a trail, an aura. Its particles, sounds and light, again and again. Run what you get to stop it earlier. */
        public Runnable follow(Entity who, double seconds) {
            return effect == null ? () -> {} : Effects.follow(who, only == null ? effect : effect.personal(), way, scale, seconds, to());
        }

        private Predicate<ServerPlayer> to() {
            return only == null ? p -> true : p -> only.contains(p.getUUID());
        }
    }

    /**
     * Gives these players everything back at once that effects took: their camera, controls and screen, and that nothing could hurt them. What effects that already play still wanted to do on
     * their screen does not come any more. For a scene that somebody skips, or a match that is over. What the game itself does, such as darkness or a title, just runs out.
     */
    public static void release(Collection<ServerPlayer> players) {
        players.forEach(Scenes::release);
    }

    public static void release(ServerPlayer... players) {
        release(List.of(players));
    }

    /** Lets an effect go on at a place, also after a restart, until {@link #removeAmbient}. {@code name}: your own, one for each place. */
    public static void ambient(String effect, ServerLevel level, String name, Vec3 at, double scale) {
        Identifier id = Identifier.parse(effect);
        known(Effects.get(id), "effect", effect, Effects.all().keySet());
        StandingEffects.place(level, name, id, at, new Vec3(0, 1, 0), (float) scale, 0);
    }

    public static boolean removeAmbient(ServerLevel level, String name) {
        return StandingEffects.remove(level, name);
    }

    /** Fills a box with a fog, or gives the box with this name another place, until {@link #removeFog}. */
    public static void fog(String fog, ServerLevel level, String name, BlockPos from, BlockPos to) {
        Identifier id = Identifier.parse(fog);
        known(FogZones.get(id), "fog", fog, FogZones.all().keySet());
        FogZones.place(level, name, id, from, to);
    }

    public static boolean removeFog(ServerLevel level, String name) {
        return FogZones.remove(level, name);
    }

    /** One of the sounds, for everybody nearby. */
    public static void sound(String id, ServerLevel level, Vec3 at, double volume, double pitch) {
        Sounds.play(level, Sounds.event(Identifier.parse(id)), at, SoundSource.NEUTRAL, (float) volume, (float) pitch, p -> true);
    }

    // ---- creatures and things

    /** Puts a creature or a thing in the world. {@code yaw}: the way it looks, as of any entity; scenery turns to the nearest quarter and stands in the middle of its blocks. */
    public static Mob spawn(String id, ServerLevel level, Vec3 at, double yaw) {
        EntityType<?> type = known(CarriedTypes.type(Identifier.parse(id)), "entity", id, CarriedTypes.all().values().stream().map(d -> d.id()).toList());
        if (CarriedTypes.definition(type).scenery()) return (Mob) PlacingItem.put(level, type, at, (float) yaw + 180, EntitySpawnReason.EVENT);
        Mob mob = (Mob) type.create(level, EntitySpawnReason.EVENT);
        if (mob == null) return null;
        mob.snapTo(at.x, at.y, at.z, (float) yaw, 0);
        mob.setYBodyRot((float) yaw);
        mob.setYHeadRot((float) yaw);
        return level.addFreshEntity(mob) ? mob : null;
    }

    /** The name of one of ours, such as "my_mod:crate", or null for every other entity. */
    public static String id(Entity entity) {
        return entity instanceof CarriedMob m ? m.definition().id().toString() : null;
    }

    /** Plays a clip: once over what it does, or, for one that loops, from now on. False when this entity has no such clip. */
    public static boolean play(Entity entity, String clip) {
        return entity instanceof CarriedMob m && m.play(clip);
    }

    /** Turns a flag on or off: bones, lights, effects and behavior can depend on it. False when nothing in this entity does. */
    public static boolean flag(Entity entity, String flag, boolean on) {
        if (!(entity instanceof CarriedMob m) || !m.knowsFlag(flag)) return false;
        m.setFlag(flag, on);
        return true;
    }

    public static boolean flag(Entity entity, String flag) {
        return entity instanceof CarriedMob m && m.flag(flag);
    }

    /** Where a locator is in the world at this moment, or null: to let something of your own come out of a mouth or a hand. */
    public static Vec3 locator(Entity entity, String locator) {
        return entity instanceof CarriedMob m ? m.locator(locator) : null;
    }

    // ---- items

    /** So many of an item, or of the item that puts an entity in the world. */
    public static ItemStack item(String id, int count, ServerLevel level) {
        Identifier name = Identifier.parse(id);
        if (OwnItems.all().containsKey(name)) return OwnItems.stack(name, count, level.registryAccess());
        EntityType<?> type = known(CarriedTypes.type(name), "item", id, OwnItems.all().keySet());
        ItemStack stack = PlacingItem.of(CarriedTypes.definition(type));
        stack.setCount(Math.min(count, stack.getMaxStackSize()));
        return stack;
    }

    /** The name of one of ours, such as "my_mod:wand", or null for every other item. */
    public static String id(ItemStack stack) {
        OwnItems.Kind kind = OwnItems.kind(stack);
        Identifier id = kind != null ? kind.id() : PlacingItem.id(stack);
        return id == null ? null : id.toString();
    }

    // ---- status effects

    /** Gives somebody a status effect of a mod made with MCForAll, or takes it away with 0 seconds. {@code level}: 1 is the lowest. False when nothing changes, because they have it already for longer or stronger. */
    public static boolean inflict(LivingEntity entity, String id, double seconds, int level) {
        Statuses.Kind kind = known(Statuses.kind(Identifier.parse(id)), "status effect", id, Statuses.all());
        return Statuses.give(entity, kind, (int) Math.round(seconds * 20), Math.max(1, level));
    }

    /** Whether somebody has it now. */
    public static boolean suffers(LivingEntity entity, String id) {
        return Statuses.has(entity, Identifier.parse(id));
    }

    // ---- screens

    /** Opens a screen of a mod made with MCForAll for a player, at the end of this tick. */
    public static void menu(String id, ServerPlayer player) {
        Identifier name = Identifier.parse(id);
        known(Menus.all().contains(name) ? name : null, "screen", id, Menus.all());
        Menus.ask(player, name);
    }

    // ---- music

    /** Plays music of a mod made with MCForAll for a player, above all other music, until this is called with null. */
    public static void music(String id, ServerPlayer player) {
        if (id == null) {
            Music.play(player, null);
            return;
        }
        Identifier name = Identifier.parse(id);
        known(Music.all().contains(name) ? name : null, "music", id, Music.all());
        Music.play(player, name);
    }

    // ---- blocks

    /** A block of a mod made with MCForAll, to put down, to compare with or to look for. */
    public static Block block(String id) {
        return known(OwnBlocks.all().get(Identifier.parse(id)), "block", id, OwnBlocks.all().keySet());
    }

    private static <T> T known(T found, String what, String id, Collection<Identifier> all) {
        if (found == null) throw new IllegalArgumentException("[MCForAll] there is no " + what + " " + id + "; there are: " + all);
        return found;
    }
}
