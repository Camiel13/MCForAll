#version 330
//? if >=26.3
//~ #extension GL_ARB_separate_shader_objects : require
//? end

// Like core/particle, but the light coordinates also carry how softly the particle ends: the bits above the light hold a
// distance in sixteenths of a block.

#moj_import <minecraft:fog.glsl>
#moj_import <minecraft:dynamictransforms.glsl>
#moj_import <minecraft:projection.glsl>
#moj_import <minecraft:sample_lightmap.glsl>

//? if >=26.3
//~ layout(location = 0) in vec3 Position;
//~ layout(location = 1) in vec2 UV0;
//~ layout(location = 2) in vec4 Color;
//~ layout(location = 3) in ivec2 UV2;
//? else
in vec3 Position;
in vec2 UV0;
in vec4 Color;
in ivec2 UV2;
//? end

uniform sampler2D Sampler2;

//? if >=26.3
//~ layout(location = 0) out float sphericalVertexDistance;
//~ layout(location = 1) out float cylindricalVertexDistance;
//~ layout(location = 2) out vec2 texCoord0;
//~ layout(location = 3) out vec4 vertexColor;
//~ layout(location = 4) flat out float softness;
//? else
out float sphericalVertexDistance;
out float cylindricalVertexDistance;
out vec2 texCoord0;
out vec4 vertexColor;
flat out float softness;
//? end

void main() {
    gl_Position = ProjMat * ModelViewMat * vec4(Position, 1.0);

    sphericalVertexDistance = fog_spherical_distance(Position);
    cylindricalVertexDistance = fog_cylindrical_distance(Position);
    texCoord0 = UV0;
    softness = float((UV2.x >> 8) & 127) / 16.0;
    vertexColor = Color * sample_lightmap(Sampler2, UV2 & 255);
}
