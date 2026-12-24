package com.zeroui.kit.components

import androidx.compose.animation.core.AnimationSpec
import androidx.compose.animation.core.DecayAnimationSpec
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.displayCutout
import androidx.compose.foundation.layout.systemBars
import androidx.compose.foundation.layout.union
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.LargeTopAppBar
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.material3.TopAppBarScrollBehavior
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.Stable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.nestedscroll.NestedScrollConnection
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import com.zeroui.kit.glass.BlurBackdrop
import com.zeroui.kit.glass.LocalGlassHeader
import com.zeroui.kit.glass.LocalLiquidHeader
import com.zeroui.kit.glass.LiquidBackdrop
import com.zeroui.kit.glass.LocalHeaderLayer
import com.zeroui.kit.glass.LiquidHeaderGroup
import com.zeroui.kit.glass.LocalOverlayHost
import com.zeroui.kit.glass.LocalPageBackground
import com.zeroui.kit.glass.PageGlassHost
import com.zeroui.kit.glass.drawPageBackground
import com.zeroui.kit.glass.isHyperGlass
import com.zeroui.kit.theme.CardMaterial
import com.zeroui.kit.theme.LocalTopBarBlur
import com.zeroui.kit.theme.LocalTopBarStyle
import com.zeroui.kit.theme.TopBarStyle
import com.zeroui.kit.theme.isMaterial
import top.yukonga.miuix.kmp.basic.FabPosition
import top.yukonga.miuix.kmp.basic.ScrollBehavior
import top.yukonga.miuix.kmp.basic.ToolbarPosition
import top.yukonga.miuix.kmp.glass.GlassTopAppBar
import top.yukonga.miuix.kmp.theme.MiuixTheme
import androidx.compose.material3.Text as MaterialText
import androidx.compose.material3.TopAppBar as MaterialTopAppBar
import top.yukonga.miuix.kmp.basic.MiuixScrollBehavior as MiuixScrollBehaviorFactory
import top.yukonga.miuix.kmp.basic.Scaffold as MiuixScaffold
import top.yukonga.miuix.kmp.basic.SmallTopAppBar as MiuixSmallTopAppBar
import top.yukonga.miuix.kmp.basic.TopAppBar as MiuixTopAppBar
import top.yukonga.miuix.kmp.basic.TopAppBarDefaults as MiuixTopAppBarDefaults
import top.yukonga.miuix.kmp.basic.TopAppBarState as MiuixTopAppBarState
import top.yukonga.miuix.kmp.basic.rememberTopAppBarState as rememberMiuixTopAppBarState

/** Page scaffold that hosts popups and draws the current page background. */
@Composable
fun Scaffold(
    modifier: Modifier = Modifier,
    topBar: @Composable () -> Unit = {},
    bottomBar: @Composable () -> Unit = {},
    floatingActionButton: @Composable () -> Unit = {},
    floatingActionButtonPosition: FabPosition = FabPosition.End,
    floatingToolbar: @Composable () -> Unit = {},
    floatingToolbarPosition: ToolbarPosition = ToolbarPosition.BottomCenter,
    snackbarHost: @Composable () -> Unit = {},
    containerColor: Color = Color.Unspecified,
    contentWindowInsets: WindowInsets = WindowInsets.systemBars.union(WindowInsets.displayCutout),
    content: @Composable (PaddingValues) -> Unit,
) {
    val color = when {
        containerColor != Color.Unspecified -> containerColor
        isMaterial() -> MaterialTheme.colorScheme.surfaceContainer
        else -> MiuixTheme.colorScheme.surface
    }
    val page = LocalPageBackground.current?.takeIf { containerColor == Color.Unspecified }
    val glassPage = page?.takeIf { it.cards != CardMaterial.Solid }
    val wrappedContent: @Composable (PaddingValues) -> Unit = if (glassPage == null) {
        content
    } else {
        { padding -> PageGlassHost(glassPage, color) { content(padding) } }
    }
    CompositionLocalProvider(LocalOverlayHost provides true) {
        MiuixScaffold(
            modifier = if (page != null) {
                modifier.drawBehind {
                    drawRect(color)
                    drawPageBackground(page, color)
                }
            } else {
                modifier
            },
            topBar = topBar,
            bottomBar = bottomBar,
            floatingActionButton = floatingActionButton,
            floatingActionButtonPosition = floatingActionButtonPosition,
            floatingToolbar = floatingToolbar,
            floatingToolbarPosition = floatingToolbarPosition,
            snackbarHost = snackbarHost,
            containerColor = if (page != null) Color.Transparent else color,
            contentWindowInsets = contentWindowInsets,
            content = wrappedContent,
        )
    }
}

/** Miuix-typed scroll behavior backed by a Material one. */
@OptIn(ExperimentalMaterial3Api::class)
private class MaterialScrollBehavior(
    val material: TopAppBarScrollBehavior,
    override val state: MiuixTopAppBarState,
) : ScrollBehavior {
    override val isPinned: Boolean get() = false
    override val snapAnimationSpec: AnimationSpec<Float>? get() = null
    override val flingAnimationSpec: DecayAnimationSpec<Float>? get() = null
    override val nestedScrollConnection: NestedScrollConnection get() = material.nestedScrollConnection
}

/** Scroll behavior of a [TopAppBar]; connect [nestedScrollConnection] to the scrolling content. */
@Stable
class TopBarScroll internal constructor(
    internal val behavior: ScrollBehavior,
    internal val material: TopAppBarScrollBehavior? = null,
) {
    val nestedScrollConnection: NestedScrollConnection get() = behavior.nestedScrollConnection

    /** Expands the bar again, for content that was scrolled back to the top programmatically. */
    @OptIn(ExperimentalMaterial3Api::class)
    fun expand() {
        behavior.state.heightOffset = 0f
        behavior.state.contentOffset = 0f
        material?.state?.let {
            it.heightOffset = 0f
            it.contentOffset = 0f
        }
    }
}

/** Scroll behavior that collapses [TopAppBar]. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun rememberTopBarScrollBehavior(): TopBarScroll {
    if (!isMaterial()) {
        val miuix = MiuixScrollBehaviorFactory()
        return remember(miuix) { TopBarScroll(miuix) }
    }
    val material = TopAppBarDefaults.exitUntilCollapsedScrollBehavior()
    val placeholder = rememberMiuixTopAppBarState()
    return remember(material, placeholder) { TopBarScroll(MaterialScrollBehavior(material, placeholder), material) }
}

/**
 * Top app bar; uses a single-line layout for the compact style or an empty title.
 * [color] overrides the container color; unspecified uses the surface of the active style.
 * [backdrop] is the page under the bar, sampled by the HyperOS 4 glass bar.
 * [onTap] runs for taps on the bar outside [navigationIcon], [actions] and [bottomContent].
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun TopAppBar(
    title: String,
    modifier: Modifier = Modifier,
    color: Color = Color.Unspecified,
    largeTitle: String = title,
    subtitle: String = "",
    navigationIcon: @Composable () -> Unit = {},
    actions: @Composable RowScope.() -> Unit = {},
    scrollBehavior: TopBarScroll? = null,
    titlePadding: Dp = MiuixTopAppBarDefaults.TitlePadding,
    backdrop: BlurBackdrop? = null,
    onTap: (() -> Unit)? = null,
    bottomContent: @Composable () -> Unit = {},
) {
    if (onTap != null) {
        val taps = remember { TopBarTaps() }
        val currentOnTap by rememberUpdatedState(onTap)
        val bar = remember(taps) { taps.bar { currentOnTap() } }
        TopAppBar(
            title = title,
            modifier = modifier.then(bar),
            color = color,
            largeTitle = largeTitle,
            subtitle = subtitle,
            navigationIcon = { Box(taps.navigationIcon) { navigationIcon() } },
            actions = { Row(taps.actions, verticalAlignment = Alignment.CenterVertically, content = actions) },
            scrollBehavior = scrollBehavior,
            titlePadding = titlePadding,
            backdrop = backdrop,
            bottomContent = { Box(taps.bottomContent) { bottomContent() } },
        )
        return
    }
    val containerColor = color.takeIf { it != Color.Unspecified }
    val compact = LocalTopBarStyle.current == TopBarStyle.Compact || (title.isEmpty() && largeTitle.isEmpty())
    if (isHyperGlass()) {
        val userActions = actions
        GlassTopAppBar(
            title = title.ifEmpty { largeTitle },
            modifier = modifier,
            expandable = !compact,
            progressiveBlur = LocalTopBarBlur.current && backdrop != null,
            backdrop = backdrop?.layer,
            largeTitle = largeTitle,
            subtitle = subtitle,
            scrollBehavior = scrollBehavior?.behavior,
            navigationIcon = {
                CompositionLocalProvider(LocalGlassHeader provides true, content = navigationIcon)
            },
            actions = {
                val row = this
                CompositionLocalProvider(LocalGlassHeader provides true) { row.userActions() }
            },
            bottomContent = bottomContent,
        )
        return
    }
    if (!isMaterial()) {
        val header = backdrop?.liquid
        val userNavigation = navigationIcon
        val userActions = actions
        val navigationIcon: @Composable () -> Unit = if (header == null) {
            userNavigation
        } else {
            {
                CompositionLocalProvider(LocalLiquidHeader provides true) {
                    LiquidHeaderGroup(header) { userNavigation() }
                }
            }
        }
        val actions: @Composable RowScope.() -> Unit = if (header == null) {
            userActions
        } else {
            {
                CompositionLocalProvider(LocalLiquidHeader provides true) {
                    LiquidHeaderGroup(header) { userActions() }
                }
            }
        }
        val userBottom = bottomContent
        val bottomContent: @Composable () -> Unit = if (header == null) {
            userBottom
        } else {
            { CompositionLocalProvider(LocalHeaderLayer provides remember(header) { LiquidBackdrop(header) }, content = userBottom) }
        }
        if (compact) {
            MiuixSmallTopAppBar(
                title = title,
                modifier = modifier,
                color = containerColor ?: MiuixTheme.colorScheme.surface,
                subtitle = subtitle,
                navigationIcon = navigationIcon,
                actions = actions,
                scrollBehavior = scrollBehavior?.behavior,
                titlePadding = titlePadding,
                bottomContent = bottomContent,
            )
        } else {
            MiuixTopAppBar(
                title = title,
                modifier = modifier,
                color = containerColor ?: MiuixTheme.colorScheme.surface,
                largeTitle = largeTitle,
                subtitle = subtitle,
                navigationIcon = navigationIcon,
                actions = actions,
                scrollBehavior = scrollBehavior?.behavior,
                titlePadding = titlePadding,
                bottomContent = bottomContent,
            )
        }
        return
    }
    val container = containerColor ?: MaterialTheme.colorScheme.surfaceContainer
    val colors = TopAppBarDefaults.topAppBarColors(
        containerColor = container,
        scrolledContainerColor = container,
    )
    val material = scrollBehavior?.material
    Column(Modifier.background(container)) {
        if (compact) {
            MaterialTopAppBar(
                title = { MaterialText(text = title.ifEmpty { largeTitle }, maxLines = 1, overflow = TextOverflow.Ellipsis) },
                modifier = modifier,
                navigationIcon = navigationIcon,
                actions = actions,
                colors = colors,
                scrollBehavior = material,
            )
        } else {
            LargeTopAppBar(
                title = { MaterialText(text = largeTitle.ifEmpty { title }, maxLines = 1, overflow = TextOverflow.Ellipsis) },
                modifier = modifier,
                navigationIcon = navigationIcon,
                actions = actions,
                colors = colors,
                scrollBehavior = material,
            )
        }
        bottomContent()
    }
}
