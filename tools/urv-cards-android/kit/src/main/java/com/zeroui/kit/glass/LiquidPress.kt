package com.zeroui.kit.glass

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.takeOrElse
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.util.lerp
import com.kyant.backdrop.backdrops.LayerBackdrop
import com.kyant.backdrop.shadow.Shadow
import com.kyant.shapes.Capsule
import androidx.compose.foundation.layout.Arrangement
import com.zeroui.kit.theme.ProvideContentColor
import com.zeroui.kit.theme.ZeroTheme
import kotlin.math.abs
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.sin
import kotlin.math.tanh

/** Press glow that follows the finger, shared by Liquid Glass controls. */
@Composable
internal fun rememberLiquidPress(): InteractiveHighlight {
    val scope = rememberCoroutineScope()
    return remember(scope) { InteractiveHighlight(scope) }
}

/** Grows by [grow] while pressed and leans toward the finger. */
internal fun Modifier.liquidStretch(press: InteractiveHighlight, grow: Dp = 4.dp): Modifier = graphicsLayer {
    val width = size.width
    val height = size.height
    if (width <= 0f || height <= 0f) return@graphicsLayer
    val scale = lerp(1f, 1f + grow.toPx() / height, press.pressProgress)
    val reach = size.minDimension
    val offset = press.offset
    translationX = reach * tanh(0.05f * offset.x / reach)
    translationY = reach * tanh(0.05f * offset.y / reach)
    val stretch = grow.toPx() / height
    val angle = atan2(offset.y, offset.x)
    scaleX = scale + stretch * abs(cos(angle) * offset.x / size.maxDimension) * (width / height).coerceAtMost(1f)
    scaleY = scale + stretch * abs(sin(angle) * offset.y / size.maxDimension) * (height / width).coerceAtMost(1f)
}

/** Elastic press with a glow, clipped to [shape]. */
internal fun Modifier.liquidPressable(
    press: InteractiveHighlight,
    shape: androidx.compose.ui.graphics.Shape,
    grow: Dp = 4.dp,
): Modifier = liquidStretch(press, grow).clip(shape).then(press.modifier).then(press.gestureModifier)

/** Capsule button with elastic press feedback. */
@Composable
internal fun LiquidCapsuleButton(
    onClick: () -> Unit,
    modifier: Modifier,
    enabled: Boolean,
    primary: Boolean,
    containerColor: Color,
    contentColor: Color,
    minWidth: Dp,
    minHeight: Dp,
    insideMargin: PaddingValues,
    content: @Composable RowScope.() -> Unit,
) {
    val colors = ZeroTheme.colors
    val press = rememberLiquidPress()
    val fill = containerColor.takeOrElse { if (primary) colors.accent else colors.content.copy(alpha = 0.08f) }
    val ink = contentColor.takeOrElse { if (primary) colors.onAccent else colors.content }
    Row(
        modifier = modifier
            .alpha(if (enabled) 1f else 0.4f)
            .liquidPressable(press, Capsule())
            .background(fill)
            .clickable(enabled = enabled, interactionSource = null, indication = null, role = Role.Button, onClick = onClick)
            .defaultMinSize(minWidth = minWidth, minHeight = minHeight)
            .padding(insideMargin),
        horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.CenterHorizontally),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        ProvideContentColor(ink) { content() }
    }
}

/** Glass capsule that groups the buttons of a top bar; collapses to nothing when [content] is empty. */
@Composable
internal fun LiquidHeaderGroup(backdrop: LayerBackdrop, content: @Composable RowScope.() -> Unit) {
    val intensity = LocalLiquidIntensity.current
    val tint = ZeroTheme.colors.card.copy(alpha = 0.5f)
    Row(
        modifier = Modifier
            .padding(horizontal = 4.dp)
            .liquidGlassOver(
                backdrop = backdrop,
                shape = { Capsule() },
                tint = tint,
                blurRadius = 4.dp,
                refractionHeight = 12.dp,
                refractionAmount = 20.dp,
                intensity = intensity,
                shadow = Shadow(radius = 16.dp, alpha = 0.6f),
            ),
        verticalAlignment = Alignment.CenterVertically,
        content = content,
    )
}

/** Icon slot inside a [LiquidHeaderGroup]. */
@Composable
internal fun LiquidHeaderIcon(onClick: () -> Unit, modifier: Modifier, content: @Composable () -> Unit) {
    val press = rememberLiquidPress()
    Box(
        modifier = modifier
            .size(LiquidHeaderSize)
            .liquidPressable(press, CircleShape, grow = 6.dp)
            .clickable(interactionSource = null, indication = null, role = Role.Button, onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        content()
    }
}

/** Round tinted slot for the title-bar buttons of a Liquid Glass window. */
@Composable
internal fun LiquidWindowAction(content: @Composable () -> Unit) {
    CompositionLocalProvider(LocalLiquidHeader provides true) {
        Box(Modifier.clip(CircleShape).background(ZeroTheme.colors.content.copy(alpha = 0.07f))) { content() }
    }
}

private val LiquidHeaderSize = 44.dp
