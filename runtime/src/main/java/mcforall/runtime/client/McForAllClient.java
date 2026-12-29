package mcforall.runtime.client;

import mcforall.runtime.Carried;
import mcforall.runtime.CarriedMob;
import mcforall.runtime.CarriedTypes;
import mcforall.runtime.Live;
import mcforall.runtime.OwnItems;
import mcforall.runtime.PlacingItem;
import mcforall.runtime.fx.EffectFromPayload;
import mcforall.runtime.fx.EffectPayload;
import mcforall.runtime.StatusPayload;
import mcforall.runtime.fx.FogPayload;
import mcforall.runtime.fx.MusicPayload;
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

public final class McForAllClient implements ClientModInitializer {
    @Override
    public void onInitializeClient() {
        for (EntityType<?> each : CarriedTypes.all().keySet()) {
            @SuppressWarnings("unchecked")
            EntityType<CarriedMob> type = (EntityType<CarriedMob>) each;
            //? if >=26.4
            //~ EntityRenderers.register(BuiltInClientRegistries.ENTITY_RENDERER, type, context -> new CarriedRenderer(context, CarriedTypes.definition(type)));
            //? else
            EntityRendererRegistry.register(type, context -> new CarriedRenderer(context, CarriedTypes.definition(type)));
            //? end
        }
        // newer versions see by themselves that a texture has holes
        //? if <1.21.6
        //~ for (var b : mcforall.runtime.OwnBlocks.all().values()) {
        //~     if (!b.kind.layer().equals("solid")) net.fabricmc.fabric.api.blockrenderlayer.v1.BlockRenderLayerMap.INSTANCE.putBlock(b, b.kind.layer().equals("cutout") ? net.minecraft.client.renderer.RenderType.cutout() : net.minecraft.client.renderer.RenderType.translucent());
        //~ }
        //? end
        //? if >=1.21.6 <26.1
        //~ for (var b : mcforall.runtime.OwnBlocks.all().values()) {
        //~     if (!b.kind.layer().equals("solid")) net.fabricmc.fabric.api.client.rendering.v1.BlockRenderLayerMap.putBlock(b, net.minecraft.client.renderer.chunk.ChunkSectionLayer.valueOf(b.kind.layer().toUpperCase(java.util.Locale.ROOT)));
        //~ }
        //? end
        ClientPlayNetworking.registerGlobalReceiver(EffectPayload.TYPE, (payload, context) -> EffectPlayer.receive(payload));
        ClientPlayNetworking.registerGlobalReceiver(EffectFromPayload.TYPE, (payload, context) -> EffectPlayer.receive(payload));
        ClientPlayNetworking.registerGlobalReceiver(PlacesPayload.TYPE, (payload, context) -> {
            for (PlacesPayload.Place p : payload.places()) if (context.player().level().getEntity(p.id()) instanceof CarriedMob m) m.place(p);
        });
        ClientPlayNetworking.registerGlobalReceiver(PartPayload.TYPE, (payload, context) -> Director.receive(payload));
        ClientPlayNetworking.registerGlobalReceiver(StatusPayload.TYPE, (payload, context) -> StatusHud.set(payload.all()));
        ClientPlayNetworking.registerGlobalReceiver(FogPayload.TYPE, (payload, context) -> Haze.set(payload.fog().orElse(null)));
        ClientPlayNetworking.registerGlobalReceiver(MusicPayload.TYPE, (payload, context) -> Tunes.receive(payload));
        ClientPlayConnectionEvents.DISCONNECT.register((handler, client) -> client.execute(() -> {
            Haze.clear();
            Tunes.clear();
            StatusHud.set(java.util.List.of());
            Director.clear();
            EffectPlayer.clear();
        }));
        ClientTickEvents.END_LEVEL_TICK.register(EffectPlayer::tick);
        ClientTickEvents.END_LEVEL_TICK.register(level -> {
            var player = net.minecraft.client.Minecraft.getInstance().player;
            if (player != null) for (var e : level.entitiesForRendering()) if (e instanceof CarriedMob m && m.carries()) Carried.take(m, m.went(), player);
        });
        CreativeModeTabEvents.modifyOutputEvent(CreativeModeTabs.SPAWN_EGGS).register(tab -> CarriedTypes.all().values().forEach(d -> tab.accept(PlacingItem.of(d))));
        CreativeModeTabEvents.modifyOutputEvent(CreativeModeTabs.TOOLS_AND_UTILITIES).register(tab -> OwnItems.open().forEach(id -> tab.accept(OwnItems.stack(id, 1, tab.getContext().holders()))));
        Cover.register();
        Tunes.register();
        StatusHud.register();
        //? if >=1.21.6
        HudParts.register();
        //? end
        //? if <1.21.3
        //~ Shaders.register();
        //? end
        //? if <1.21.4
        //~ ItemPictures.register();
        //? end
        if (Live.on()) LiveClient.start();
        if (System.getProperty("mcforall.lab") != null) LabReport.start(System.getProperty("mcforall.lab"));
    }
}
