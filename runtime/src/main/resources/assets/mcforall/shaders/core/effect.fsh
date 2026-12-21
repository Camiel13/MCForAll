#version 330

// Particles of effects. The texture is already multiplied by its opacity, so light (opacity 0) is added to what is behind
// it and smoke covers it, in one pass. Fog works on both: light fades to nothing and smoke to the color of the fog.
// A soft particle also fades where something is close behind it, and close to the eye, so that it never shows an edge.

#moj_import <minecraft:fog.glsl>
#moj_import <minecraft:dynamictransforms.glsl>
#moj_import <minecraft:projection.glsl>

uniform sampler2D Sampler0;
uniform sampler2D McfaDepth;

in float sphericalVertexDistance;
in float cylindricalVertexDistance;
in vec2 texCoord0;
in vec4 vertexColor;
flat in float softness;

out vec4 fragColor;

// One over the distance is a straight line in depth, so what is behind follows from this particle and the difference
float softly() {
    float here = 1.0 / gl_FragCoord.w;
    float behind = gl_FragCoord.w + (texelFetch(McfaDepth, ivec2(gl_FragCoord.xy), 0).r - gl_FragCoord.z) / ProjMat[3][2];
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
    fragColor = vec4(mix(result.rgb, FogColor.rgb * result.a, fog), result.a);
}
