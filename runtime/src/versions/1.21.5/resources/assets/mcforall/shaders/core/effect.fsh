#version 150

// See the newest version of this file

uniform sampler2D Sampler0;
uniform sampler2D Sampler3;
uniform mat4 ProjMat;
uniform vec4 ColorModulator;
uniform float FogStart;
uniform float FogEnd;
uniform vec4 FogColor;

in float vertexDistance;
in vec2 texCoord0;
in vec4 vertexColor;
flat in float softness;

out vec4 fragColor;

float softly() {
    float here = 1.0 / gl_FragCoord.w;
    float behind = gl_FragCoord.w + (texelFetch(Sampler3, ivec2(gl_FragCoord.xy), 0).r - gl_FragCoord.z) * 2.0 / ProjMat[3][2];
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
    float fog = vertexDistance <= FogStart ? 0.0 : smoothstep(FogStart, max(FogEnd, FogStart + 0.01), vertexDistance) * FogColor.a;     // without fog the game lets it begin after its end
    fragColor = vec4(mix(result.rgb, FogColor.rgb * result.a, fog), result.a);
}
