package mcforall.runtime;

import net.fabricmc.fabric.api.event.player.UseBlockCallback;
import net.fabricmc.fabric.api.event.player.UseItemCallback;
import net.minecraft.core.BlockPos;
import net.minecraft.core.component.DataComponents;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.util.Mth;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntitySpawnReason;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.item.component.CustomData;
import net.minecraft.world.level.Level;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.HitResult;
import net.minecraft.world.phys.Vec3;

/**
 * An item that puts one of our creatures or pieces of scenery in the world. It is a spawn egg of the game with a note in its
 * custom data, so every client knows the item; the picture and the name are ours. Its own entity is taken out, because
 * clients without this mod do not know the type.
 */
public final class PlacingItem {
    private static final String NOTE = "mcforall_place";

    private PlacingItem() {}

    public static ItemStack of(EntityDefinition d) {
        ItemStack stack = new ItemStack(Items.VEX_SPAWN_EGG);
        CompoundTag note = new CompoundTag();
        note.putString(NOTE, d.id().toString());
        stack.set(DataComponents.CUSTOM_DATA, CustomData.of(note));
        stack.remove(DataComponents.ENTITY_DATA);
        stack.set(DataComponents.ITEM_NAME, name(d));
        //? if >=1.21.4
        stack.set(DataComponents.ITEM_MODEL, d.id());
        //? end
        return stack;
    }

    /** The name in the language of the player; clients without our translations read the English one. */
    static Component name(EntityDefinition d) {
        return Component.translatableWithFallback("entity." + d.id().getNamespace() + "." + d.id().getPath(), d.life().title());
    }

    /** Which entity it puts in the world, or null when it is something else. */
    public static Identifier id(ItemStack stack) {
        CustomData data = stack.get(DataComponents.CUSTOM_DATA);
        if (data == null) return null;
        CompoundTag in = data.copyTag();
        String id = in.getStringOr(NOTE, "");
        return id.isEmpty() ? null : Identifier.parse(id);
    }

    private static EntityType<?> type(ItemStack stack) {
        Identifier id = id(stack);
        return id == null ? null : CarriedTypes.type(id);
    }

    static void register() {
        UseBlockCallback.EVENT.register((player, level, hand, hit) -> {
            ItemStack stack = player.getItemInHand(hand);
            EntityType<?> type = type(stack);
            if (type == null || player.isSpectator()) return InteractionResult.PASS;
            BlockPos at = level.getBlockState(hit.getBlockPos()).canBeReplaced() ? hit.getBlockPos() : hit.getBlockPos().relative(hit.getDirection());
            if (!player.mayUseItemAt(at, hit.getDirection(), stack)) return InteractionResult.FAIL;
            if (level instanceof ServerLevel server) {
                Vec3 floor = Vec3.atBottomCenterOf(at);
                if (put(server, type, new Vec3(floor.x, hit.getDirection().getStepY() > 0 ? hit.getLocation().y : floor.y, floor.z), player, EntitySpawnReason.SPAWN_ITEM_USE)) {
                    stack.consume(1, player);
                }
            }
            return InteractionResult.SUCCESS;
        });
        //? if >=1.21.3
        UseItemCallback.EVENT.register((player, level, hand) -> onWater(player, level, player.getItemInHand(hand)) ? InteractionResult.SUCCESS : InteractionResult.PASS);
        //? else
        //~ UseItemCallback.EVENT.register((player, level, hand) -> onWater(player, level, player.getItemInHand(hand))
        //~         ? net.minecraft.world.InteractionResultHolder.success(player.getItemInHand(hand)) : net.minecraft.world.InteractionResultHolder.pass(player.getItemInHand(hand)));
        //? end
    }

    /** Water that is too deep to reach the bottom of: a creature goes on its surface. */
    private static boolean onWater(Player player, Level level, ItemStack stack) {
        EntityType<?> type = type(stack);
        if (type == null || player.isSpectator() || CarriedTypes.definition(type).scenery()) return false;
        if (!(player.pick(player.blockInteractionRange(), 1, true) instanceof BlockHitResult hit) || hit.getType() != HitResult.Type.BLOCK
                || level.getFluidState(hit.getBlockPos()).isEmpty() || !level.mayInteract(player, hit.getBlockPos())) return false;
        if (level instanceof ServerLevel server && put(server, type, hit.getLocation(), player, EntitySpawnReason.SPAWN_ITEM_USE)) stack.consume(1, player);
        return true;
    }

    private static boolean put(ServerLevel level, EntityType<?> type, Vec3 at, Player player, EntitySpawnReason why) {
        Entity e = put(level, type, at, player.getYRot(), why);
        return e != null;
    }

    /** Put one in the world with its front to whoever looks that way. Scenery stands as furniture does: straight, in the middle of its blocks. */
    public static Entity put(ServerLevel level, EntityType<?> type, Vec3 at, float looks, EntitySpawnReason why) {
        Entity e = type.create(level, why);
        if (e == null) return null;
        EntityDefinition d = CarriedTypes.definition(type);
        float yaw = Mth.wrapDegrees(looks + 180);
        if (d.scenery()) yaw = Math.round(yaw / 90f) * 90f;
        int[] solid = d.solid();
        boolean across = Math.round(yaw / 90f) % 2 != 0;
        // One of an even number of blocks wide stands on the line between two blocks
        double x = solid != null && (across ? solid[2] : solid[0]) % 2 == 0 ? Math.round(at.x) : Math.floor(at.x) + 0.5;
        double z = solid != null && (across ? solid[0] : solid[2]) % 2 == 0 ? Math.round(at.z) : Math.floor(at.z) + 0.5;
        e.snapTo(x, at.y, z, yaw, 0);
        e.setYBodyRot(yaw);
        e.setYHeadRot(yaw);
        return level.addFreshEntity(e) ? e : null;
    }
}
