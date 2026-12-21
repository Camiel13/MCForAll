#version 330
//? if >=26.3
//~ #extension GL_ARB_separate_shader_objects : require
//? end

// Particles of effects. The texture is already multiplied by its opacity, so light (opacity 0) is added to what is behind
// it and smoke covers it, in one pass. Fog works on both: light fades to nothing and smoke to the color of the fog.
// A soft particle also fades where something is close behind it, and close to the eye, so that it never shows an edge.

#moj_import <minecraft:fog.glsl>
#moj_import <minecraft:dynamictransforms.glsl>
#moj_import <minecraft:projection.glsl>
//? if >=26.3
//~ #include <minecraft:oit.glsl>
//? end

uniform sampler2D Sampler0;
uniform sampler2D Sampler3;

//? if >=26.3
//~ layout(location = 0) in float sphericalVertexDistance;
//~ layout(location = 1) in float cylindricalVertexDistance;
//~ layout(location = 2) in vec2 texCoord0;
//~ layout(location = 3) in vec4 vertexColor;
//~ layout(location = 4) flat in float softness;

//~ #ifndef OIT_ALPHA_ONLY
//~ layout(location = 0) out vec4 fragColor;
//~ #endif
//? else
in float sphericalVertexDistance;
in float cylindricalVertexDistance;
in vec2 texCoord0;
in vec4 vertexColor;
flat in float softness;

out vec4 fragColor;
//? end

// What the depths 0 to 1 stand for in the projection: 0 to 1, or -1 to 1
//? if >=26.3
//~ #ifdef RENDERPEARL_DEPTH_IS_ZERO_TO_ONE
//~ const float DEPTH_RANGE = 1.0;
//~ #else
//~ const float DEPTH_RANGE = 2.0;
//~ #endif
//? else if >=26.2
const float DEPTH_RANGE = 1.0;
//? else
//~ const float DEPTH_RANGE = 2.0;
//? end

// One over the distance is a straight line in depth, so what is behind follows from this particle and the difference
float softly() {
    float here = 1.0 / gl_FragCoord.w;
    float behind = gl_FragCoord.w + (texelFetch(Sampler3, ivec2(gl_FragCoord.xy), 0).r - gl_FragCoord.z) * DEPTH_RANGE / ProjMat[3][2];
    float room = behind <= 1e-6 ? softness : 1.0 / behind - here;
    return smoothstep(0.0, softness, room) * smoothstep(0.1, 0.1 + softness * 0.5, here);
}

void main() {
    vec4 texel = texture(Sampler0, texCoord0);
    vec4 color = vertexColor * ColorModulator;
    vec4 result = vec4(texel.rgb * color.rgb, texel.a) * color.a;
    if (softness > 0.0) {
        result *= softly();
    }
    if (max(result.a, max(result.r, max(result.g, result.b))) < 0.004) {
        discard;
    }
    float fog = total_fog_value(sphericalVertexDistance, cylindricalVertexDistance, FogEnvironmentalStart,
            FogEnvironmentalEnd, FogRenderDistanceStart, FogRenderDistanceEnd) * FogColor.a;
    result.rgb = mix(result.rgb, FogColor.rgb * result.a, fog);
//? if >=26.3
//~ #ifdef OIT_ALPHA_ONLY
    //~ executeAlphaOnlyPhase(gl_FragCoord.z, result.a);
//~ #else
//~ #ifdef OIT_ACCUMULATE
    //~ result *= sampleTransmittance(ivec2(gl_FragCoord.xy), normalizeDepth(gl_FragCoord.z), 1.0 - result.a);
//~ #endif
    //~ fragColor = result;
//~ #endif
//? else
    fragColor = result;
//? end
}
