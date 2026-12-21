package mcforall.runtime.client;

import com.mojang.blaze3d.pipeline.BindGroupLayout;
import com.mojang.blaze3d.pipeline.BlendFunction;
import com.mojang.blaze3d.pipeline.ColorTargetState;
import com.mojang.blaze3d.pipeline.DepthStencilState;
import com.mojang.blaze3d.pipeline.RenderPipeline;
import com.mojang.blaze3d.platform.CompareOp;
//? if >=26.4
//~ import com.mojang.blaze3d.PrimitiveTopology;
//~ import com.mojang.blaze3d.vertex.DefaultVertexFormat;
//~ import net.minecraft.client.renderer.BindGroupLayouts;
//? end
import mcforall.runtime.fx.EffectDefinition;
import mcforall.runtime.fx.EffectDefinition.Emitter;
//? if >=26.4
//~ import net.minecraft.client.renderer.pipeline.RenderPipelines;
//? else
import mcforall.runtime.mixin.client.RenderPipelinesAccessor;
//? end
import net.minecraft.client.Camera;
import net.minecraft.client.multiplayer.ClientLevel;
import net.minecraft.client.particle.SingleQuadParticle;
//? if >=1.21.9
import net.minecraft.client.renderer.state.level.QuadParticleRenderState;
//? else
//~ import com.mojang.blaze3d.vertex.PoseStack;
//~ import com.mojang.blaze3d.vertex.VertexConsumer;
//~ import net.minecraft.client.particle.ParticleRenderType;
//~ import net.minecraft.client.renderer.MultiBufferSource;
//~ import net.minecraft.client.renderer.RenderType;
//? end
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
//? if >=1.21.9
final class EffectParticle extends SingleQuadParticle {
//? else
//~ final class EffectParticle extends net.minecraft.client.particle.Particle {
//? end
    private static final float TICK = 0.05f;
    //? if >=26.4
    //~ /** Colors are already multiplied by their opacity, so light (opacity 0) and smoke (1) can be drawn in one go, in order. */
    //~ private static RenderPipeline pipeline(net.minecraft.client.renderer.oit.OitStage stage) {
        //~ return RenderPipelines.dynamicPipeline(stage, "mcforall_effect", s -> RenderPipelines.finishDynamicPipeline(
                //~ RenderPipeline.builder(RenderPipelines.MATRICES_FOG_SNIPPET)
                        //~ .withVertexShader(Identifier.fromNamespaceAndPath("mcforall", "core/effect"))
                        //~ .withFragmentShader(Identifier.fromNamespaceAndPath("mcforall", "core/effect"))
                        //~ .withBindGroupLayout(BindGroupLayouts.SAMPLER0).withBindGroupLayout(BindGroupLayouts.SAMPLER2)
                        //~ .withBindGroupLayout(SoftDepth.LAYOUT).withCull(false)
                        //~ .withVertexBinding(0, DefaultVertexFormat.PARTICLE).withPrimitiveTopology(PrimitiveTopology.QUADS),
                //~ "mcforall_effect", true, s, plain -> plain.withColorTargetState(new ColorTargetState(BlendFunction.TRANSLUCENT_PREMULTIPLIED_ALPHA))
                        //~ .withDepthStencilState(new DepthStencilState(CompareOp.GREATER_THAN_OR_EQUAL, false))));
    //~ }
    //? else if >=1.21.5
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
    //? end
    //? if >=26.3 <26.4
    //~ /** The same for the option "improved transparency", which sorts everything see-through per pixel. */
    //~ private static final net.minecraft.client.renderer.oit.OitPipelineSet SORTED = net.minecraft.client.renderer.oit.OitPipelineSet.builder("mcforall_effect",
            //~ RenderPipeline.builder(RenderPipelinesAccessor.mcforall$sortedParticle())
                    //~ .withVertexShader(Identifier.fromNamespaceAndPath("mcforall", "core/effect"))
                    //~ .withFragmentShader(Identifier.fromNamespaceAndPath("mcforall", "core/effect"))
                    //~ .withBindGroupLayout(SoftDepth.LAYOUT).withCull(false)).build();
    //? end
    //? if >=1.21.9
    private static final Map<Identifier, Layer> LAYERS = new ConcurrentHashMap<>();

    /** The game loads a picture when it first draws it, but in some versions that is halfway a render pass, where it cannot. */
    private static Identifier loaded(Identifier sheet) {
        net.minecraft.client.Minecraft.getInstance().getTextureManager().getTexture(sheet);
        return sheet;
    }

    //? else
    //~ private static final Map<Identifier, RenderType> LAYERS = new ConcurrentHashMap<>();
    //? end

    private final EffectDefinition effect;
    private final Emitter emitter;
    //? if >=1.21.9
    private final Layer layer;
    //? else
    //~ private final RenderType layer;
    //? end
    private final float scale, life, turn, u0, v0, u1, v1;
    private final Vector3f way;                          // for a piece of a line: how it lies
    private final EffectPlayer.Source source;            // what it stays with, or null
    private final Vec3 side, up;                         // how a picture hangs that stands square to the way of the effect
    private EffectPlayer.Circle circle;                  // what it goes around, or null
    private Vec3 middle;
    private Vec3 anchor;
    private float seconds;

    /** One that goes around {@code middle}. */
    EffectParticle(ClientLevel level, EffectDefinition effect, Emitter e, Vec3 middle, float scale, float late, EffectPlayer.Circle circle,
                   EffectPlayer.Source source, Vec3 side, Vec3 up) {
        this(level, effect, e, middle, Vec3.ZERO, scale, late, null, source, side, up);
        this.circle = circle;
        this.middle = middle;
        Vec3 at = around(late), next = around(late + TICK);
        setPos(at.x, at.y, at.z);
        xo = x;
        yo = y;
        zo = z;
        go(next.subtract(at).scale(1 / TICK));
    }

    private Vec3 around(float seconds) {
        return middle.add(circle.place(seconds, Math.min(1, seconds / life)).scale(scale));
    }

    private void go(Vec3 speed) {
        xd = speed.x;
        yd = speed.y;
        zd = speed.z;
    }

    EffectParticle(ClientLevel level, EffectDefinition effect, Emitter e, Vec3 at, Vec3 speed, float scale, float late, Vector3f way,
                   EffectPlayer.Source source, Vec3 side, Vec3 up) {
        //? if >=1.21.9
        super(level, at.x, at.y, at.z, null);
        //? else
        //~ super(level, at.x, at.y, at.z);
        //? end
        this.effect = effect;
        this.emitter = e;
        this.scale = scale;
        //? if >=26.4
        //~ this.layer = LAYERS.computeIfAbsent(effect.sheet(), s -> new Layer(true, loaded(s), EffectParticle::pipeline));
        //? else if >=26.3
        //~ this.layer = LAYERS.computeIfAbsent(effect.sheet(), s -> new Layer(true, loaded(s), PIPELINE, SORTED));
        //? else if >=1.21.9
        this.layer = LAYERS.computeIfAbsent(effect.sheet(), s -> new Layer(true, loaded(s), PIPELINE));
        //? else
        //~ this.layer = LAYERS.computeIfAbsent(effect.sheet(), SoftDepth::layer);
        //? end
        this.life = Mth.lerp(random.nextFloat(), e.lifeLow(), e.lifeHigh());
        this.lifetime = Math.max(1, Mth.ceil(life / TICK));
        this.seconds = late;
        boolean any = Float.isNaN(e.angle());
        this.turn = (any ? random.nextFloat() * 2 - 1 : 1) * e.spin() * Mth.DEG_TO_RAD;
        this.roll = this.oRoll = any ? e.spin() > 0 ? random.nextFloat() * Mth.TWO_PI : 0 : e.angle() * Mth.DEG_TO_RAD;
        this.side = side;
        this.up = up;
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
            if (anchor != null && circle != null) middle = middle.add(now.subtract(anchor));
            else if (anchor != null) setPos(x + now.x - anchor.x, y + now.y - anchor.y, z + now.z - anchor.z);
            anchor = now;
        }
        if (circle != null) {
            Vec3 at = around(seconds);
            setPos(at.x, at.y, at.z);
            go(new Vec3(x - xo, y - yo, z - zo).scale(1 / TICK));
            roll += turn * TICK;
            return;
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

    //? if >=1.21.9
    @Override
    protected Layer getLayer() {
        return layer;
    }

    @Override
    public void extract(QuadParticleRenderState state, Camera camera, float partialTick) {
    //? else if <1.21.4
    //~ @Override
    //~ public ParticleRenderType getRenderType() {
        //~ return ParticleRenderType.CUSTOM;
    //~ }

    //~ /** ParticleEngineMixin draws what is in these buffers after the last particle. */
    //~ @Override
    //~ public void render(VertexConsumer none, Camera camera, float partialTick) {
        //~ MultiBufferSource buffers = net.minecraft.client.Minecraft.getInstance().renderBuffers().bufferSource();
    //? else
    //~ @Override
    //~ public ParticleRenderType getRenderType() {
        //~ return ParticleRenderType.CUSTOM;
    //~ }

    //~ @Override
    //~ public void render(VertexConsumer out, Camera camera, float partialTick) {}

    //~ @Override
    //~ public void renderCustom(PoseStack stack, MultiBufferSource buffers, Camera camera, float partialTick) {
    //? end
        float u = Math.clamp((seconds + partialTick * TICK) / life, 0f, 1f);
        float half = Emitter.at(emitter.size(), 1, 0, u) * scale / 2;
        float alpha = Emitter.at(emitter.color(), 4, 3, u);
        if (half <= 0 || alpha <= 0.004f) return;
        Vec3 eye = camera.position();
        float px = (float) (Mth.lerp(partialTick, xo, x) - eye.x), py = (float) (Mth.lerp(partialTick, yo, y) - eye.y),
                pz = (float) (Mth.lerp(partialTick, zo, z) - eye.z);
        Quaternionf q = switch (emitter.facing()) {
            case "ground" -> new Quaternionf().rotationX(-Mth.HALF_PI).rotateZ(Mth.lerp(partialTick, oRoll, roll));
            case "forward" -> upright().rotateZ(Mth.lerp(partialTick, oRoll, roll));
            case "speed" -> along(px, py, pz);
            default -> new Quaternionf(camera.rotation()).rotateZ(Mth.lerp(partialTick, oRoll, roll));
        };
        int color = ARGB.colorFromFloat(alpha, Emitter.at(emitter.color(), 4, 0, u), Emitter.at(emitter.color(), 4, 1, u), Emitter.at(emitter.color(), 4, 2, u));
        int soft = Math.min(127, Math.round(emitter.soft() * half * 2 * 16)) << 8; // unused bits of the light, see effect.vsh
        if (soft > 0) SoftDepth.want();
        int light = (emitter.light() ? LightCoordsUtil.FULL_BRIGHT : getLightCoords(partialTick)) | soft;
        //? if >=1.21.9
        state.add(layer, px, py, pz, q.x, q.y, q.z, q.w, half, u0, u1, v0, v1, color, light);
        //? else
        //~ VertexConsumer out = buffers.getBuffer(layer);
        //~ for (int i = 0; i < 4; i++) {
            //~ boolean right = i < 2, top = i == 1 || i == 2;
            //~ Vector3f at = new Vector3f(right ? half : -half, top ? half : -half, 0).rotate(q).add(px, py, pz);
            //~ out.addVertex(at.x, at.y, at.z).setUv(right ? u1 : u0, top ? v0 : v1).setColor(color).setLight(light);
        //~ }
        //? end
    }

    /** Square to the way that the effect goes. */
    private Quaternionf upright() {
        if (side == null) return new Quaternionf();
        Vector3f right = side.scale(-1).toVector3f(), top = up.toVector3f();
        return new Quaternionf().setFromNormalized(new Matrix3f(right, top, new Vector3f(right).cross(top)));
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
