package mcforall.runtime.client;

import mcforall.runtime.CarriedTypes;
import mcforall.runtime.OwnItems;
import mcforall.runtime.PlacingItem;
import net.fabricmc.fabric.api.client.model.loading.v1.ModelLoadingPlugin;
import net.minecraft.client.resources.model.BakedModel;
import net.minecraft.client.resources.model.ModelManager;
import net.minecraft.resources.Identifier;
import net.minecraft.world.item.ItemStack;

import java.util.ArrayList;
import java.util.List;

/** The pictures of our items, for the versions in which an item cannot say by itself how it looks. */
public final class ItemPictures {
    private ItemPictures() {}

    static void register() {
        List<Identifier> ours = new ArrayList<>(OwnItems.all().keySet());
        CarriedTypes.all().values().forEach(d -> ours.add(d.id()));
        ModelLoadingPlugin.register(c -> c.addModels(ours.stream().map(ItemPictures::model).toList()));
    }

    private static Identifier model(Identifier id) {
        return id.withPrefix("item/");
    }

    /** How this one looks, or null when it is not ours. */
    public static BakedModel of(ItemStack stack, ModelManager models) {
        OwnItems.Kind k = OwnItems.kind(stack);
        Identifier id = k != null ? k.id() : PlacingItem.id(stack);
        return id == null ? null : models.getModel(model(id));
    }
}
