package com.zeroui.kit.glass

import android.graphics.RenderEffect
import android.graphics.RuntimeShader
import android.os.Build
import androidx.annotation.RequiresApi
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.asComposeRenderEffect
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.nestedscroll.NestedScrollConnection
import androidx.compose.ui.input.nestedscroll.NestedScrollSource
import androidx.compose.ui.input.nestedscroll.nestedScroll
import androidx.compose.ui.unit.dp
import kotlin.math.min

private val Band = 36.dp
private val Radius = 14.dp

private const val ProgressiveShader = """
uniform shader content;
uniform float band;
uniform float radius;

half4 main(float2 p) {
    if (p.y >= band) return content.eval(p);
    float r = radius * (1.0 - max(p.y, 0.0) / band);
    half4 sum = content.eval(p);
    for (int i = 1; i <= 16; i++) {
        float a = float(i) * 2.39996;
        float d = r * sqrt(float(i) / 16.0);
        sum += content.eval(p + float2(cos(a), sin(a)) * d);
    }
    return sum / 17.0 * smoothstep(0.0, band, p.y);
}
"""

/** Progressively blurs and fades the top edge while the scrollable content inside is scrolled down. */
@Composable
internal fun Modifier.progressiveTop(): Modifier =
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) progressiveTopEffect() else this

@RequiresApi(Build.VERSION_CODES.TIRAMISU)
@Composable
private fun Modifier.progressiveTopEffect(): Modifier {
    var scrolled by remember { mutableFloatStateOf(0f) }
    val shader = remember { RuntimeShader(ProgressiveShader) }
    val connection = remember {
        object : NestedScrollConnection {
            override fun onPostScroll(consumed: Offset, available: Offset, source: NestedScrollSource): Offset {
                scrolled = if (available.y > 0.5f) 0f else (scrolled - consumed.y).coerceAtLeast(0f)
                return Offset.Zero
            }
        }
    }
    return nestedScroll(connection).graphicsLayer {
        val band = min(scrolled, Band.toPx())
        renderEffect = if (band < 1f) {
            null
        } else {
            shader.setFloatUniform("band", band)
            shader.setFloatUniform("radius", Radius.toPx() * band / Band.toPx())
            RenderEffect.createRuntimeShaderEffect(shader, "content").asComposeRenderEffect()
        }
    }
}
