package mcforall.runtime.client;

import mcforall.runtime.CarriedMob;
import mcforall.runtime.CarriedTypes;
import mcforall.runtime.EntityDefinition;
import mcforall.runtime.OwnItems;
import mcforall.runtime.PlacingItem;
import mcforall.runtime.fx.EffectPayload;
import mcforall.runtime.fx.FogPayload;
import mcforall.runtime.fx.PartPayload;
import mcforall.runtime.fx.PlacesPayload;
import net.fabricmc.api.ClientModInitializer;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientTickEvents;
import net.fabricmc.fabric.api.client.networking.v1.ClientPlayConnectionEvents;
import net.fabricmc.fabric.api.client.networking.v1.ClientPlayNetworking;
import net.fabricmc.fabric.api.creativetab.v1.CreativeModeTabEvents;
//? if >=26.4
//~ import net.minecraft.client.core.registries.BuiltInClientRegistries;
//~ import net.minecraft.client.renderer.entity.EntityRenderers;
//? else
import net.fabricmc.fabric.api.client.rendering.v1.EntityRendererRegistry;
//? end
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.item.CreativeModeTabs;

import java.util.Map;

public final class McForAllClient implements ClientModInitializer {
    @Override
    public void onInitializeClient() {
        for (Map.Entry<EntityType<?>, EntityDefinition> e : CarriedTypes.all().entrySet()) {
            @SuppressWarnings("unchecked")
            EntityType<CarriedMob> type = (EntityType<CarriedMob>) e.getKey();
            //? if >=26.4
            //~ EntityRenderers.register(BuiltInClientRegistries.ENTITY_RENDERER, type, context -> new CarriedRenderer(context, e.getValue()));
            //? else
            EntityRendererRegistry.register(type, context -> new CarriedRenderer(context, e.getValue()));
            //? end
        }
        ClientPlayNetworking.registerGlobalReceiver(EffectPayload.TYPE, (payload, context) -> EffectPlayer.receive(payload));
        ClientPlayNetworking.registerGlobalReceiver(PlacesPayload.TYPE, (payload, context) -> {
            for (PlacesPayload.Place p : payload.places()) if (context.player().level().getEntity(p.id()) instanceof CarriedMob m) m.place(p);
        });
        ClientPlayNetworking.registerGlobalReceiver(PartPayload.TYPE, (payload, context) -> Director.receive(payload));
        ClientPlayNetworking.registerGlobalReceiver(FogPayload.TYPE, (payload, context) -> Haze.set(payload.fog().orElse(null)));
        ClientPlayConnectionEvents.DISCONNECT.register((handler, client) -> client.execute(() -> {
            Haze.clear();
            Director.clear();
        }));
        ClientTickEvents.END_LEVEL_TICK.register(EffectPlayer::tick);
        CreativeModeTabEvents.modifyOutputEvent(CreativeModeTabs.SPAWN_EGGS).register(tab -> CarriedTypes.all().values().forEach(d -> tab.accept(PlacingItem.of(d))));
        CreativeModeTabEvents.modifyOutputEvent(CreativeModeTabs.TOOLS_AND_UTILITIES).register(tab -> OwnItems.all().keySet().forEach(id -> tab.accept(OwnItems.stack(id, 1, tab.getContext().holders()))));
        Cover.register();
        //? if >=1.21.6
        HudParts.register();
        //? end
        //? if <1.21.3
        //~ Shaders.register();
        //? end
        //? if <1.21.4
        //~ ItemPictures.register();
        //? end
        if (System.getProperty("mcforall.lab") != null) LabReport.start(System.getProperty("mcforall.lab"));
    }
}
