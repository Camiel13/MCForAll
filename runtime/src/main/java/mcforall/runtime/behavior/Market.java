package mcforall.runtime.behavior;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import mcforall.runtime.Live;
import net.fabricmc.loader.api.FabricLoader;
import net.fabricmc.loader.api.ModContainer;
import net.minecraft.world.entity.npc.villager.AbstractVillager;
import net.minecraft.world.item.trading.MerchantOffers;

import java.io.Reader;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/** What villagers and the wandering trader sell and buy more than the game gives them. It is added when the game chooses their offers, so once per level. */
public final class Market {
    private static final int[] XP = {2, 5, 10, 15, 30};    // about what the game gives a villager for an offer of each level
    private static final int MOST = 12;                    // how often, before it has to work again
    private static final float CHANGES = 0.05f;

    /** {@code level}: 1 to 5. {@code who}: professions, and "minecraft:wandering_trader", which has no level. */
    private record Stall(Set<String> who, int level, float chance, List<Trade.Offer> offers) {}

    private static List<Stall> all = List.of();

    private Market() {}

    public static Runnable read() {
        List<Stall> out = new ArrayList<>();
        for (ModContainer mod : FabricLoader.getInstance().getAllMods()) {
            Path file = Live.find(mod, "mcforall/trades.json").orElse(null);
            if (file == null) continue;
            try (Reader in = Files.newBufferedReader(file)) {
                for (JsonElement e : JsonParser.parseReader(in).getAsJsonArray()) {
                    JsonObject o = e.getAsJsonObject();
                    Set<String> who = new HashSet<>();
                    o.getAsJsonArray("who").forEach(w -> who.add(w.getAsString()));
                    List<Trade.Offer> offers = new ArrayList<>();
                    o.getAsJsonArray("offers").forEach(x -> offers.add(Trade.Offer.of(x.getAsJsonObject())));
                    out.add(new Stall(who, o.get("level").getAsInt(), o.get("chance").getAsFloat(), offers));
                }
            } catch (Exception e) {
                throw new IllegalStateException("Cannot read the MCForAll trades of mod " + mod.getMetadata().getId(), e);
            }
        }
        return () -> all = List.copyOf(out);
    }

    /** {@code level}: which it has now, or 0 when it has none. */
    public static void stock(AbstractVillager who, String kind, int level) {
        for (Stall s : all) {
            if (!s.who.contains(kind) || level != 0 && level != s.level) continue;
            MerchantOffers list = who.getOffers();
            for (Trade.Offer o : s.offers) {
                if (who.getRandom().nextFloat() < s.chance) list.add(o.made(who.registryAccess(), 0, o.most() == 0 ? MOST : o.most(), XP[Math.max(level, 1) - 1], CHANGES));
            }
        }
    }
}
