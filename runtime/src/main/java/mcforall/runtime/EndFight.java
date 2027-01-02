package mcforall.runtime;

import net.minecraft.advancements.triggers.CriteriaTriggers;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntitySpawnReason;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.EntityTypes;
import net.minecraft.world.entity.ExperienceOrb;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.boss.enderdragon.EnderDragon;
import net.minecraft.world.level.dimension.end.EnderDragonFight;
import net.minecraft.world.level.gamerules.GameRules;
import net.minecraft.world.phys.Vec3;

import java.util.Map;
import java.util.UUID;

/**
 * The fight of the End with a creature of a mod as its dragon.
 *
 * <p>The game keeps the number of its dragon, makes a new one when it did not see it for a minute, and only takes an {@link EnderDragon} as proof that it lives or died. So ours gets the number of the
 * dragon that it comes instead of, and a dragon that is in no world speaks for it. The bar, the music, the portal, the egg, the gateways and calling it back stay those of the game.
 */
public final class EndFight {
    private static final int FIRST = 12000, AGAIN = 500;      // experience, as in the game
    private static final int SHARES = 10, EVERY = 5;          // it comes free in so many parts at the end of the death, so many ticks apart
    private static final float SHARE = 0.08f;

    private EnderDragon shadow;
    private boolean ours;                                      // it is, or was, the dragon of the fight
    private int paid, left = Integer.MAX_VALUE;                // left: ticks until it counts as dead, once it is dying
    private boolean over;                                      // the portal is open, and what is left of it still lies there

    /** The mark in its last clip at which it counts as dead: what is left of it can stay for a while. */
    static final String PORTAL = "portal";

    /** The creature that comes instead of the dragon, or null. */
    static EntityType<?> instead() {
        for (Map.Entry<EntityType<?>, EntityDefinition> e : CarriedTypes.all().entrySet()) if (e.getValue().replaces() != null) return e.getKey();
        return null;
    }

    /** Puts ours in the world where this dragon would come. False when there is none, and then the dragon has to come itself. */
    public static boolean enter(ServerLevel level, EnderDragon dragon) {
        EntityType<?> type = instead();
        if (type == null || !(type.create(level, EntitySpawnReason.EVENT) instanceof CarriedMob m) || m.fight() == null) return false;
        m.setUUID(dragon.getUUID());
        m.snapTo(dragon.getX(), dragon.getY(), dragon.getZ(), dragon.getYRot(), 0);
        m.setYBodyRot(dragon.getYRot());
        m.setYHeadRot(dragon.getYRot());
        m.setHealth(Math.max(1, m.getMaxHealth() * dragon.getHealth() / dragon.getMaxHealth()));
        m.fight().shadow = dragon;
        m.fight().ours = true;
        if (level.addFreshEntity(m)) return true;
        McForAll.LOGGER.warn("[MCForAll] {} could not come instead of the ender dragon, so that one comes itself", m.definition().id());
        return false;
    }

    /** A world where the dragon was alive before the mod came: ours takes its place, with the health that it had left. */
    public static void swap(ServerLevel level, UUID dragon) {
        if (dragon == null || instead() == null || !(level.getEntity(dragon) instanceof EnderDragon old) || old.isDeadOrDying()) return;
        old.discard();
        if (!enter(level, old)) McForAll.LOGGER.warn("[MCForAll] the ender dragon of this world is gone, and the game makes a new one within a minute");
    }

    /** Whose breath it is, for who holds a bottle in it: that of a creature in its place is dragon's breath too. */
    public static LivingEntity breathOf(LivingEntity owner) {
        return owner instanceof CarriedMob m && m.fight() != null ? m.fight().shadow(m) : owner;
    }

    private EnderDragon shadow(CarriedMob mob) {
        if (shadow == null) {
            shadow = new EnderDragon(EntityTypes.ENDER_DRAGON, mob.level());
            shadow.setUUID(mob.getUUID());
        }
        shadow.setPos(mob.position());
        return shadow;
    }

    /** The fight in which this one is the dragon, or null. */
    private EnderDragonFight fight(CarriedMob mob, ServerLevel level) {
        EnderDragonFight f = level.getDragonFight();
        return f != null && mob.getUUID().equals(f.dragonUUID()) ? f : null;
    }

    void tick(CarriedMob mob, ServerLevel level) {
        EnderDragonFight f = fight(mob, level);
        if (f == null) {
            if (ours && level.getDragonFight() != null && level.getDragonFight().dragonUUID() != null) mob.discard();      // another one came while nobody was near this one
            return;
        }
        ours = true;
        EnderDragon d = shadow(mob);
        d.setHealth(d.getMaxHealth() * mob.getHealth() / mob.getMaxHealth());
        d.setCustomName(mob.getDisplayName());
        f.updateDragon(d);
    }

    /** Who killed it gets what the game gives for its dragon. Before the game forgets who that was. */
    void dies(CarriedMob mob, DamageSource source) {
        if (mob.getKillCredit() instanceof ServerPlayer p) CriteriaTriggers.PLAYER_KILLED_ENTITY.trigger(p, shadow(mob), source);
    }

    /** {@code left}: ticks until it counts as dead. */
    void dying(CarriedMob mob, ServerLevel level, int left) {
        this.left = left;
        if (left <= 0) dead(mob, level);
        if (left > 0 && left <= SHARES * EVERY && left % EVERY == 0) pay(mob, level, SHARE);
    }

    /** It is dead: the portal opens, once. */
    void dead(CarriedMob mob, ServerLevel level) {
        EnderDragonFight f = over ? null : fight(mob, level);
        if (f == null) return;
        over = true;
        pay(mob, level, 1);
        f.setDragonKilled(shadow(mob));
    }

    /** For the test lab: when this is the dragon of the fight, that is over as if it had died, and the game does not make another one. */
    public static void finish(net.minecraft.world.entity.Entity dragon, ServerLevel level) {
        EnderDragonFight f = level.getDragonFight();
        if (f == null || !dragon.getUUID().equals(f.dragonUUID())) return;
        if (dragon instanceof EnderDragon d) f.setDragonKilled(d);
        else if (dragon instanceof CarriedMob m && m.fight() != null) m.fight().dead(m, level);
    }

    private void pay(CarriedMob mob, ServerLevel level, float share) {
        EnderDragonFight f = fight(mob, level);
        if (f == null || !level.getGameRules().get(GameRules.MOB_DROPS)) return;
        int all = f.hasPreviouslyKilledDragon() ? AGAIN : FIRST, now = Math.min(all - paid, Math.round(all * share));
        paid += now;
        Vec3 middle = mob.getBoundingBox().getCenter();
        if (now > 0) ExperienceOrb.award(level, middle, now);
    }

    /** The game draws no sky while its bar is there. A fog that needs so many seconds to go is gone when the sky comes back, or what is far off would stand out against it in the color of that fog. */
    boolean clears(float seconds) {
        return left <= seconds * 20 + mcforall.runtime.fx.FogZones.STAYS;
    }

    boolean over() {
        return over;
    }

    void over(boolean was) {
        over = was;
    }

    boolean ours() {
        return ours;
    }

    void ours(boolean was) {
        ours = was;
    }
}
