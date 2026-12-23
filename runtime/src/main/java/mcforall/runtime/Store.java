package mcforall.runtime;

import net.minecraft.core.BlockPos;
import net.minecraft.core.HolderLookup;
import net.minecraft.core.NonNullList;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.ContainerHelper;
import net.minecraft.world.entity.player.Inventory;
import net.minecraft.world.inventory.AbstractContainerMenu;
import net.minecraft.world.inventory.ChestMenu;
import net.minecraft.world.inventory.MenuType;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.block.entity.BaseContainerBlockEntity;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.storage.ValueInput;
import net.minecraft.world.level.storage.ValueOutput;

import java.util.List;

/** The things in a block of ours that holds things, and the work of a machine. */
final class Store extends BaseContainerBlockEntity {
    private static final List<MenuType<ChestMenu>> ROWS = List.of(MenuType.GENERIC_9x1, MenuType.GENERIC_9x2, MenuType.GENERIC_9x3, MenuType.GENERIC_9x4, MenuType.GENERIC_9x5, MenuType.GENERIC_9x6);
    private NonNullList<ItemStack> things;
    private int busy = -1, done;                           // which thing it makes, and for how many ticks already

    Store(BlockPos pos, BlockState s) {
        super(OwnBlocks.store, pos, s);
        things = NonNullList.withSize(kind().holds(), ItemStack.EMPTY);
    }

    private OwnBlocks.Kind kind() {
        return ((OwnBlock) getBlockState().getBlock()).kind;
    }

    @Override
    protected Component getDefaultName() {
        return getBlockState().getBlock().getName();
    }

    @Override
    protected NonNullList<ItemStack> getItems() {
        return things;
    }

    @Override
    protected void setItems(NonNullList<ItemStack> to) {
        things = to;
    }

    @Override
    public int getContainerSize() {
        return things.size();
    }

    @Override
    protected AbstractContainerMenu createMenu(int id, Inventory inventory) {
        int rows = things.size() / 9;
        return new ChestMenu(ROWS.get(rows - 1), id, inventory, this, rows);
    }

    //? if >=1.21.8
    @Override
    protected void loadAdditional(ValueInput in) {
        super.loadAdditional(in);
        things = NonNullList.withSize(kind().holds(), ItemStack.EMPTY);
        ContainerHelper.loadAllItems(in, things);
        busy = in.getIntOr("mcforall_busy", -1);
        done = in.getIntOr("mcforall_done", 0);
    }

    @Override
    protected void saveAdditional(ValueOutput out) {
        super.saveAdditional(out);
        ContainerHelper.saveAllItems(out, things);
        out.putInt("mcforall_busy", busy);
        out.putInt("mcforall_done", done);
    }
    //? else
    //~ @Override
    //~ protected void loadAdditional(ValueInput in, HolderLookup.Provider all) {
    //~     super.loadAdditional(in, all);
    //~     things = NonNullList.withSize(kind().holds(), ItemStack.EMPTY);
    //~     ContainerHelper.loadAllItems(in, things, all);
    //~     busy = in.getIntOr("mcforall_busy", -1);
    //~     done = in.getIntOr("mcforall_done", 0);
    //~ }
    //~
    //~ @Override
    //~ protected void saveAdditional(ValueOutput out, HolderLookup.Provider all) {
    //~     super.saveAdditional(out, all);
    //~     ContainerHelper.saveAllItems(out, things, all);
    //~     out.putInt("mcforall_busy", busy);
    //~     out.putInt("mcforall_done", done);
    //~ }
    //? end

    void work(ServerLevel level, BlockPos pos, BlockState s) {
        List<OwnBlocks.Make> all = kind().makes();
        if (busy >= 0 && (busy >= all.size() || !can(all.get(busy), level))) stop();
        for (int i = 0; busy < 0 && i < all.size() && (level.getGameTime() + pos.asLong()) % 10 == 0; i++) if (can(all.get(i), level)) busy = i;
        if (busy >= 0 && ++done >= all.get(busy).ticks()) {
            OwnBlocks.Make m = all.get(busy);
            for (int i = 0; i < m.of().size(); i++) take(m.of().get(i), m.counts().get(i));
            put(OwnBlock.item(m.gives(), m.count(), level), true);
            stop();
            for (int i = 0; busy < 0 && i < all.size(); i++) if (can(all.get(i), level)) busy = i;                 // go on without a pause, so its light does not flicker
            setChanged();
        }
        OwnBlock block = (OwnBlock) s.getBlock();
        int look = busy >= 0 ? 1 : 0;
        if (kind().stages() > 1 && block.stage(s) != look) level.setBlock(pos, block.at(s, look), 3);
    }

    private void stop() {
        busy = -1;
        done = 0;
    }

    private boolean can(OwnBlocks.Make m, ServerLevel level) {
        for (int i = 0; i < m.of().size(); i++) {
            String id = m.of().get(i);
            int asked = 0;
            for (int k = 0; k < m.of().size(); k++) if (m.of().get(k).equals(id)) asked += m.counts().get(k);
            if (things.stream().filter(t -> is(t, id)).mapToInt(ItemStack::getCount).sum() < asked) return false;
        }
        return put(OwnBlock.item(m.gives(), m.count(), level), false);
    }

    private static boolean is(ItemStack stack, String id) {
        if (stack.isEmpty()) return false;
        OwnItems.Kind own = OwnItems.kind(stack);
        return own != null ? own.id().toString().equals(id) : net.minecraft.core.registries.BuiltInRegistries.ITEM.getKey(stack.getItem()).equals(Identifier.parse(id));
    }

    private void take(String id, int count) {
        for (ItemStack t : things) {
            if (count == 0) return;
            if (!is(t, id)) continue;
            int n = Math.min(count, t.getCount());
            t.shrink(n);
            count -= n;
        }
    }

    /** Whether so much fits, and with {@code really} it goes in. */
    private boolean put(ItemStack what, boolean really) {
        int left = what.getCount();
        if (left == 0) return false;
        for (int pass = 0; pass < 2 && left > 0; pass++) {
            for (int i = 0; i < things.size() && left > 0; i++) {
                ItemStack t = things.get(i);
                if (t.isEmpty() != (pass == 1) || pass == 0 && !ItemStack.isSameItemSameComponents(t, what)) continue;
                int n = Math.min(left, what.getMaxStackSize() - t.getCount());
                if (n <= 0) continue;
                if (really && pass == 0) t.grow(n);
                else if (really) things.set(i, what.copyWithCount(n));
                left -= n;
            }
        }
        return left == 0;
    }
}
