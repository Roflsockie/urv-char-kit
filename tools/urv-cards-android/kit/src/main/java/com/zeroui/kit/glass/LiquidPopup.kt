package com.zeroui.kit.glass

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.wrapContentSize
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.graphics.BlurEffect
import androidx.compose.ui.graphics.TileMode
import androidx.compose.ui.graphics.TransformOrigin
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.layout
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.layout.positionInWindow
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import androidx.compose.ui.util.lerp
import androidx.navigationevent.NavigationEventInfo
import androidx.navigationevent.NavigationEventTransitionState
import androidx.navigationevent.compose.NavigationBackHandler
import androidx.navigationevent.compose.rememberNavigationEventState
import com.kyant.backdrop.Backdrop
import com.zeroui.kit.theme.ZeroTheme
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.joinAll
import kotlinx.coroutines.launch
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

private val PanelCorner = 26.dp
private val PanelEdge = 12.dp
private val PanelOverlap = 8.dp
private val PanelBlur = 20.dp
private val ContentBlur = 10.dp

private fun travelSpring(open: Boolean) =
    spring(dampingRatio = 0.82f, stiffness = if (open) 380f else 520f, visibilityThreshold = 0.001f)

private fun growthSpring(open: Boolean) =
    spring(dampingRatio = if (open) 0.66f else 0.9f, stiffness = if (open) 260f else 460f, visibilityThreshold = 0.001f)

/** Popups drawn above every page, dialog and sheet. */
internal class LiquidPopups {
    val entries = mutableStateListOf<LiquidPopupState>()
}

internal val LocalLiquidPopups = staticCompositionLocalOf<LiquidPopups?> { null }

/** Draws the open popups of [popups]. */
@Composable
internal fun LiquidPopupLayer(popups: LiquidPopups) {
    popups.entries.forEach { state ->
        key(state) { LiquidPopup(state) }
    }
}

/**
 * State of one popup that grows out of its control. Opening and closing can be reversed at any
 * point of the motion.
 */
internal class LiquidPopupState {
    /** Target state; false starts the collapse. */
    var open by mutableStateOf(false)

    /** Bounds of the control in window coordinates. */
    var anchor by mutableStateOf(Rect.Zero)

    var backdrop by mutableStateOf<Backdrop?>(null)
    var content by mutableStateOf<@Composable ColumnScope.() -> Unit>({})
    var onClosed: () -> Unit = {}

    /** Travel of the panel's center. */
    val travel = Animatable(0f)

    /** Growth of the panel's size. */
    val growth = Animatable(0f)

    /** Sharpness and opacity of the panel's content. */
    val reveal = Animatable(0f)
}

@Composable
private fun LiquidPopup(state: LiquidPopupState) {
    val density = LocalDensity.current
    val colors = ZeroTheme.colors
    val intensity = LocalLiquidIntensity.current
    val safe = WindowInsets.safeDrawing
    val direction = LocalLayoutDirection.current
    var origin by remember { mutableStateOf(Offset.Zero) }
    var host by remember { mutableStateOf(IntSize.Zero) }
    var panel by remember { mutableStateOf(IntSize.Zero) }

    // Runs for the popup's lifetime; a reversed motion keeps its velocity.
    LaunchedEffect(state) {
        snapshotFlow { panel }.first { it != IntSize.Zero }
        snapshotFlow { state.open }.collect { open ->
            val target = if (open) 1f else 0f
            val motions = listOf(
                launch { state.travel.animateTo(target, travelSpring(open)) },
                launch { state.growth.animateTo(target, growthSpring(open)) },
                launch { state.reveal.animateTo(target, tween(if (open) 240 else 130, easing = LinearEasing)) },
            )
            if (!open) {
                launch {
                    motions.joinAll()
                    if (!state.open && motions.none { it.isCancelled }) state.onClosed()
                }
            }
        }
    }

    val back = rememberNavigationEventState(NavigationEventInfo.None)
    NavigationBackHandler(
        state = back,
        isBackEnabled = state.open,
        onBackCancelled = {},
        onBackCompleted = { state.open = false },
    )
    LaunchedEffect(back) {
        var dragging = false
        snapshotFlow { back.transitionState }.collect { transition ->
            if (transition is NavigationEventTransitionState.InProgress) {
                dragging = true
                val left = 1f - transition.latestEvent.progress * 0.35f
                state.growth.snapTo(left)
                state.travel.snapTo(left)
            } else if (dragging) {
                dragging = false
                if (state.open) {
                    launch { state.travel.animateTo(1f, travelSpring(true)) }
                    launch { state.growth.animateTo(1f, growthSpring(true)) }
                }
            }
        }
    }

    /** Resting bounds of the panel inside the layer. */
    fun resting(anchor: Rect): Rect = with(density) {
        val edge = PanelEdge.toPx()
        val overlap = PanelOverlap.toPx()
        val minLeft = safe.getLeft(this, direction) + edge
        val maxRight = host.width - safe.getRight(this, direction) - edge
        val minTop = safe.getTop(this) + edge
        val maxBottom = host.height - safe.getBottom(this) - edge
        val width = panel.width.toFloat()
        val height = panel.height.toFloat()
        val left = (anchor.right + overlap - width).coerceIn(minLeft, max(minLeft, maxRight - width))
        val below = anchor.top - overlap
        val top = if (below + height <= maxBottom) below else anchor.bottom + overlap - height
        val clamped = top.coerceIn(minTop, max(minTop, maxBottom - height))
        Rect(left, clamped, left + width, clamped + height)
    }

    /** Bounds of the panel at the current point of the motion. */
    fun frame(): Rect {
        val anchor = state.anchor.translate(-origin)
        if (panel == IntSize.Zero) return anchor
        val end = resting(anchor)
        val travel = state.travel.value
        val growth = state.growth.value
        val x = lerp(anchor.center.x, end.center.x, travel)
        val y = lerp(anchor.center.y, end.center.y, travel)
        val width = lerp(anchor.width, end.width, growth).coerceAtLeast(1f)
        // Height trails the width on the way out of the control.
        val tall = if (growth < 1f) growth.coerceAtLeast(0f) * (0.4f + 0.6f * growth.coerceAtLeast(0f)) else growth
        val height = lerp(anchor.height, end.height, tall).coerceAtLeast(1f)
        return Rect(x - width / 2f, y - height / 2f, x + width / 2f, y + height / 2f)
    }

    fun corner(frame: Rect): Float = with(density) {
        val pill = min(frame.width, frame.height) / 2f
        min(pill, lerp(pill, PanelCorner.toPx(), state.growth.value.coerceIn(0f, 1f)))
    }

    val shape = remember {
        {
            RoundedCornerShape(corner(frame()))
        }
    }

    Box(
        Modifier
            .fillMaxSize()
            .onGloballyPositioned {
                origin = it.positionInWindow()
                host = it.size
            }
            .then(
                if (state.open) {
                    Modifier.pointerInput(state) {
                        awaitEachGesture {
                            awaitFirstDown().consume()
                            state.open = false
                        }
                    }
                } else {
                    Modifier
                },
            ),
    ) {
        Box(
            Modifier
                .offset {
                    val frame = frame()
                    IntOffset(frame.left.roundToInt(), frame.top.roundToInt())
                }
                .layout { measurable, _ ->
                    val frame = frame()
                    val width = frame.width.roundToInt().coerceAtLeast(1)
                    val height = frame.height.roundToInt().coerceAtLeast(1)
                    val placeable = measurable.measure(Constraints.fixed(width, height))
                    layout(width, height) { placeable.place(0, 0) }
                }
                .graphicsLayer { alpha = if (panel == IntSize.Zero) 0f else (state.travel.value * 6f).coerceIn(0f, 1f) }
                .liquidGlassOver(
                    backdrop = state.backdrop,
                    shape = shape,
                    tint = colors.card.copy(alpha = 0.7f),
                    blurRadius = PanelBlur,
                    intensity = intensity,
                )
                .graphicsLayer {
                    this.shape = RoundedCornerShape(corner(frame()))
                    clip = true
                }
                .then(if (state.open) Modifier.pointerInput(Unit) { detectTapGestures {} } else Modifier),
        ) {
            val limit = with(density) { (if (host.height == 0) 400.dp.toPx() else host.height * 0.6f).toDp() }
            Column(
                modifier = Modifier
                    .wrapContentSize(align = Alignment.TopEnd, unbounded = true)
                    .graphicsLayer {
                        transformOrigin = TransformOrigin(1f, 0f)
                        val scale = if (panel.width > 0) (frame().width / panel.width).coerceIn(0.5f, 1.1f) else 1f
                        scaleX = scale
                        scaleY = scale
                        val shown = state.reveal.value.coerceIn(0f, 1f)
                        alpha = shown
                        val blur = (1f - shown) * ContentBlur.toPx()
                        renderEffect = if (blur > 0.5f) BlurEffect(blur, blur, TileMode.Decal) else null
                    }
                    .onSizeChanged { panel = it }
                    .heightIn(max = limit)
                    .widthIn(min = 180.dp, max = 280.dp)
                    .width(IntrinsicSize.Max)
                    .verticalScroll(rememberScrollState()),
                content = state.content,
            )
        }
    }
}
