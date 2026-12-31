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
import mcforall.runtime.fx.Piece;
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
import net.minecraft.core.BlockPos;
import net.minecraft.resources.Identifier;
import net.minecraft.util.ARGB;
import net.minecraft.util.LightCoordsUtil;
import net.minecraft.util.Mth;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.phys.Vec3;
import org.joml.Matrix3f;
import org.joml.Quaternionf;
import org.joml.Vector3f;

import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/** One particle of an effect. Vanilla keeps and draws it; its picture, color and movement come from the effect file. */
//? if >=1.21.9
public final class EffectParticle extends SingleQuadParticle {
//? else
//~ public final class EffectParticle extends net.minecraft.client.particle.Particle {
//? end
    private static final float TICK = 0.05f, THICK = 0.25f;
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
    private static final Map<Identifier, Layer> LAYERS = new ConcurrentHashMap<>(), PLAIN = new ConcurrentHashMap<>();

    /** The game loads a picture when it first draws it, but in some versions that is halfway a render pass, where it cannot. */
    private static Identifier loaded(Identifier sheet) {
        net.minecraft.client.Minecraft.getInstance().getTextureManager().getTexture(sheet);
        return sheet;
    }

    //? else
    //~ private static final Map<Identifier, RenderType> LAYERS = new ConcurrentHashMap<>(), PLAIN = new ConcurrentHashMap<>();
    //? end

    // plain: as the game draws its own see-through particles, for a shader pack
    //? if >=26.4
    //~ private static Layer plain(Identifier sheet) {
    //~     return new Layer(true, loaded(ShaderPack.plain(sheet)), Layer.TRANSLUCENT.pipelineProvider());
    //~ }
    //? else if >=26.3
    //~ private static Layer plain(Identifier sheet) {
    //~     return new Layer(true, loaded(ShaderPack.plain(sheet)), Layer.TRANSLUCENT.pipeline(), Layer.TRANSLUCENT.oitPipelineSet());
    //~ }
    //? else if >=1.21.9
    private static Layer plain(Identifier sheet) {
        return new Layer(true, loaded(ShaderPack.plain(sheet)), Layer.TRANSLUCENT.pipeline());
    }
    //? end

    private final EffectDefinition effect;
    private final Emitter emitter;
    //? if >=1.21.9
    private final Layer layer;
    //? else
    //~ private final RenderType layer;
    //? end
    private final float scale, life, turn, line, v0, v1, swing, large;      // large: how large it is among those of its kind, 1 is the largest
    private final int first;                             // which picture it has, or begins with
    private final Vector3f way;                          // for a piece of a line: how it lies
    private final EffectPlayer.Source source;            // what it stays with, or null
    private final Vec3 side, up;                         // how a picture hangs that stands square to the way of the effect
    private EffectPlayer.Circle circle;                  // what it goes around, or null
    private Vec3 middle;
    private Vec3 anchor;
    private final Mark mark;                             // how it lies on the ground, or null
    private float litWhen = -1;                          // the moment of the light in `lit`
    private int lit;
    private float seconds, owed, further;                // further: degrees that it went around more than usual

    /** One piece of a line. */
    EffectParticle(ClientLevel level, EffectDefinition effect, Emitter e, Piece piece, float scale) {
        this(level, effect, e, piece.at(), Vec3.ZERO, scale, 0, piece, null, null, null);
    }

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
        return middle.add(circle.place(seconds, Math.min(1, seconds / life), further).scale(scale));
    }

    private void go(Vec3 speed) {
        xd = speed.x;
        yd = speed.y;
        zd = speed.z;
    }

    EffectParticle(ClientLevel level, EffectDefinition effect, Emitter e, Vec3 at, Vec3 speed, float scale, float late, Piece piece,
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
        this.first = random.nextInt(s[4]);
        this.swing = random.nextFloat() * Mth.TWO_PI;
        this.large = 1 - e.more().vary() * random.nextFloat();
        this.v0 = s[1] / effect.sheetHeight();
        this.v1 = (s[1] + s[2]) / effect.sheetHeight();
        setSize(0.1f, 0.1f);
        setPos(at.x, at.y, at.z);
        this.way = piece == null ? null : piece.way().toVector3f();
        this.line = piece == null ? 0 : piece.length();
        this.source = source;
        this.anchor = source == null ? null : source.at();
        this.mark = e.marks() ? new Mark(e.facing().equals("surface"), e.more().runs()) : null;
        if (mark != null) mark.look(level, at, e.widest() * scale / 2, e.swims());
    }

    /**
     * How far it is from the eye, for the order in which they are drawn. What lies on the ground is under all the rest. Light is as thick as it is wide, so it counts from a quarter of its size nearer: else
     * a puff that floats through the middle of it puts it out for a moment.
     */
    double far(Vec3 eye, float partialTick) {
        if (mark != null) return Double.MAX_VALUE;
        double far = Math.sqrt(eye.distanceToSqr(Mth.lerp(partialTick, xo, x), Mth.lerp(partialTick, yo, y), Mth.lerp(partialTick, zo, z)));
        return emitter.light() ? far - THICK * scale * large * Emitter.at(emitter.size(), 1, 0, Math.min(1, seconds / life)) : far;
    }

    /** All the room that it takes, for who wants to know whether it is in view. */
    public net.minecraft.world.phys.AABB whole() {
        double far = line > 0 ? line / 2 : Emitter.at(emitter.size(), 1, 0, Math.clamp(seconds / life, 0f, 1f)) * scale * large / 2 * (emitter.more().stretch() > 0 ? EffectDefinition.TALLEST : emitter.more().tall()) * 1.42;
        return new net.minecraft.world.phys.AABB(x, y, z, x, y, z).inflate(far + 0.1);
    }

    @Override
    public void tick() {
        xo = x;
        yo = y;
        zo = z;
        oRoll = roll;
        seconds += TICK;
        if (seconds >= life) {
            end();
            return;
        }
        if (source != null) {
            Vec3 now = source.at();
            if (now == null) {
                remove();
                return;
            }
            if (circle != null) {
                Vec3 looks = source.forward();
                if (looks != null) circle = circle.along(looks);
                further += circle.orbit().turn() * (source.livelier() - 1) * TICK;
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
            leave();
            return;
        }
        double slow = Math.exp(-emitter.drag() * TICK);
        xd *= slow;
        yd = yd * slow - emitter.gravity() * scale * TICK;
        zd *= slow;
        if (emitter.more().sway() != null) {               // pushed to and fro, so hard that it is that many blocks off in the middle
            float round = Mth.TWO_PI / emitter.more().sway()[1], push = emitter.more().sway()[0] * scale * round * round * TICK;
            xd += Mth.sin(round * seconds + swing) * push;
            zd += Mth.cos(round * 0.83f * seconds + swing) * push;
        }
        roll += turn * TICK;
        if (mark != null) mark.look(level, new Vec3(x, y, z), emitter.widest() * scale / 2, emitter.swims());
        Vec3 way = new Vec3(xd, yd, zd).scale(TICK);
        if (!emitter.collide() || way.lengthSqr() > 100) {
            setPos(x + way.x, y + way.y, z + way.z);
        } else {
            Vec3 went = Entity.collideBoundingBox((Entity) null, way, getBoundingBox(), level, List.of());
            setPos(x + went.x, y + went.y, z + went.z);
            if (went.distanceToSqr(way) > 1e-9 && !hit(way, went)) return;
        }
        leave();
    }

    /** It touches a block: jumps back, slides on, or is over. Returns whether it still lives. */
    private boolean hit(Vec3 way, Vec3 went) {
        if (emitter.more().gone()) {
            end();
            return false;
        }
        boolean floor = Math.abs(went.y - way.y) > 1e-5;
        xd = Math.abs(went.x - way.x) > 1e-5 ? back(xd) : floor ? xd * 0.7 : xd;
        zd = Math.abs(went.z - way.z) > 1e-5 ? back(zd) : floor ? zd * 0.7 : zd;
        if (floor) yd = back(yd);
        if (floor && yd == 0) roll = oRoll;
        return true;
    }

    /** What is left of a speed after a blow. Slow ones stay where they are, or they would tremble for ever. */
    private double back(double speed) {
        double left = -speed * emitter.more().bounce();
        return Math.abs(left) > 0.8 ? left : 0;
    }

    private void leave() {
        Emitter trail = emitter.more().trail();
        if (trail == null) return;
        owed += trail.rate() * TICK;
        int many = (int) owed;
        owed -= many;
        for (int i = 0; i < many; i++) {
            double part = (i + random.nextFloat()) / many;
            EffectPlayer.leave(level, effect, trail, new Vec3(Mth.lerp(part, xo, x), Mth.lerp(part, yo, y), Mth.lerp(part, zo, z)), new Vec3(xd, yd, zd), scale);
        }
    }

    /** The light where it is. A cloud whose middle is in the ground would be black, so it takes what is above that. */
    private int lit(float partialTick) {
        if (litWhen == seconds) return lit;            // it only moves once in a tick
        double was = y;
        for (int i = 0; i < 3; i++) {
            BlockPos at = BlockPos.containing(x, y, z);
            if (!level.getBlockState(at).isCollisionShapeFullBlock(level, at)) break;
            y++;
        }
        lit = getLightCoords(partialTick);
        y = was;
        litWhen = seconds;
        return lit;
    }

    private void end() {
        remove();
        if (emitter.more().end() != null) EffectPlayer.leave(level, effect, emitter.more().end(), new Vec3(x, y, z), new Vec3(xd, yd, zd), scale);
    }

    //? if >=1.21.9
    @Override
    protected Layer getLayer() {
        return ShaderPack.used() ? PLAIN.computeIfAbsent(effect.sheet(), EffectParticle::plain) : layer;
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
        boolean pack = ShaderPack.used();
        //? if >=1.21.9
        Layer layer = getLayer();
        //? else
        //~ RenderType layer = pack ? PLAIN.computeIfAbsent(effect.sheet(), SoftDepth::plain) : this.layer;
        //? end
        float u = Math.clamp((seconds + partialTick * TICK) / life, 0f, 1f);
        // The game draws only squares: one that is long and thin is a square whose picture takes a part of the width. The sheet is empty beside it
        float wide = Emitter.at(emitter.size(), 1, 0, u) * scale * large / 2;
        if (line > 0) wide = Math.clamp(wide, line / 2 / EffectDefinition.TALLEST, line / 2);        // a line only gets thinner
        float half = line > 0 ? line / 2 : wide * emitter.aspect(wide * 2, Math.sqrt(xd * xd + yd * yd + zd * zd)), aspect = wide > 0 ? half / wide : 1;
        float alpha = Emitter.at(emitter.color(), 4, 3, u);
        if (half <= 0 || alpha <= 0.004f) return;
        Vec3 eye = camera.position();
        float px = (float) (Mth.lerp(partialTick, xo, x) - eye.x), py = (float) (Mth.lerp(partialTick, yo, y) - eye.y),
                pz = (float) (Mth.lerp(partialTick, zo, z) - eye.z);
        Quaternionf q = switch (emitter.facing()) {
            case "level" -> new Quaternionf().rotationX(-Mth.HALF_PI).rotateZ(Mth.lerp(partialTick, oRoll, roll));
            case "forward" -> upright().rotateZ(Mth.lerp(partialTick, oRoll, roll));
            case "speed" -> along(px, py, pz);
            case "upright" -> new Quaternionf().rotationY((float) Math.atan2(-px, -pz));
            default -> new Quaternionf(camera.rotation()).rotateZ(Mth.lerp(partialTick, oRoll, roll));
        };
        int color = ARGB.colorFromFloat(alpha, Emitter.at(emitter.color(), 4, 0, u), Emitter.at(emitter.color(), 4, 1, u), Emitter.at(emitter.color(), 4, 2, u));
        int soft = pack ? 0 : Math.min(127, Math.round(emitter.soft() * wide * 2 * 16)) << 8; // unused bits of the light, see effect.vsh
        if (soft > 0) SoftDepth.want();
        int light = (emitter.light() ? LightCoordsUtil.FULL_BRIGHT : lit(partialTick)) | soft;
        int[] s = emitter.sprite();
        float film = emitter.more().film(), beside = s[2] * (aspect - 1) / 2;
        int picture = film == 0 ? first : film < 0 ? Math.min(s[4] - 1, (int) (u * s[4])) : (first + (int) ((seconds + partialTick * TICK) * film)) % s[4];
        float left = s[0] + picture * s[3], u0 = (left - beside) / effect.sheetWidth(), u1 = (left + s[2] + beside) / effect.sheetWidth();
        if (mark != null) {
            mark.draw(eye, new Vec3(px + eye.x, py + eye.y, pz + eye.z), wide, Mth.lerp(partialTick, oRoll, roll), corners -> {
                int[] colors = new int[4];
                float[] places = new float[20];
                for (int i = 0; i < 4; i++) {
                    System.arraycopy(corners, i * 6, places, i * 5, 3);
                    places[i * 5 + 3] = Mth.lerp(corners[i * 6 + 3], u0, u1);
                    places[i * 5 + 4] = Mth.lerp(corners[i * 6 + 4], v0, v1);
                    colors[i] = color & 0xffffff | Math.round((color >>> 24) * corners[i * 6 + 5]) << 24;
                }
                //? if >=1.21.9
                ((FreeQuads) state).mcforall$quad(layer, places, colors, light);
                if (pack) ((FreeQuads) state).mcforall$quad(layer, turned(places), new int[]{colors[3], colors[2], colors[1], colors[0]}, light);
                //? else
                //~ VertexConsumer to = buffers.getBuffer(layer);
                //~ for (int i = 0; i < 4; i++) {
                    //~ to.addVertex(places[5 * i], places[5 * i + 1], places[5 * i + 2]).setUv(places[5 * i + 3], places[5 * i + 4]).setColor(colors[i]).setLight(light);
                //~ }
                //~ float[] back = turned(places);
                //~ for (int i = 0; pack && i < 4; i++) {
                    //~ to.addVertex(back[5 * i], back[5 * i + 1], back[5 * i + 2]).setUv(back[5 * i + 3], back[5 * i + 4]).setColor(colors[3 - i]).setLight(light);
                //~ }
                //? end
            });
            return;
        }
        //? if >=1.21.9
        state.add(layer, px, py, pz, q.x, q.y, q.z, q.w, half, u0, u1, v0, v1, color, light);
        if (pack) {                                      // the game leaves out what is seen from behind
            q.rotateY(Mth.PI);
            state.add(layer, px, py, pz, q.x, q.y, q.z, q.w, half, u1, u0, v0, v1, color, light);
        }
        //? else
        //~ VertexConsumer out = buffers.getBuffer(layer);
        //~ for (int n = 0; n < (pack ? 8 : 4); n++) {
            //~ int i = n < 4 ? n : 7 - n;                   // then its back
            //~ boolean right = i < 2, top = i == 1 || i == 2;
            //~ Vector3f at = new Vector3f(right ? half : -half, top ? half : -half, 0).rotate(q).add(px, py, pz);
            //~ out.addVertex(at.x, at.y, at.z).setUv(right ? u1 : u0, top ? v0 : v1).setColor(color).setLight(light);
        //~ }
        //? end
    }

    /** The same four corners the other way round: its back. */
    private static float[] turned(float[] corners) {
        float[] out = new float[20];
        for (int i = 0; i < 4; i++) System.arraycopy(corners, i * 5, out, (3 - i) * 5, 5);
        return out;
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
