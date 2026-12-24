package com.zeroui.kit.components

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.nestedscroll.nestedScroll
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import com.zeroui.kit.R
import com.zeroui.kit.glass.BlurredTopBar
import com.zeroui.kit.glass.LocalGlassHeader
import com.zeroui.kit.glass.LocalLiquidHeader
import com.zeroui.kit.glass.rememberTopBarBackdrop
import com.zeroui.kit.glass.topBarBlurSource
import com.zeroui.kit.glass.topBarColor
import kotlinx.coroutines.launch
import top.yukonga.miuix.kmp.icon.MiuixIcons
import top.yukonga.miuix.kmp.icon.symbol.Back
import top.yukonga.miuix.kmp.icon.symbol.ChevronBackward

/** Back icon button; a chevron inside the HyperOS 4 glass top bar. */
@Composable
fun BackButton(onClick: () -> Unit, modifier: Modifier = Modifier) {
    val glass = LocalGlassHeader.current || LocalLiquidHeader.current
    val rtl = LocalLayoutDirection.current == LayoutDirection.Rtl
    IconButton(onClick = onClick, modifier = modifier) {
        Icon(
            imageVector = if (glass) MiuixIcons.Symbol.ChevronBackward.vector() else MiuixIcons.Symbol.Back.vector(),
            contentDescription = stringResource(R.string.back),
            modifier = Modifier
                .then(if (glass) Modifier.size(28.dp) else Modifier)
                .graphicsLayer { if (rtl) scaleX = -1f },
        )
    }
}

/**
 * Standard page: scaffold, collapsing top bar with blur and free-form content.
 *
 * @param onBack Shows a back button when not null.
 * @param bottomInset Extra bottom padding added to the content padding.
 * @param onScrollToTop Scrolls the content back to its top; runs when the top bar is tapped and when [topRequests] increases.
 * @param topBarBottom Content pinned under the title, such as a [SearchField].
 */
@Composable
fun ZeroPageFrame(
    title: String,
    modifier: Modifier = Modifier,
    onBack: (() -> Unit)? = null,
    actions: @Composable RowScope.() -> Unit = {},
    bottomInset: Dp = 0.dp,
    snackbarHost: @Composable () -> Unit = {},
    topRequests: Int = 0,
    onScrollToTop: (suspend () -> Unit)? = null,
    topBarBottom: @Composable () -> Unit = {},
    content: @Composable (PaddingValues) -> Unit,
) {
    val scrollBehavior = rememberTopBarScrollBehavior()
    val backdrop = rememberTopBarBackdrop()
    val scrollToTop by rememberUpdatedState(onScrollToTop)
    val tapScope = rememberCoroutineScope()
    LaunchedEffect(topRequests) {
        if (topRequests > 0) {
            scrollBehavior.expand()
            scrollToTop?.invoke()
        }
    }
    Scaffold(
        modifier = modifier.nestedScroll(scrollBehavior.nestedScrollConnection),
        snackbarHost = snackbarHost,
        topBar = {
            BlurredTopBar(backdrop, scrollBehavior) {
                TopAppBar(
                    title = title,
                    color = topBarColor(backdrop),
                    navigationIcon = { if (onBack != null) BackButton(onBack) },
                    actions = actions,
                    scrollBehavior = scrollBehavior,
                    backdrop = backdrop,
                    onTap = if (onScrollToTop == null) {
                        null
                    } else {
                        {
                            scrollBehavior.expand()
                            tapScope.launch { scrollToTop?.invoke() }
                        }
                    },
                    bottomContent = topBarBottom,
                )
            }
        },
    ) { padding ->
        Box(Modifier.fillMaxSize().topBarBlurSource(backdrop)) {
            content(
                PaddingValues(
                    top = padding.calculateTopPadding(),
                    bottom = padding.calculateBottomPadding() + bottomInset,
                ),
            )
        }
    }
}

/** Widest list content; wider windows center the content and leave the sides empty. */
val ReadableContentWidth = 720.dp

/** [padding] with side padding that centers content no wider than [maxWidth] in [available]. */
fun readablePadding(padding: PaddingValues, available: Dp, maxWidth: Dp = ReadableContentWidth): PaddingValues {
    val side = ((available - maxWidth) / 2).coerceAtLeast(0.dp)
    return PaddingValues(
        start = side,
        end = side,
        top = padding.calculateTopPadding(),
        bottom = padding.calculateBottomPadding(),
    )
}

/**
 * [ZeroPageFrame] with a lazy list.
 *
 * @param maxContentWidth Widest content; wider windows center it.
 */
@Composable
fun ZeroPage(
    title: String,
    modifier: Modifier = Modifier,
    onBack: (() -> Unit)? = null,
    actions: @Composable RowScope.() -> Unit = {},
    bottomInset: Dp = 0.dp,
    listState: LazyListState = rememberLazyListState(),
    topRequests: Int = 0,
    maxContentWidth: Dp = ReadableContentWidth,
    content: LazyListScope.() -> Unit,
) {
    ZeroPageFrame(
        title = title,
        modifier = modifier,
        onBack = onBack,
        actions = actions,
        bottomInset = bottomInset,
        topRequests = topRequests,
        onScrollToTop = { listState.animateScrollToItem(0) },
    ) { padding ->
        BoxWithConstraints(Modifier.fillMaxSize()) {
            LazyColumn(
                modifier = Modifier.fillMaxSize(),
                state = listState,
                contentPadding = readablePadding(padding, maxWidth, maxContentWidth),
                content = content,
            )
        }
    }
}
