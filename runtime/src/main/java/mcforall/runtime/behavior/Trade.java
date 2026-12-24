package mcforall.runtime.behavior;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import mcforall.runtime.CarriedMob;
import mcforall.runtime.OwnItems;
import net.minecraft.core.RegistryAccess;
import net.minecraft.core.component.DataComponentExactPredicate;
import net.minecraft.core.component.DataComponents;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.sounds.SoundEvent;
import net.minecraft.sounds.SoundEvents;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.SimpleMenuProvider;
import net.minecraft.world.entity.player.Inventory;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.inventory.MerchantMenu;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.trading.ItemCost;
import net.minecraft.world.item.trading.Merchant;
import net.minecraft.world.item.trading.MerchantOffer;
import net.minecraft.world.item.trading.MerchantOffers;
import net.minecraft.world.level.storage.ValueInput;
import net.minecraft.world.level.storage.ValueOutput;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Optional;

/** A shop, in the trading screen of the game. Every player buys from the same stock, which is full again after {@code again} seconds. */
final class Trade implements Behavior {
    private static final double FAR = 8;                   // blocks

    /** {@code most}: how often it can be done before the stock is empty, 0 for always. */
    record Offer(String cost, int costs, String also, int alsoCosts, String gives, int count, int most) {
        static Offer of(JsonObject o) {
            boolean also = !o.get("also").isJsonNull();
            return new Offer(o.get("cost").getAsString(), o.get("cost_count").getAsInt(), also ? o.get("also").getAsString() : null, also ? o.get("also_count").getAsInt() : 0,
                    o.get("gives").getAsString(), o.get("gives_count").getAsInt(), o.get("most").getAsInt());
        }

        /** As the game has them. {@code xp}: for who sells it. {@code changes}: how much its price goes up and down. */
        MerchantOffer made(RegistryAccess all, int uses, int most, int xp, float changes) {
            return new MerchantOffer(Trade.cost(cost, costs, all), also == null ? Optional.empty() : Optional.of(Trade.cost(also, alsoCosts, all)), Talk.stack(gives, count, all), uses, most, xp, changes);
        }
    }

    private final CarriedMob mob;
    private final List<Offer> offers = new ArrayList<>();
    private final int[] sold;
    private final Names.Items item;
    private final String when;
    private final JsonElement title;
    private final int again;
    private final SoundEvent sound;
    private int heard = -1;
    private int left;

    Trade(CarriedMob mob, Behaviors.Params p) {
        this.mob = mob;
        item = Names.items(p.json(), "item");
        when = p.text("when", null);
        title = p.json().get("title");
        again = (int) Math.round(Behaviors.clampFinite(p.number("again", 1200), 1200, 1, 86400) * 20);
        SoundEvent own = mcforall.runtime.Life.sound(p.json().get("sound"));
        sound = own != null ? own : SoundEvents.VILLAGER_YES;
        for (JsonElement e : p.json().getAsJsonArray("steps")) offers.add(Offer.of(e.getAsJsonObject()));
        sold = new int[offers.size()];
    }

    @Override
    public boolean used(CarriedMob mob, Player player, InteractionHand hand, ItemStack stack) {
        Talk talk = mob.behavior(Talk.class);
        if (talk != null && talk.sells() || !(player instanceof ServerPlayer p) || mob.isDeadOrDying() || mob.getTarget() == player || !mob.holds(when, player)
                || !item.none() && !item.has(stack)) return false;
        open(p);
        return true;
    }

    void open(ServerPlayer p) {
        Till till = new Till(p);
        till.setTradingPlayer(p);
        Component above = title == null || title.isJsonNull() ? mob.getDisplayName() : Words.of(title, p);
        p.openMenu(new SimpleMenuProvider((id, inventory, who) -> new Counter(id, inventory, till), above))
                .ifPresent(id -> p.sendMerchantOffers(id, till.getOffers(), 1, 0, false, false));
    }

    /** What has to be paid. One of our own items has to be that item, whatever a player called it or wore off it. */
    private static ItemCost cost(String id, int count, RegistryAccess all) {
        ItemStack one = Talk.stack(id, count, all);
        if (OwnItems.kind(one) == null) return new ItemCost(one.getItem(), count);
        DataComponentExactPredicate asks = DataComponentExactPredicate.allOf(one.getComponentsPatch().forget(t -> t == DataComponents.DAMAGE || t == DataComponents.ENCHANTMENTS).split().added());
        return new ItemCost(BuiltInRegistries.ITEM.wrapAsHolder(one.getItem()), count, asks);
    }

    @Override
    public void tick(CarriedMob mob) {
        if (left > 0 && --left == 0) Arrays.fill(sold, 0);
    }

    @Override
    public void save(ValueOutput out) {
        if (left > 0) out.putString("mcforall_trade", left + " " + String.join(" ", Arrays.stream(sold).mapToObj(Integer::toString).toList()));
    }

    @Override
    public void load(ValueInput in) {
        String[] was = in.getStringOr("mcforall_trade", "").split(" ");
        if (was.length != sold.length + 1) return;
        try {
            left = Math.min(again, Integer.parseInt(was[0]));
            for (int i = 0; i < sold.length; i++) sold[i] = Integer.parseInt(was[i + 1]);
        } catch (NumberFormatException e) {
            mcforall.runtime.McForAll.LOGGER.warn("[MCForAll] Ignoring a stock that is none: '{}'", String.join(" ", was));
        }
    }

    /** The screen of the game. When a player takes everything at once, the game wants to play a sound where the merchant stands, and expects a creature there: ours plays its own. */
    private static final class Counter extends MerchantMenu {
        private final Till till;

        Counter(int id, Inventory inventory, Till till) {
            super(id, inventory, till);
            this.till = till;
        }

        @Override
        public ItemStack quickMoveStack(Player p, int slot) {
            till.quick = true;
            try {
                return super.quickMoveStack(p, slot);
            } finally {
                till.quick = false;
            }
        }
    }

    /** One player at the counter. */
    private final class Till implements Merchant {
        private final MerchantOffers list = new MerchantOffers();
        private Player customer;
        private boolean quick;

        Till(ServerPlayer p) {
            for (int i = 0; i < offers.size(); i++) {
                Offer o = offers.get(i);
                list.add(o.made(p.registryAccess(), o.most == 0 ? 0 : sold[i], o.most == 0 ? Integer.MAX_VALUE : o.most, 0, 0f));
            }
        }

        @Override
        public void setTradingPlayer(Player p) {
            customer = p;
        }

        @Override
        public Player getTradingPlayer() {
            return mob.isRemoved() || mob.isDeadOrDying() || customer != null && customer.distanceToSqr(mob) > FAR * FAR ? null : customer;
        }

        /** Asked by the game from 1.21.5 on; before that it compares the player above. */
        public boolean stillValid(Player p) {
            return p == getTradingPlayer();
        }

        @Override
        public MerchantOffers getOffers() {
            return list;
        }

        @Override
        public void overrideOffers(MerchantOffers other) {}

        @Override
        public void notifyTrade(MerchantOffer offer) {
            offer.increaseUses();
            if (heard != mob.tickCount) mob.playSound(sound);                // once, also when somebody buys all of it in one go
            heard = mob.tickCount;
            int i = list.indexOf(offer);
            if (i < 0 || offers.get(i).most == 0) return;
            sold[i]++;
            if (left == 0) left = again;
        }

        @Override
        public void notifyTradeUpdated(ItemStack stack) {}

        @Override
        public int getVillagerXp() {
            return 0;
        }

        @Override
        public void overrideXp(int xp) {}

        @Override
        public boolean showProgressBar() {
            return false;
        }

        @Override
        public SoundEvent getNotifyTradeSound() {
            return sound;
        }

        @Override
        public boolean isClientSide() {
            return quick;
        }
    }
}
