package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import mcforall.runtime.McForAll;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.util.Mth;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.effect.MobEffectInstance;
import net.minecraft.world.effect.MobEffects;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.player.Input;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.storage.ValueInput;
import net.minecraft.world.level.storage.ValueOutput;
import net.minecraft.world.phys.Vec3;

import java.util.UUID;

/**
 * Riding. With {@code item} (such as a saddle) in hand a player makes it theirs; then anyone it trusts climbs on with an
 * empty hand. The server moves it from the rider's keys: forward and back walk, the creature turns where the rider looks
 * at {@code turn} degrees per second; jump takes off or climbs, forward flies where the rider looks, back sinks and lands
 * near the ground, sprint is faster. A swing of the arm plays {@code attack}. Sneaking gets off, also in the air: then the
 * rider falls slowly.
 */
public final class Ride implements Behavior {
    private final Item item;
    private final double walk, fly;
    private final float turn;
    private final String attack;
    private boolean saddled;
    private boolean flagSynced;
    private UUID owner;
    private boolean swung;

    Ride(CarriedMob mob, Behaviors.Params p) {
        String name = p.text("item", null);
        item = name == null ? null : BuiltInRegistries.ITEM.getValue(Identifier.parse(name));
        walk = Behaviors.clampFinite(p.number("walk", 5), 5, 0, 60) / 20;
        fly = Behaviors.clampFinite(p.number("fly", 0), 0, 0, 60);
        turn = (float) Behaviors.clampFinite(p.number("turn", 140), 140, 10, 720) / 20;
        attack = p.text("attack", null);
        mob.ride(this);
    }

    public boolean trusts(LivingEntity e) {
        return e != null && e.getUUID().equals(owner);
    }

    public InteractionResult interact(CarriedMob mob, Player player, InteractionHand hand) {
        ItemStack stack = player.getItemInHand(hand);
        if (player.isSecondaryUseActive() || player.isSpectator() || mob.isDeadOrDying() || mob.isRemoved()) return InteractionResult.PASS;
        if (item != null && !saddled && stack.is(item)) {
            if (!player.level().isClientSide()) {
                saddled = true;
                flagSynced = true;
                owner = player.getUUID();
                mob.setFlag("saddled", true);
                mob.setTarget(null);
                stack.consume(1, player);
                mob.playSound(net.minecraft.sounds.SoundEvents.HORSE_SADDLE.value(), 1f, 0.8f);
                ((net.minecraft.server.level.ServerLevel) mob.level()).sendParticles(net.minecraft.core.particles.ParticleTypes.HAPPY_VILLAGER,
                        mob.getX(), mob.getY() + mob.getBbHeight(), mob.getZ(), 12, mob.getBbWidth() / 3, 0.3, mob.getBbWidth() / 3, 0);
            }
            return InteractionResult.SUCCESS;
        }
        if ((item == null || saddled && stack.isEmpty()) && !mob.isVehicle()) {
            if (!player.level().isClientSide()) player.startRiding(mob);
            return InteractionResult.SUCCESS;
        }
        return InteractionResult.PASS;
    }

    /** One tick of movement while someone rides it. False: no rider, the creature moves by itself. */
    public boolean travel(CarriedMob mob) {
        if (!(mob.getFirstPassenger() instanceof ServerPlayer rider)
                || mob.isDeadOrDying()
                || mob.isRemoved()
                || !rider.isAlive()
                || rider.hasDisconnected()
                || rider.level() != mob.level()) {
            swung = false;
            return false;
        }
        mob.getNavigation().stop();                    // a walk of its own that it was on would turn it away from where the rider looks
        if (!Float.isFinite(rider.getYRot()) || !Float.isFinite(rider.getXRot())) return true;
        Input input = rider.getLastClientInput();
        //? if >=26.3
        //~ boolean swing = rider.isSwinging();
        //? else
        boolean swing = rider.swinging && rider.swingTime <= 1;
        //? end
        if (swing && !swung && attack != null && mob.action() == null) mob.attack(attack);
        swung = swing;
        Flight f = mob.flight();
        if (f != null && f.airborne()) {
            double share = fly > 0 && f.speed() > 0 ? fly / 20 / f.speed() : 1;
            f.steer(input, rider.getYRot(), rider.getXRot(), share);
            aim(mob, rider);
            return true;
        }
        if (input.jump() && f != null && f.state() == Flight.State.GROUND) f.takeOff();
        float now = Float.isFinite(mob.getYRot()) ? mob.getYRot() : rider.getYRot();
        float to = Mth.approachDegrees(now, rider.getYRot(), turn);
        mob.setYRot(to);
        mob.setYBodyRot(to);
        aim(mob, rider);
        double ahead = input.forward() ? 1 : input.backward() ? -0.35 : 0;
        mob.setSpeed((float) (walk * (input.sprint() ? 1.6 : 1) / 2.1)); // vanilla walking reaches about 2.1 times this per tick
        mob.travelOnFoot(new Vec3(0, 0, ahead));
        return true;
    }

    /** The head looks where the rider looks, so that a breath goes there. */
    private static void aim(CarriedMob mob, ServerPlayer rider) {
        mob.setYHeadRot(rider.getYRot());
        mob.setXRot(Math.clamp(rider.getXRot(), -45f, 45f));
    }

    /** A rider got off, for whatever reason. High up, it falls slowly. */
    public void gotOff(CarriedMob mob, LivingEntity rider) {
        swung = false;
        Flight f = mob.flight();
        if (!mob.onGround() || (f != null && f.airborne())) {
            rider.addEffect(new MobEffectInstance(MobEffects.SLOW_FALLING, 200));
        }
        rider.resetFallDistance();
        if (f != null && !mob.isDeadOrDying() && !mob.isRemoved()) {
            if (f.state() == Flight.State.RISING) f.cancelTakeoff();
            else if (f.state() == Flight.State.LANDING) f.land();     // it was coming down: it finishes the landing
            else if (f.airborne()) f.hover();
        }
        mob.setDeltaMovement(Vec3.ZERO);
    }

    @Override
    public void tick(CarriedMob mob) {
        if (!flagSynced) {
            // Initial tick after spawn/load/NBT merge: Ride.saddled is authoritative.
            if (mob.flag("saddled") != saddled) mob.setFlag("saddled", saddled);
            flagSynced = true;
        } else if (mob.flag("saddled") != saddled) {
            // Manual toggle via /mcfa flag keeps Ride.saddled in sync with visual state.
            saddled = mob.flag("saddled");
        }
        if (mob.isVehicle() && mob.getTarget() != null) mob.setTarget(null);
        if (!mob.isVehicle()) swung = false;
    }

    @Override
    public void save(ValueOutput out) {
        out.putBoolean("mcforall_saddled", saddled);
        if (owner != null) out.putString("mcforall_owner", owner.toString());
    }

    @Override
    public void load(ValueInput in) {
        saddled = in.getBooleanOr("mcforall_saddled", false);
        flagSynced = false;
        owner = in.getString("mcforall_owner").map(raw -> {
            try {
                return UUID.fromString(raw);
            } catch (IllegalArgumentException e) {
                McForAll.LOGGER.warn("[MCForAll] Ignoring invalid mcforall_owner UUID '{}'", raw);
                return null;
            }
        }).orElse(null);
    }
}
