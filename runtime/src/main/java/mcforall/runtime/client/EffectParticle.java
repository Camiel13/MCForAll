package mcforall.runtime.client;

import com.mojang.blaze3d.pipeline.BindGroupLayout;
import com.mojang.blaze3d.pipeline.BlendFunction;
import com.mojang.blaze3d.pipeline.ColorTargetState;
import com.mojang.blaze3d.pipeline.DepthStencilState;
import com.mojang.blaze3d.pipeline.RenderPipeline;
import com.mojang.blaze3d.platform.CompareOp;
import mcforall.runtime.fx.EffectDefinition;
import mcforall.runtime.fx.EffectDefinition.Emitter;
import mcforall.runtime.mixin.client.RenderPipelinesAccessor;
import net.minecraft.client.Camera;
import net.minecraft.client.multiplayer.ClientLevel;
import net.minecraft.client.particle.SingleQuadParticle;
import net.minecraft.client.renderer.state.level.QuadParticleRenderState;
import net.minecraft.resources.Identifier;
import net.minecraft.util.ARGB;
import net.minecraft.util.LightCoordsUtil;
import net.minecraft.util.Mth;
import net.minecraft.world.phys.Vec3;
import org.joml.Matrix3f;
import org.joml.Quaternionf;
import org.joml.Vector3f;

import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/** One particle of an effect. Vanilla keeps and draws it; its picture, color and movement come from the effect file. */
final class EffectParticle extends SingleQuadParticle {
    private static final float TICK = 0.05f;
    /** Colors are already multiplied by their opacity, so light (opacity 0) and smoke (1) can be drawn in one go, in order. */
    static final RenderPipeline PIPELINE = RenderPipeline.builder(RenderPipelinesAccessor.mcforall$particle())
            .withLocation(Identifier.fromNamespaceAndPath("mcforall", "pipeline/effect"))
            .withVertexShader(Identifier.fromNamespaceAndPath("mcforall", "core/effect"))
            .withFragmentShader(Identifier.fromNamespaceAndPath("mcforall", "core/effect"))
            .withColorTargetState(new ColorTargetState(BlendFunction.TRANSLUCENT_PREMULTIPLIED_ALPHA))
            .withDepthStencilState(new DepthStencilState(CompareOp.GREATER_THAN_OR_EQUAL, false))
            .withCull(false)
            .withBindGroupLayout(BindGroupLayout.builder().withSampler(SoftDepth.SAMPLER).build())
            .build();
    private static final Map<Identifier, Layer> LAYERS = new ConcurrentHashMap<>();

    private final EffectDefinition effect;
    private final Emitter emitter;
    private final Layer layer;
    private final float scale, life, turn, u0, v0, u1, v1;
    private final Vector3f way;                          // for a piece of a line: how it lies
    private final EffectPlayer.Source source;            // what it stays with, or null
    private Vec3 anchor;
    private float seconds;

    EffectParticle(ClientLevel level, EffectDefinition effect, Emitter e, Vec3 at, Vec3 speed, float scale, float late, Vector3f way,
                   EffectPlayer.Source source) {
        super(level, at.x, at.y, at.z, null);
        this.effect = effect;
        this.emitter = e;
        this.scale = scale;
        this.layer = LAYERS.computeIfAbsent(effect.sheet(), s -> new Layer(true, s, PIPELINE));
        this.life = Mth.lerp(random.nextFloat(), e.lifeLow(), e.lifeHigh());
        this.lifetime = Math.max(1, Mth.ceil(life / TICK));
        this.seconds = late;
        this.turn = (random.nextFloat() * 2 - 1) * e.spin() * Mth.DEG_TO_RAD;
        this.roll = this.oRoll = e.spin() > 0 ? random.nextFloat() * Mth.TWO_PI : 0;
        this.xd = speed.x;                             // blocks per second
        this.yd = speed.y;
        this.zd = speed.z;
        int[] s = e.sprite();
        int frame = s[0] + random.nextInt(s[4]) * s[3];
        this.u0 = frame / effect.sheetWidth();
        this.u1 = (frame + s[2]) / effect.sheetWidth();
        this.v0 = s[1] / effect.sheetHeight();
        this.v1 = (s[1] + s[2]) / effect.sheetHeight();
        setSize(0.1f, 0.1f);
        setPos(at.x, at.y, at.z);
        this.hasPhysics = e.collide();
        this.way = way;
        this.source = source;
        this.anchor = source == null ? null : source.at();
    }

    @Override
    public void tick() {
        xo = x;
        yo = y;
        zo = z;
        oRoll = roll;
        seconds += TICK;
        if (seconds >= life) {
            remove();
            return;
        }
        if (source != null) {
            Vec3 now = source.at();
            if (now == null) {
                remove();
                return;
            }
            if (anchor != null) setPos(x + now.x - anchor.x, y + now.y - anchor.y, z + now.z - anchor.z);
            anchor = now;
        }
        double slow = Math.exp(-emitter.drag() * TICK);
        xd *= slow;
        yd = yd * slow - emitter.gravity() * scale * TICK;
        zd *= slow;
        double wanted = yd * TICK;
        move(xd * TICK, wanted, zd * TICK);
        if (hasPhysics && Math.abs(y - yo) < Math.abs(wanted) * 0.5) { // hit the ground: slides on a little
            xd *= 0.7;
            yd = 0;
            zd *= 0.7;
            roll = oRoll;
        } else {
            roll += turn * TICK;
        }
    }

    @Override
    protected Layer getLayer() {
        return layer;
    }

    @Override
    public void extract(QuadParticleRenderState state, Camera camera, float partialTick) {
        float u = Math.clamp((seconds + partialTick * TICK) / life, 0f, 1f);
        float half = Emitter.at(emitter.size(), 1, 0, u) * scale / 2;
        float alpha = Emitter.at(emitter.color(), 4, 3, u);
        if (half <= 0 || alpha <= 0.004f) return;
        Vec3 eye = camera.position();
        float px = (float) (Mth.lerp(partialTick, xo, x) - eye.x), py = (float) (Mth.lerp(partialTick, yo, y) - eye.y),
                pz = (float) (Mth.lerp(partialTick, zo, z) - eye.z);
        Quaternionf q = switch (emitter.facing()) {
            case "ground" -> new Quaternionf().rotationX(-Mth.HALF_PI);
            case "speed" -> along(px, py, pz);
            default -> new Quaternionf(camera.rotation()).rotateZ(Mth.lerp(partialTick, oRoll, roll));
        };
        int color = ARGB.colorFromFloat(alpha, Emitter.at(emitter.color(), 4, 0, u), Emitter.at(emitter.color(), 4, 1, u), Emitter.at(emitter.color(), 4, 2, u));
        int soft = Math.min(127, Math.round(emitter.soft() * half * 2 * 16)) << 8; // unused bits of the light, see effect.vsh
        state.add(layer, px, py, pz, q.x, q.y, q.z, q.w, half, u0, u1, v0, v1, color,
                (emitter.light() ? LightCoordsUtil.FULL_BRIGHT : getLightCoords(partialTick)) | soft);
    }

    /** Its top points where it goes, and its face to the camera. */
    private Quaternionf along(float px, float py, float pz) {
        Vector3f up = way != null ? new Vector3f(way) : new Vector3f((float) xd, (float) yd, (float) zd);
        if (up.lengthSquared() < 1e-6f) up.set(0, 1, 0);
        up.normalize();
        Vector3f right = new Vector3f(px, py, pz).cross(up);
        if (right.lengthSquared() < 1e-6f) right.set(1, 0, 0);
        right.normalize();
        return new Quaternionf().setFromNormalized(new Matrix3f(right, up, new Vector3f(right).cross(up)));
    }
}
