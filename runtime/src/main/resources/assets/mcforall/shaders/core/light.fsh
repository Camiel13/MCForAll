#version 330

// Light that is added to what is behind it. Like core/entity without lighting, but fog fades it to black: mixing with
// the fog color, as ordinary fog does, would make every black part of the texture visible from a distance.
// The vertex color is half the strength, so that a light can be up to twice as bright as painted.

#moj_import <minecraft:fog.glsl>
#moj_import <minecraft:dynamictransforms.glsl>

uniform sampler2D Sampler0;

in float sphericalVertexDistance;
in float cylindricalVertexDistance;
in vec4 vertexColor;
in vec2 texCoord0;

out vec4 fragColor;

void main() {
    vec4 color = texture(Sampler0, texCoord0) * vertexColor * ColorModulator;
    float fog = total_fog_value(sphericalVertexDistance, cylindricalVertexDistance, FogEnvironmentalStart,
            FogEnvironmentalEnd, FogRenderDistanceStart, FogRenderDistanceEnd) * FogColor.a;
    fragColor = vec4(color.rgb * 2.0 * (1.0 - fog), color.a);
}
