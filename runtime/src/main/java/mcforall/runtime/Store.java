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
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.block.entity.BaseContainerBlockEntity;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.storage.ValueInput;
import net.minecraft.world.level.storage.ValueOutput;

import java.util.List;

/** The things in a block of ours that holds things, and the work of a machine. */
final class Store extends BaseContainerBlockEntity {
    private NonNullList<ItemStack> things;
    private int busy = -1, done;                           // which thing it makes, and for how many ticks already
    private ItemStack made;                                // what it makes now, and of what that was read
    private OwnBlocks.Make madeOf;
    private OwnItems.Kind madeAs;
    private int fire, lit;                                 // ticks that its fuel still burns, and that this one burns in all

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
        if (screen() != null && inventory.player instanceof net.minecraft.server.level.ServerPlayer p) return new Menus.Panel(id, inventory, screen(), p, this);
        int rows = things.size() / 9;
        return new ChestMenu(Menus.ROWS.get(rows - 1), id, inventory, this, rows);
    }

    //? if >=1.21.8
    @Override
    protected void loadAdditional(ValueInput in) {
        super.loadAdditional(in);
        things = NonNullList.withSize(kind().holds(), ItemStack.EMPTY);
        ContainerHelper.loadAllItems(in, things);
        busy = in.getIntOr("mcforall_busy", -1);
        done = in.getIntOr("mcforall_done", 0);
        fire = in.getIntOr("mcforall_fire", 0);
        lit = in.getIntOr("mcforall_lit", 0);
    }

    @Override
    protected void saveAdditional(ValueOutput out) {
        super.saveAdditional(out);
        ContainerHelper.saveAllItems(out, things);
        out.putInt("mcforall_busy", busy);
        out.putInt("mcforall_done", done);
        out.putInt("mcforall_fire", fire);
        out.putInt("mcforall_lit", lit);
    }
    //? else
    //~ @Override
    //~ protected void loadAdditional(ValueInput in, HolderLookup.Provider all) {
    //~     super.loadAdditional(in, all);
    //~     things = NonNullList.withSize(kind().holds(), ItemStack.EMPTY);
    //~     ContainerHelper.loadAllItems(in, things, all);
    //~     busy = in.getIntOr("mcforall_busy", -1);
    //~     done = in.getIntOr("mcforall_done", 0);
    //~     fire = in.getIntOr("mcforall_fire", 0);
    //~     lit = in.getIntOr("mcforall_lit", 0);
    //~ }
    //~
    //~ @Override
    //~ protected void saveAdditional(ValueOutput out, HolderLookup.Provider all) {
    //~     super.saveAdditional(out, all);
    //~     ContainerHelper.saveAllItems(out, things, all);
    //~     out.putInt("mcforall_busy", busy);
    //~     out.putInt("mcforall_done", done);
    //~     out.putInt("mcforall_fire", fire);
    //~     out.putInt("mcforall_lit", lit);
    //~ }
    //? end

    void work(ServerLevel level, BlockPos pos, BlockState s) {
        List<OwnBlocks.Make> all = kind().makes();
        if (busy >= 0 && (busy >= all.size() || !can(all.get(busy), level))) stop();
        for (int i = 0; busy < 0 && i < all.size() && (level.getGameTime() + pos.asLong()) % 10 == 0; i++) if (can(all.get(i), level)) busy = i;
        if (fire > 0) fire--;
        boolean burns = busy >= 0 && burns();
        if (busy >= 0 && !burns) done = Math.max(0, done - 2);          // it cools down
        if (burns && ++done >= all.get(busy).ticks()) {
            OwnBlocks.Make m = all.get(busy);
            for (int i = 0; i < m.of().size(); i++) take(m.of().get(i), m.counts().get(i));
            put(made(m, level), true);
            stop();
            for (int i = 0; busy < 0 && i < all.size(); i++) if (can(all.get(i), level)) busy = i;                 // go on without a pause, so its light does not flicker
            setChanged();
        }
        OwnBlock block = (OwnBlock) s.getBlock();
        int look = burns ? 1 : 0;
        if (kind().stages() > 1 && block.stage(s) != look) block.look(level, pos, s, look);
    }

    /** The screen that it has instead of that of a chest, or null. */
    Menus.Kind screen() {
        return Menus.get(kind().menu());
    }

    private Menus.Place place(int i) {
        Menus.Kind k = screen();
        return k == null || i >= k.places().size() ? null : k.places().get(i);
    }

    private boolean out(int i) {
        Menus.Place p = place(i);
        return p != null && p.out();
    }

    /** From 0 to 1, how far it is with what it makes. */
    double worked() {
        return busy < 0 || busy >= kind().makes().size() ? 0 : (double) done / kind().makes().get(busy).ticks();
    }

    /** From 1 to 0, how much is left of the fuel that burns. */
    double burning() {
        return lit <= 0 ? 0 : (double) fire / lit;
    }

    /** What a player and a hopper may put there. */
    @Override
    public boolean canPlaceItem(int i, ItemStack stack) {
        Menus.Place p = place(i);
        return super.canPlaceItem(i, stack) && (p == null || p.fits(stack));
    }

    /** A hopper takes what was made, when there are places for that. */
    @Override
    public boolean canTakeItem(net.minecraft.world.Container into, int i, ItemStack stack) {
        return super.canTakeItem(into, i, stack) && (out(i) || screen() == null || screen().places().stream().noneMatch(Menus.Place::out));
    }

    /** Whether it has fire, or needs none. It takes the next piece of fuel when it has to: first one that it makes nothing of. */
    private boolean burns() {
        List<OwnBlocks.Fuel> all = ((OwnBlock) getBlockState().getBlock()).fuel();
        if (all.isEmpty() || fire > 0) return true;
        for (int pass = 0; pass < 2; pass++) for (int i = 0; i < things.size(); i++) {
            ItemStack t = things.get(i);
            if (t.isEmpty() || out(i) || pass == 0 && kind().makes().get(busy).of().stream().anyMatch(id -> is(t, id))) continue;
            for (OwnBlocks.Fuel f : all) if (f.what().has(t)) {
                boolean needed = kind().makes().get(busy).of().stream().anyMatch(id -> is(t, id)), bucket = t.is(net.minecraft.world.item.Items.LAVA_BUCKET) && t.getCount() == 1;
                t.shrink(1);
                if (bucket) things.set(i, new ItemStack(net.minecraft.world.item.Items.BUCKET));
                fire = lit = f.ticks();
                setChanged();
                return !needed || can(kind().makes().get(busy), (ServerLevel) level);
            }
        }
        return false;
    }

    private void stop() {
        busy = -1;
        done = 0;
    }

    /** What comes out, read once and not every tick. Another one after `mcfa lab reload` changed the item. */
    private ItemStack made(OwnBlocks.Make m, ServerLevel level) {
        OwnItems.Kind now = OwnItems.all().get(Identifier.parse(m.gives()));
        if (made == null || m != madeOf || now != madeAs) {
            made = OwnBlock.item(m.gives(), m.count(), level);
            madeOf = m;
            madeAs = now;
        }
        return made.copy();
    }

    private boolean can(OwnBlocks.Make m, ServerLevel level) {
        for (int i = 0; i < m.of().size(); i++) {
            String id = m.of().get(i);
            int asked = 0;
            for (int k = 0; k < m.of().size(); k++) if (m.of().get(k).equals(id)) asked += m.counts().get(k);
            int has = 0;
            for (int k = 0; k < things.size(); k++) if (!out(k) && is(things.get(k), id)) has += things.get(k).getCount();
            if (has < asked) return false;
        }
        return put(made(m, level), false);
    }

    private static boolean is(ItemStack stack, String id) {
        if (stack.isEmpty()) return false;
        OwnItems.Kind own = OwnItems.kind(stack);
        return own != null ? own.id().toString().equals(id) : net.minecraft.core.registries.BuiltInRegistries.ITEM.getKey(stack.getItem()).equals(Identifier.parse(id));
    }

    private void take(String id, int count) {
        for (int i = 0; i < things.size() && count > 0; i++) {
            ItemStack t = things.get(i);
            if (out(i) || !is(t, id)) continue;
            int n = Math.min(count, t.getCount());
            t.shrink(n);
            count -= n;
        }
    }

    /** Whether so much fits, and with {@code really} it goes in. */
    private boolean put(ItemStack what, boolean really) {
        int left = what.getCount();
        if (left == 0) return false;
        boolean apart = java.util.stream.IntStream.range(0, things.size()).anyMatch(this::out);
        for (int pass = 0; pass < 2 && left > 0; pass++) {
            for (int i = 0; i < things.size() && left > 0; i++) {
                ItemStack t = things.get(i);
                if (apart ? !out(i) : place(i) != null && !place(i).fits(what)) continue;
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
