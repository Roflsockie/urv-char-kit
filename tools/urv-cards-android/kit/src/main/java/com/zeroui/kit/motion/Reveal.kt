package com.zeroui.kit.motion

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.EnterTransition
import androidx.compose.animation.ExitTransition
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.LinearOutSlowInEasing
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.composed
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.unit.IntSize
import kotlinx.coroutines.delay

private val RevealSize = spring(
    dampingRatio = Spring.DampingRatioNoBouncy,
    stiffness = Spring.StiffnessMediumLow,
    visibilityThreshold = IntSize(1, 1),
)

/**
 * Shows [content] while [visible]: it expands and fades in, then fades out and collapses.
 * Reduced motion switches it without animation.
 */
@Composable
fun Reveal(
    visible: Boolean,
    modifier: Modifier = Modifier,
    content: @Composable ColumnScope.() -> Unit,
) {
    val reduced = LocalReducedMotion.current
    AnimatedVisibility(
        visible = visible,
        modifier = modifier,
        enter = if (reduced) {
            EnterTransition.None
        } else {
            expandVertically(RevealSize, expandFrom = Alignment.Top) +
                fadeIn(tween(220, delayMillis = 60, easing = LinearOutSlowInEasing))
        },
        exit = if (reduced) {
            ExitTransition.None
        } else {
            fadeOut(tween(120)) + shrinkVertically(RevealSize, shrinkTowards = Alignment.Top)
        },
        label = "reveal",
    ) {
        Column(content = content)
    }
}

/**
 * Keeps the last non-null [value] so a [Reveal] can still draw it while it collapses
 * after the source was cleared.
 */
@Composable
fun <T : Any> rememberLastNonNull(value: T?): T? {
    var last by remember { mutableStateOf(value) }
    if (value != null && value != last) last = value
    return value ?: last
}

/**
 * Fades the element in after [delayMillis]; work that finishes sooner never shows it.
 * Meant for progress indicators.
 */
fun Modifier.delayedFadeIn(delayMillis: Long = 150): Modifier = composed {
    val reduced = LocalReducedMotion.current
    val alpha = remember { Animatable(0f) }
    LaunchedEffect(Unit) {
        delay(delayMillis)
        if (reduced) alpha.snapTo(1f) else alpha.animateTo(1f, tween(220))
    }
    graphicsLayer { this.alpha = alpha.value }
}
