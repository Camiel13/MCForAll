package mcforall.runtime.client;

import mcforall.runtime.CarriedMob;
import mcforall.runtime.CarriedTypes;
import mcforall.runtime.EntityDefinition;
import mcforall.runtime.fx.EffectPayload;
import mcforall.runtime.fx.FogPayload;
import net.fabricmc.api.ClientModInitializer;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientTickEvents;
import net.fabricmc.fabric.api.client.networking.v1.ClientPlayConnectionEvents;
import net.fabricmc.fabric.api.client.networking.v1.ClientPlayNetworking;
import net.fabricmc.fabric.api.client.rendering.v1.EntityRendererRegistry;
import net.fabricmc.loader.api.FabricLoader;
import net.minecraft.world.entity.EntityType;

import java.util.Map;

public final class McForAllClient implements ClientModInitializer {
    @Override
    public void onInitializeClient() {
        if (!FabricLoader.getInstance().isModLoaded("geckolib")) {
            throw new IllegalStateException("MCForAll needs GeckoLib on the client: install it from https://modrinth.com/mod/geckolib");
        }
        for (Map.Entry<EntityType<?>, EntityDefinition> e : CarriedTypes.all().entrySet()) {
            @SuppressWarnings("unchecked")
            EntityType<CarriedMob> type = (EntityType<CarriedMob>) e.getKey();
            EntityRendererRegistry.register(type, context -> new CarriedRenderer(context, e.getValue()));
        }
        ClientPlayNetworking.registerGlobalReceiver(EffectPayload.TYPE, (payload, context) -> EffectPlayer.receive(payload));
        ClientPlayNetworking.registerGlobalReceiver(FogPayload.TYPE, (payload, context) -> Haze.set(payload.fog().orElse(null)));
        ClientPlayConnectionEvents.DISCONNECT.register((handler, client) -> Haze.clear());
        ClientTickEvents.END_LEVEL_TICK.register(EffectPlayer::tick);
        Glare.register();
        if (System.getProperty("mcforall.lab") != null) LabReport.start(System.getProperty("mcforall.lab"));
    }
}
