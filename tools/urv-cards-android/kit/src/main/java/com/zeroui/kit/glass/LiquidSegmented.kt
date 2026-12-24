package com.zeroui.kit.glass

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import androidx.compose.ui.util.lerp
import com.kyant.backdrop.backdrops.layerBackdrop
import com.kyant.backdrop.backdrops.rememberLayerBackdrop
import com.kyant.backdrop.drawBackdrop
import com.kyant.backdrop.effects.lens
import com.kyant.backdrop.highlight.Highlight
import com.kyant.backdrop.shadow.InnerShadow
import com.kyant.backdrop.shadow.Shadow
import com.kyant.shapes.Capsule
import com.zeroui.kit.components.Text
import com.zeroui.kit.theme.ZeroTheme
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.drop
import kotlin.math.roundToInt

private val TrackHeight = 40.dp
private val TrackInset = 3.dp

/** Segmented control whose thumb turns into a magnifying lens while it is held or dragged. */
@Composable
internal fun LiquidSegmentedRow(
    tabs: List<String>,
    selectedIndex: Int,
    onSelect: (Int) -> Unit,
    modifier: Modifier = Modifier,
) {
    val colors = ZeroTheme.colors
    val count = tabs.size.coerceAtLeast(1)
    val intensity = LocalLiquidIntensity.current
    val labels = rememberLayerBackdrop()
    val rtl = LocalLayoutDirection.current == LayoutDirection.Rtl
    BoxWithConstraints(modifier.fillMaxWidth().height(TrackHeight)) {
        val inset = with(LocalDensity.current) { TrackInset.toPx() }
        val slot = (constraints.maxWidth - inset * 2) / count
        val scope = rememberCoroutineScope()
        val select by rememberUpdatedState(onSelect)
        var current by remember { mutableIntStateOf(selectedIndex) }
        val drag = remember(scope, count, slot) {
            DampedDragAnimation(
                animationScope = scope,
                initialValue = current.toFloat(),
                valueRange = 0f..(count - 1).toFloat(),
                visibilityThreshold = 0.001f,
                initialScale = 1f,
                pressedScale = 1.18f,
                onDragStarted = {},
                onDragStopped = {
                    val target = targetValue.roundToInt().coerceIn(0, count - 1)
                    current = target
                    animateToValue(target.toFloat())
                },
                onDrag = { _, amount ->
                    updateValue((targetValue + amount.x / slot * if (rtl) -1f else 1f).coerceIn(0f, (count - 1).toFloat()))
                },
            )
        }
        LaunchedEffect(selectedIndex) { current = selectedIndex }
        LaunchedEffect(drag) {
            snapshotFlow { current }.drop(1).collectLatest { index ->
                drag.animateToValue(index.toFloat())
                select(index)
            }
        }

        Box(Modifier.fillMaxSize().clip(Capsule()).background(colors.content.copy(alpha = 0.07f)))
        Row(Modifier.fillMaxSize().padding(TrackInset)) {
            tabs.forEachIndexed { index, label ->
                Box(
                    modifier = Modifier
                        .weight(1f)
                        .fillMaxHeight()
                        .clip(Capsule())
                        .clickable(interactionSource = null, indication = null, role = Role.Tab) { current = index },
                    contentAlignment = Alignment.Center,
                ) {
                    Text(
                        text = label,
                        style = ZeroTheme.typography.label,
                        color = colors.content.copy(alpha = 0.75f),
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.padding(horizontal = 8.dp),
                    )
                }
            }
        }
        // Invisible copy that the thumb samples: the thumb fill plus the selected-style labels.
        Row(
            Modifier
                .clearAndSetSemantics {}
                .alpha(0f)
                .layerBackdrop(labels)
                .fillMaxSize()
                .drawBehind { drawRect(colors.card.copy(alpha = lerp(1f, 0.25f, drag.pressProgress))) }
                .padding(TrackInset),
        ) {
            tabs.forEach { label ->
                Box(Modifier.weight(1f).fillMaxHeight(), contentAlignment = Alignment.Center) {
                    Text(
                        text = label,
                        style = ZeroTheme.typography.label,
                        fontWeight = FontWeight.SemiBold,
                        color = colors.content,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.padding(horizontal = 8.dp),
                    )
                }
            }
        }
        Box(
            Modifier
                .padding(TrackInset)
                .graphicsLayer {
                    translationX = if (rtl) -drag.value * slot else drag.value * slot
                }
                .then(drag.modifier)
                .drawBackdrop(
                    backdrop = labels,
                    shape = { Capsule() },
                    effects = {
                        val progress = drag.pressProgress
                        lens(10.dp.toPx() * progress * intensity, 14.dp.toPx() * progress * intensity, chromaticAberration = true)
                    },
                    highlight = { Highlight.Default.copy(alpha = drag.pressProgress) },
                    shadow = { Shadow(radius = 8.dp, alpha = lerp(0.35f, 1f, drag.pressProgress)) },
                    innerShadow = {
                        val progress = drag.pressProgress
                        InnerShadow(radius = 8.dp * progress, alpha = progress)
                    },
                    layerBlock = {
                        val squash = (drag.velocity / 10f)
                        scaleX = drag.scaleX / (1f - (squash * 0.75f).coerceIn(-0.2f, 0.2f))
                        scaleY = drag.scaleY * (1f - (squash * 0.25f).coerceIn(-0.2f, 0.2f))
                    },
                )
                .fillMaxHeight()
                .width(with(LocalDensity.current) { slot.toDp() }),
        )
    }
}
