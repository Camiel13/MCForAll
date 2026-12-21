#version 330
//? if >=26.3
//~ #extension GL_ARB_separate_shader_objects : require
//? end

// Light that is added to what is behind it. Like core/entity without lighting, but fog fades it to black: mixing with
// the fog color, as ordinary fog does, would make every black part of the texture visible from a distance.
// The vertex color is half the strength, so that a light can be up to twice as bright as painted.

#moj_import <minecraft:fog.glsl>
#moj_import <minecraft:dynamictransforms.glsl>
//? if >=26.3
//~ #include <minecraft:oit.glsl>
//? end

uniform sampler2D Sampler0;

//? if >=26.3
//~ layout(location = 0) in float sphericalVertexDistance;
//~ layout(location = 1) in float cylindricalVertexDistance;
//~ layout(location = 2) in vec4 vertexColor;
//~ layout(location = 6) in vec2 texCoord0;

//~ #ifndef OIT_ALPHA_ONLY
//~ layout(location = 0) out vec4 fragColor;
//~ #endif
//? else
in float sphericalVertexDistance;
in float cylindricalVertexDistance;
in vec4 vertexColor;
in vec2 texCoord0;

out vec4 fragColor;
//? end

void main() {
    vec4 color = texture(Sampler0, texCoord0) * vertexColor * ColorModulator;
    float fog = total_fog_value(sphericalVertexDistance, cylindricalVertexDistance, FogEnvironmentalStart,
            FogEnvironmentalEnd, FogRenderDistanceStart, FogRenderDistanceEnd) * FogColor.a;
    color.rgb *= 2.0 * (1.0 - fog);
//? if >=26.3
//~ #ifdef OIT_ALPHA_ONLY
    //~ executeAlphaOnlyPhase(gl_FragCoord.z, color.a);
//~ #else
//~ #ifdef OIT_ACCUMULATE
    //~ color = vec4(color.rgb * sampleTransmittance(ivec2(gl_FragCoord.xy), normalizeDepth(gl_FragCoord.z), 1.0), 0.0);
//~ #endif
    //~ fragColor = color;
//~ #endif
//? else
    fragColor = color;
//? end
}
