package com.zeroui.kit.glass

import com.kyant.backdrop.Backdrop
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.ReadOnlyComposable
import androidx.compose.runtime.remember
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.Dp
import com.zeroui.kit.components.NavBarItem
import com.zeroui.kit.theme.GlassMode
import com.zeroui.kit.theme.LocalGlassMode
import com.zeroui.kit.theme.ZeroTheme
import com.zeroui.kit.theme.isMaterial
import top.yukonga.miuix.kmp.blur.rememberLayerBackdrop
import top.yukonga.miuix.kmp.glass.GlassNavigationBar
import top.yukonga.miuix.kmp.glass.GlassNavigationItem
import top.yukonga.miuix.kmp.glass.GlassNavigationRail
import top.yukonga.miuix.kmp.glass.GlassNavigationRailDefaults
import top.yukonga.miuix.kmp.glass.glassPanel
import top.yukonga.miuix.kmp.glass.rememberGlassNavigationRailState
import top.yukonga.miuix.kmp.material.GlassDefaults
import top.yukonga.miuix.kmp.material.GlassEdgeStrokes
import top.yukonga.miuix.kmp.material.GlassMaterials
import top.yukonga.miuix.kmp.material.GlassShape
import top.yukonga.miuix.kmp.basic.Scaffold as MiuixScaffold

/** True when the HyperOS 4 glass is active. */
@Composable
@ReadOnlyComposable
fun isHyperGlass(): Boolean = LocalGlassMode.current == GlassMode.Hyper && !isMaterial()

/** True inside a scaffold that hosts overlay dialogs, sheets and menus. */
internal val LocalOverlayHost = staticCompositionLocalOf { false }

/** Recording of the screen behind overlay windows; null when nothing is recorded. */
internal val LocalOverlayBackdrop = staticCompositionLocalOf<BlurBackdrop?> { null }

/** True inside a HyperOS 4 glass dialog or sheet. */
internal val LocalGlassWindow = staticCompositionLocalOf { false }

/** Recording of the screen behind Liquid Glass overlay windows; null when Liquid Glass is off. */
internal val LocalOverlayLiquid = staticCompositionLocalOf<LiquidBackdrop?> { null }

/** What Liquid Glass popups sample. */
internal class PopupSource(val backdrop: Backdrop)

/** What Liquid Glass popups sample: the screen, plus the content of the window they open from. */
internal val LocalPopupBackdrop = staticCompositionLocalOf<PopupSource?> { null }

/** True inside a Liquid Glass dialog or sheet. */
internal val LocalLiquidWindow = staticCompositionLocalOf { false }

/** Page content under a Liquid Glass top bar, sampled by the glass placed in the bar. */
internal val LocalHeaderLayer = staticCompositionLocalOf<LiquidBackdrop?> { null }

/** True inside the button groups of a Liquid Glass top bar. */
internal val LocalLiquidHeader = staticCompositionLocalOf { false }

/** True inside the button slots of a HyperOS 4 glass top bar. */
internal val LocalGlassHeader = staticCompositionLocalOf { false }

/**
 * Root that hosts overlay dialogs, sheets and menus above [content].
 * With the HyperOS 4 glass or Liquid Glass it also records [content] for the glass windows.
 */
@Composable
fun OverlayHost(modifier: Modifier = Modifier, content: @Composable () -> Unit) {
    val backdrop = rememberHyperBackdrop()
    val liquid = rememberLiquidBackdrop()
    val page = ZeroTheme.colors.page
    val popups = remember { LiquidPopups() }
    Box(modifier) {
        MiuixScaffold(
            containerColor = Color.Transparent,
            contentWindowInsets = WindowInsets(0),
        ) {
            CompositionLocalProvider(
                LocalOverlayHost provides true,
                LocalOverlayBackdrop provides backdrop,
                LocalOverlayLiquid provides liquid,
                LocalPopupBackdrop provides liquid?.let { PopupSource(it.layer) },
                LocalLiquidPopups provides popups,
            ) {
                val recorded = if (liquid == null) Modifier else Modifier.liquidSource(liquid).background(page)
                Box(Modifier.fillMaxSize().blurSource(backdrop).then(recorded)) { content() }
            }
        }
        LiquidPopupLayer(popups)
    }
}

/** Sampling layer for HyperOS 4 glass surfaces; null when the glass is off or not available. */
@Composable
internal fun rememberHyperBackdrop(): BlurBackdrop? {
    if (!isHyperGlass() || !shaderUsable()) return null
    val layer = rememberLayerBackdrop(backgroundColor = ZeroTheme.colors.page)
    return remember(layer) { BlurBackdrop(layer) }
}

/** HyperOS 4 glass surface over [backdrop] for cards and list slices. */
internal fun Modifier.hyperGlassSurface(backdrop: BlurBackdrop?, shape: GlassShape, dark: Boolean): Modifier =
    this.glassPanel(
        backdrop = backdrop?.layer,
        shape = shape,
        style = GlassDefaults.style(dark),
        material = GlassMaterials.puredThinGlass(dark),
        stroke = GlassEdgeStrokes.forTheme(dark),
        shadow = null,
    )

/** Rounded HyperOS 4 glass shape with [cornerRadius] on every corner. */
internal fun hyperGlassShape(cornerRadius: Dp): GlassShape = GlassShape(cornerRadius)

/** HyperOS 4 glass shape with [top] radius on the top corners and [bottom] on the bottom ones. */
internal fun hyperGlassShape(top: Dp, bottom: Dp): GlassShape = GlassShape(top, top, bottom, bottom)

/**
 * HyperOS 4 glass bottom navigation over [backdrop].
 *
 * @param backdrop Recording of the page under the bar; it must not contain the bar itself.
 * @param badge Badge of the item at an index; null shows none.
 * @param floatingInsets Applies the floating bottom margin above the system navigation bar.
 */
@Composable
fun HyperNavigationBar(
    items: List<NavBarItem>,
    selectedIndex: Int,
    onSelect: (Int) -> Unit,
    backdrop: BlurBackdrop?,
    modifier: Modifier = Modifier,
    showLabels: Boolean = true,
    badge: (Int) -> (@Composable () -> Unit)? = { null },
    floatingInsets: Boolean = true,
) {
    GlassNavigationBar(
        items = glassItems(items, showLabels, badge),
        selectedIndex = selectedIndex,
        onSelect = onSelect,
        backdrop = backdrop?.layer,
        modifier = modifier,
        defaultWindowInsetsPadding = floatingInsets,
    )
}

/** Width that [HyperNavigationRail] covers at the start edge. */
val HyperNavigationRailWidth: Dp = GlassNavigationRailDefaults.Margin + GlassNavigationRailDefaults.ExpandedWidth

/**
 * Expanded HyperOS 4 glass side navigation floating over the start edge.
 *
 * @param backdrop Recording of the page under the rail; it must not contain the rail itself.
 * @param badge Badge of the item at an index; null shows none.
 */
@Composable
fun HyperNavigationRail(
    items: List<NavBarItem>,
    selectedIndex: Int,
    onSelect: (Int) -> Unit,
    backdrop: BlurBackdrop?,
    modifier: Modifier = Modifier,
    badge: (Int) -> (@Composable () -> Unit)? = { null },
) {
    GlassNavigationRail(
        items = glassItems(items, showLabels = true, badge),
        selectedIndex = selectedIndex,
        onSelect = onSelect,
        backdrop = backdrop?.layer,
        modifier = modifier,
        state = rememberGlassNavigationRailState(initialExpanded = true),
        showToggle = false,
    )
}

private fun glassItems(
    items: List<NavBarItem>,
    showLabels: Boolean,
    badge: (Int) -> (@Composable () -> Unit)?,
): List<GlassNavigationItem> = items.mapIndexed { index, item ->
    GlassNavigationItem(
        icon = item.icon,
        label = item.label.takeIf { showLabels },
        contentDescription = item.label,
        badge = badge(index),
    )
}
